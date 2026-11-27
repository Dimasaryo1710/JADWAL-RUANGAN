"""Regression tests for required PDF behavior, API and persistent KRS audit."""
import os
os.environ['OPENAI_API_KEY']=''
os.environ['KRS_DB_PATH'] = ':memory:'
import unittest
import tempfile
import random
from datetime import time
from dataclasses import replace
from unittest.mock import patch, Mock
from schedule_system import *
from extensions import IntervalIndex, KRSRepository, rank_with_ai
import api

class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.s = SchedulingService()
        self.r = Room('R1', 'A101', 40)
        self.r2 = Room('R2', 'B101', 50)
        self.s.add_room(self.r); self.s.add_room(self.r2)
        self.a = Schedule('S1','Kalkulus','MK1','Dosen A',DayOfWeek.MONDAY,TimeSlot(time(8),time(10)),self.r,35,'K1')
        self.s.create_schedule(self.a)
        api.service = self.s
        api.dashboard = DashboardService(self.s)
        self.client = api.app.test_client()

    def test_update_invalidates_every_affected_krs(self):
        self.s.krs.register('K2','M2',['S1'])
        for kid in ('K1','K2'):
            self.s.transition_krs(kid,'SUBMITTED','MAHASISWA')
        self.s.update_schedule('S1',replace(self.a,day=DayOfWeek.TUESDAY))
        for kid in ['K1','K2']:
            self.assertEqual(self.s.krs.get(kid)['status'],'REVISION')
            self.assertEqual(len(self.s.krs.get(kid)['audit']),2)

    def test_noop_keeps_krs_valid(self):
        self.s.update_schedule('S1',replace(self.a))
        self.assertEqual(self.s.krs.get('K1')['status'],'DRAFT')

    def test_delete_invalidates_linked_krs(self):
        self.s.krs.register('K2','M2',['S1'])
        for kid in ('K1','K2'):
            self.s.transition_krs(kid,'SUBMITTED','MAHASISWA')
        self.s.delete_schedule('S1')
        self.assertEqual(self.s.krs.get('K2')['status'],'REVISION')

    def test_krs_survives_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path=d+'/krs.db'; repo=KRSRepository(path)
            repo.register('K','M',['S']); repo.transition('K','SUBMITTED','MAHASISWA'); repo.invalidate('K','S','changed'); repo.db.close()
            restored=KRSRepository(path)
            self.assertEqual(restored.get('K')['status'],'REVISION')
            self.assertEqual(len(restored.get('K')['audit']),2)
            restored.db.close()

    def test_unsafe_slots_filtered_before_top_three(self):
        self.s.create_schedule(replace(self.a,schedule_id='S2',krs_id=None,time_slot=TimeSlot(time(10),time(12))))
        slots=[(DayOfWeek.MONDAY,TimeSlot(time(10),time(12)),self.r2),
               (DayOfWeek.TUESDAY,TimeSlot(time(8),time(10)),self.r2)]
        got=SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,slots,1)
        self.assertEqual(len(got),1); self.assertEqual(got[0]['day'],'TUESDAY')

    def test_room_conflict_filtered(self):
        self.s.create_schedule(replace(self.a,schedule_id='S2',lecturer_name='Other',krs_id=None,time_slot=TimeSlot(time(10),time(12))))
        self.assertEqual(SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,[(DayOfWeek.MONDAY,TimeSlot(time(10),time(12)),self.r)]),[])

    def test_student_conflict_filtered(self):
        self.s.create_schedule(replace(self.a,schedule_id='S2',lecturer_name='Other',room=self.r2,krs_id=None,time_slot=TimeSlot(time(10),time(12))))
        self.s.krs.register('K1','M1',['S1','S2'])
        self.assertEqual(SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,[(DayOfWeek.MONDAY,TimeSlot(time(10),time(12)),self.r)]),[])

    def test_suggestion_duration_capacity_and_duplicates(self):
        slots=[(DayOfWeek.TUESDAY,TimeSlot(time(8),time(9)),self.r),
               (DayOfWeek.TUESDAY,TimeSlot(time(8),time(10)),self.r)]*2
        got=SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,slots)
        self.assertEqual(len(got),1)

    def test_interval_index_matches_bruteforce(self):
        rng=random.Random(123)
        schedules=[]
        for i in range(100):
            start=rng.randrange(8*60,16*60); end=start+rng.randrange(1,120)
            schedules.append(replace(self.a,schedule_id=str(i),time_slot=TimeSlot(time(start//60,start%60),time(end//60,end%60))))
        tree=IntervalIndex(schedules)
        for item in schedules:
            self.assertEqual({s.schedule_id for s in tree.query(item.time_slot)}, {s.schedule_id for s in schedules if s.time_slot.overlaps_with(item.time_slot)})

    def test_boundary_and_parallel_overlap(self):
        b=replace(self.a,schedule_id='S2',room=self.r2,lecturer_name='Other')
        got=ConflictDetectionEngine.detect_schedule_conflicts([self.a,b])
        self.assertEqual(got[0].conflict_type,ConflictType.TIME_OVERLAP)
        b.time_slot=TimeSlot(time(10),time(12))
        self.assertEqual(ConflictDetectionEngine.detect_schedule_conflicts([self.a,b]),[])

    def test_suggestion_api(self):
        result=self.client.post('/api/suggestions',json={'schedule_id':'S1'})
        self.assertEqual(result.status_code,200)
        got=result.get_json()['data']['suggestions']; self.assertEqual(len(got),3)
        for item in got:
            self.assertIn('room_id',item); self.assertFalse(item['lecturer_conflict'])

    def test_api_rejects_invalid_create_and_update(self):
        body=dict(schedule_id='S1',course_name='C',course_code='MK',lecturer_name='D',day='MONDAY',start_time='08:00',end_time='10:00',room_id='R1',num_students=20)
        self.assertEqual(self.client.post('/api/schedules',json=body).status_code,400)
        self.assertEqual(self.client.put('/api/schedules/S1',json={'num_students':100}).status_code,400)
        self.assertEqual(self.client.put('/api/schedules/S1',json={'end_time':'07:00'}).status_code,400)
        self.assertEqual(self.s.get_schedule('S1').num_students,35)

    def test_krs_api_and_notifications(self):
        response=self.client.post('/api/krs',json={'krs_id':'K2','student_id':'M2','schedule_ids':['S1'],'email':'student@example.test'})
        self.assertEqual(response.status_code,201)
        for kid in ('K1','K2'):
            response=self.client.post('/api/krs/'+kid+'/transition',json={'target':'SUBMITTED','actor':'MAHASISWA'})
            self.assertEqual(response.status_code,200)
        self.client.put('/api/schedules/S1',json={'day':'TUESDAY'})
        records=self.client.get('/api/krs').get_json()['data']
        self.assertTrue(all(r['status']=='REVISION' for r in records))
        events=self.client.get('/api/notifications').get_json()['data']
        self.assertIn('SCHEDULE_UPDATED',[e['event'] for e in events])

    def test_observer_failure_isolated(self):
        broken=Mock(); broken.schedule_ids=None; broken.update.side_effect=RuntimeError('broken')
        good=Mock(); good.schedule_ids=None
        self.s.attach(broken); self.s.attach(good)
        self.s.update_schedule('S1',replace(self.a,day=DayOfWeek.TUESDAY))
        good.update.assert_called()

    def test_dashboard_and_proxy(self):
        self.assertEqual(self.client.get('/api/dashboard/summary').status_code,200)
        import web_dashboard
        result=web_dashboard.app.test_client().get('/')
        self.assertEqual(result.status_code,200)
        self.assertIn(b'/api-proxy${endpoint}',result.data)
        response=Mock(status_code=400); response.json.return_value={'status':'error'}
        with patch.object(web_dashboard.client.session,'post',return_value=response):
            got=web_dashboard.app.test_client().post('/api-proxy/suggestions',json={})
            self.assertEqual(got.status_code,400)

    def test_ai_ranking_validated_and_fallback(self):
        candidates=[{'day':'MONDAY'},{'day':'TUESDAY'}]
        response=Mock(); response.json.return_value={'choices':[{'message':{'content':'{"ids":[1,0]}'}}]}
        with patch.dict(os.environ,{'OPENAI_API_KEY':'test-only'}), patch('requests.post',return_value=response):
            ranked=rank_with_ai(candidates,2)
            self.assertEqual(ranked[0]['day'],'TUESDAY'); self.assertEqual(ranked[0]['source'],'openai')
            response.json.return_value={'choices':[{'message':{'content':'{"ids":[999]}'}}]}
            self.assertEqual(rank_with_ai(candidates,2),candidates)


    def test_conflict_endpoints_with_real_conflict(self):
        self.s.import_schedule(replace(self.a,schedule_id='S2',krs_id=None,time_slot=TimeSlot(time(9),time(11))))
        for path in ['/api/conflicts','/api/conflicts/S1','/api/conflicts/summary','/api/dashboard/conflicts','/api/dashboard/summary','/api/dashboard/room-schedule/R1']:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code,200)
        conflicts=self.client.get('/api/conflicts').get_json()['data']
        self.assertEqual({c['conflict_type'] for c in conflicts},{'room_conflict','lecturer_conflict'})
        self.assertTrue(all(c['affected_schedules']==['S1','S2'] for c in conflicts))

if __name__ == "__main__":
    unittest.main()

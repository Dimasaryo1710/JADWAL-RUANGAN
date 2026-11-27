"""Video checklist: outbox, delivery idempotency, KRS FSM, AI filtering, ICS."""
import os
os.environ['OPENAI_API_KEY']=''
os.environ['KRS_DB_PATH']=':memory:'
import unittest
import tempfile
import sqlite3
import json
from dataclasses import replace
from datetime import time
from unittest.mock import patch
from itertools import product
from schedule_system import (SchedulingService,Schedule,Room,TimeSlot,DayOfWeek,
    StudentObserver,LecturerObserver,AdminObserver,EventType,SchedulingSuggestionEngine)
from workflow import KRSStatus,Actor,LEGAL_TRANSITIONS
from extensions import KRSRepository,EmailChannel,SMSChannel,PushChannel
from scheduling_workflow import ScheduleConflictError
from calendar_export import export_ical
from rescheduling import saring_saran
import api

class TransitionMatrixTests(unittest.TestCase):
    pass

def matrix_case(current,target,actor):
    def test(self):
        repo=KRSRepository()
        repo.register('K','M',['S'])
        with repo.transaction(): repo.db.execute('UPDATE krs SET status=? WHERE krs_id=?',(current.value,'K'))
        legal=(current,target,actor) in LEGAL_TRANSITIONS
        if legal:
            repo.transition('K',target,actor,'matrix test')
            result=repo.get('K')
            self.assertEqual(result['status'],target.value)
            self.assertEqual(result['audit'][0]['actor'],actor.value)
        else:
            with self.assertRaises(ValueError): repo.transition('K',target,actor,'illegal')
            self.assertEqual(repo.get('K')['status'],current.value)
            self.assertEqual(repo.get('K')['audit'],[])
        repo.db.close()
    return test

for current,target,actor in product(KRSStatus,KRSStatus,Actor):
    label='legal' if (current,target,actor) in LEGAL_TRANSITIONS else 'illegal'
    setattr(TransitionMatrixTests,f'test_{label}_{current.value}_{target.value}_{actor.value}',matrix_case(current,target,actor))

class VideoRequirementTests(unittest.TestCase):
    def setUp(self):
        self.s=SchedulingService()
        self.r=Room('R1','A101',40);self.r2=Room('R2','B101',50)
        self.s.add_room(self.r);self.s.add_room(self.r2)
        self.a=Schedule('S1','Kalkulus','MK1','Ina',DayOfWeek.MONDAY,TimeSlot(time(8),time(10)),self.r,35)
        self.s.create_schedule(self.a)
        self.s.krs.register('K1','M1',['S1']);self.s.transition_krs('K1','SUBMITTED','MAHASISWA')
        self.student=StudentObserver('M1','Mahasiswa','m@example.test')
        self.lecturer=LecturerObserver('D1','Ina','ina@example.test')
        self.admin=AdminObserver('A1','Admin','admin@example.test')
        for obs in (self.student,self.lecturer,self.admin):self.s.attach(obs)
        api.service=self.s;api.dashboard=__import__('schedule_system').DashboardService(self.s)
        self.client=api.app.test_client()

    def changed(self): return replace(self.a,day=DayOfWeek.TUESDAY)

    def test_01_observer_not_duplicated_and_three_channels(self):
        self.s.attach(StudentObserver('M1','Mahasiswa','m@example.test'))
        self.assertEqual(len(self.s._observers),3)
        self.s.update_schedule('S1',self.changed())
        event=self.s.krs.outbox()[-1]
        before=self.s.krs.db.execute('SELECT COUNT(*) FROM deliveries WHERE event_id=?',(event['event_id'],)).fetchone()[0]
        self.assertEqual(before,12) # 3 recipients x (Observer + Email/SMS/Push)
        with self.s.krs.transaction(): self.s.krs.db.execute("UPDATE outbox SET status='PENDING' WHERE event_id=?",(event['event_id'],))
        self.s.dispatcher.dispatch()
        after=self.s.krs.db.execute('SELECT COUNT(*) FROM deliveries WHERE event_id=?',(event['event_id'],)).fetchone()[0]
        self.assertEqual(after,before)

    def test_02_observer_failure_isolated_retry_bounded(self):
        with patch.object(self.student,'update',side_effect=RuntimeError('fail')), patch.object(self.admin,'update',wraps=self.admin.update) as admin:
            self.s.update_schedule('S1',self.changed())
            self.s.dispatcher.dispatch();self.s.dispatcher.dispatch();self.s.dispatcher.dispatch()
            self.assertEqual(admin.call_count,1)
            event=self.s.krs.outbox()[-1]
            self.assertEqual(event['status'],'FAILED');self.assertEqual(event['attempts'],3)

    def test_03_approved_submitted_to_revision_by_system(self):
        self.s.krs.register('K2','M2',['S1']);self.s.transition_krs('K2','SUBMITTED','MAHASISWA')
        self.s.transition_krs('K2','APPROVED','DOSEN_WALI')
        self.s.update_schedule('S1',self.changed())
        for kid in ('K1','K2'):
            result=self.s.krs.get(kid)
            self.assertEqual(result['status'],'REVISION')
            self.assertEqual(result['audit'][-1]['actor'],'SISTEM')
            self.assertTrue(result['audit'][-1]['reason'])

    def test_04_fake_llm_invalid_suggestions_filtered(self):
        slots=[(DayOfWeek.TUESDAY,TimeSlot(time(8),time(10)),self.r2)]
        good=SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,slots)
        self.assertEqual(saring_saran('not json',good),[])
        bad=[dict(good[0],ruangan='Imaginary'),{'hari':'MONDAY','jam':123},good[0],good[0]]
        self.assertEqual(len(saring_saran(json.dumps(bad),good)),1)
        with patch('schedule_system.rank_with_ai',return_value=[dict(good[0],ruangan='Imaginary')]):
            self.assertEqual(SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,slots),[])

    def test_rollback_schedule_krs_outbox_together(self):
        previous=len(self.s.krs.outbox())
        self.s.krs.db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON outbox BEGIN SELECT RAISE(ABORT,'test rollback'); END")
        self.s.krs.db.commit()
        with self.assertRaises(sqlite3.IntegrityError): self.s.update_schedule('S1',self.changed())
        self.assertEqual(self.s.get_schedule('S1').day,DayOfWeek.MONDAY)
        saved=json.loads(self.s.krs.db.execute("SELECT payload FROM schedules WHERE id='S1'").fetchone()[0])
        self.assertEqual(saved['day'],'MONDAY')
        self.assertEqual(self.s.krs.get('K1')['status'],'SUBMITTED')
        self.assertEqual(len(self.s.krs.outbox()),previous)
        self.assertEqual(len(self.s.krs.get('K1')['audit']),1)

    def test_dispatch_before_commit_rejected(self):
        with self.s.krs.transaction():
            with self.assertRaises(RuntimeError):self.s.dispatcher.dispatch()

    def test_delivery_sees_committed_schedule_and_krs(self):
        with tempfile.TemporaryDirectory() as d:
            path=d+'/db.sqlite3';s=SchedulingService(path);s.add_room(self.r);s.create_schedule(self.a)
            s.krs.register('K','M',['S1']);s.transition_krs('K','SUBMITTED','MAHASISWA')
            spy=StudentObserver('M','M','m@example.test')
            def observe(*_):
                other=sqlite3.connect(path)
                self.assertEqual(json.loads(other.execute("SELECT payload FROM schedules WHERE id='S1'").fetchone()[0])['day'],'TUESDAY')
                self.assertEqual(other.execute("SELECT status FROM krs WHERE krs_id='K'").fetchone()[0],'REVISION')
                other.close()
            spy.update=observe;s.attach(spy)
            s.update_schedule('S1',self.changed());self.assertEqual(s.krs.outbox()[-1]['status'],'SENT')
            s.krs.db.close()

    def test_restart_recovers_pending_outbox_and_subscribers(self):
        with tempfile.TemporaryDirectory() as d:
            path=d+'/db.sqlite3';s=SchedulingService(path);s.add_room(self.r);s.create_schedule(self.a);s.attach(self.student)
            with patch.object(s.dispatcher,'dispatch'):s.update_schedule('S1',self.changed())
            self.assertEqual(s.krs.outbox()[-1]['status'],'PENDING');s.krs.db.close()
            restored=SchedulingService(path)
            self.assertEqual(restored.get_schedule('S1').day,DayOfWeek.TUESDAY)
            self.assertEqual(len(restored._observers),1)
            restored.dispatcher.dispatch();self.assertEqual(restored.krs.outbox()[-1]['status'],'SENT')
            restored.krs.db.close()

    def test_channel_failure_retry_does_not_duplicate_email(self):
        sms=SMSChannel();email=EmailChannel();push=PushChannel()
        self.s.notifications.channels=[email,sms,push]
        with patch.object(email,'send',wraps=email.send) as e, patch.object(sms,'send',side_effect=RuntimeError('sms unavailable')):
            self.s.update_schedule('S1',self.changed())
            self.s.dispatcher.dispatch()
            self.assertEqual(e.call_count,3)
        self.s.dispatcher.dispatch()
        self.assertEqual(self.s.krs.outbox()[-1]['status'],'SENT')

    def test_stale_suggestion_returns_409_without_krs_revision(self):
        slots=[(DayOfWeek.TUESDAY,TimeSlot(time(8),time(10)),self.r2)]
        option=SchedulingSuggestionEngine(self.s).suggest_alternatives(self.a,slots)[0]
        self.s.create_schedule(replace(self.a,schedule_id='S2',day=DayOfWeek.TUESDAY,room=self.r2,lecturer_name='Other'))
        response=self.client.put('/api/schedules/S1',json={k:option[k] for k in ('day','start_time','end_time','room_id')})
        self.assertEqual(response.status_code,409)
        self.assertEqual(self.s.krs.get('K1')['status'],'SUBMITTED')
        self.assertEqual(self.s.get_schedule('S1').day,DayOfWeek.MONDAY)

    def test_create_rejects_conflict_import_can_display_legacy_conflicts(self):
        bad=replace(self.a,schedule_id='S2')
        with self.assertRaises(ScheduleConflictError):self.s.create_schedule(bad)
        self.assertTrue(self.s.import_schedule(bad));self.assertTrue(self.s.get_conflicts())

    def test_draft_revision_unchanged_until_submit_validation(self):
        self.s.krs.register('K2','M2',['S1'])
        self.s.update_schedule('S1',self.changed())
        self.assertEqual(self.s.krs.get('K2')['status'],'DRAFT')
        self.s.delete_schedule('S1')
        with self.assertRaises(ValueError):self.s.transition_krs('K2','SUBMITTED','MAHASISWA')

    def test_submit_revalidates_student_time_overlap(self):
        b=replace(self.a,schedule_id='S2',room=self.r2,lecturer_name='Other')
        self.s.create_schedule(b)
        self.s.krs.register('K2','M2',['S1','S2'])
        with self.assertRaises(ScheduleConflictError):self.s.transition_krs('K2','SUBMITTED','MAHASISWA')
        self.assertEqual(self.s.krs.get('K2')['status'],'DRAFT')

    def test_ics_weekly_recurrence_uid_sequence_and_utf8_folding(self):
        before=export_ical(self.s,'2026-11-01','2027-01-31','K1')
        self.assertIn('DTSTART;TZID=Asia/Jakarta:20261102T080000',before)
        self.assertIn('RRULE:FREQ=WEEKLY;',before);self.assertIn('SEQUENCE:0',before)
        self.s.update_schedule('S1',replace(self.changed(),course_name='Matematika '+('é'*100)))
        after=export_ical(self.s,'2026-11-01','2027-01-31','K1')
        self.assertIn('UID:S1@sevima-mini.local',after);self.assertIn('SEQUENCE:1',after)
        self.assertIn('DTSTART;TZID=Asia/Jakarta:20261103T080000',after)
        self.assertTrue(all(len(line.encode('utf-8'))<=75 for line in after.split('\r\n')))

    def test_calendar_and_outbox_api(self):
        response=self.client.get('/api/calendar.ics?start=2026-11-01&end=2027-01-31&krs_id=K1')
        self.assertEqual(response.status_code,200);self.assertIn('text/calendar',response.content_type)
        self.assertIn(b'BEGIN:VCALENDAR',response.data)
        self.assertEqual(self.client.get('/api/calendar.ics?start=no').status_code,400)
        self.assertEqual(self.client.get('/api/outbox').status_code,200)
        self.assertEqual(self.client.post('/api/outbox/dispatch').status_code,200)

    def test_transition_api_rejects_illegal_and_edit_approved(self):
        response=self.client.post('/api/krs/K1/transition',json={'target':'APPROVED','actor':'MAHASISWA'})
        self.assertEqual(response.status_code,409)
        self.s.transition_krs('K1','APPROVED','DOSEN_WALI')
        response=self.client.post('/api/krs',json={'krs_id':'K1','student_id':'M1','schedule_ids':['S1']})
        self.assertEqual(response.status_code,409)

    def test_distinct_room_ids_with_same_name_are_not_a_noop(self):
        twin=Room('R3','A101',40)
        self.s.add_room(twin)
        self.s.update_schedule('S1',replace(self.a,room=twin))
        self.assertEqual(self.s.get_schedule('S1').room.room_id,'R3')
        self.assertEqual(self.s.krs.get('K1')['status'],'REVISION')
        row=self.s.krs.db.execute("SELECT sequence FROM schedules WHERE id='S1'").fetchone()
        self.assertEqual(row['sequence'],1)

if __name__=='__main__':unittest.main()

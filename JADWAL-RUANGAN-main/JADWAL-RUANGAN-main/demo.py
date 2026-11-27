"""Offline video demo: python demo.py. Real email/SMS/push aren't sent."""
from datetime import time
from dataclasses import replace
from schedule_system import *
from calendar_export import export_ical

def main():
    service=SchedulingService()
    rooms=[Room('R1','A101',40),Room('R2','B101',50)]
    for room in rooms: service.add_room(room)
    for observer in (StudentObserver('M1','Mahasiswa','m@example.test'),LecturerObserver('D1','Bu Ina','ina@example.test'),AdminObserver('A1','Admin','admin@example.test')):
        service.attach(observer)
    schedule=Schedule('SCH001','Kalkulus I','MK001','Bu Ina',DayOfWeek.MONDAY,TimeSlot(time(8),time(10)),rooms[0],35)
    service.create_schedule(schedule)
    service.krs.register('KRS001','M1',['SCH001'])
    service.transition_krs('KRS001','SUBMITTED','MAHASISWA')
    service.transition_krs('KRS001','APPROVED','DOSEN_WALI')
    service.import_schedule(replace(schedule,schedule_id='SCH002',course_name='Aljabar',time_slot=TimeSlot(time(9),time(11))))
    alternatives=SchedulingSuggestionEngine(service).suggest_alternatives(schedule,
        [(DayOfWeek.TUESDAY,TimeSlot(time(h),time(h+2)),rooms[1]) for h in (8,10,13)])
    selected=alternatives[0]
    service.update_schedule('SCH001',replace(schedule,day=DayOfWeek[selected['day']],room=service.get_room(selected['room_id']),
        time_slot=TimeSlot(time.fromisoformat(selected['start_time']),time.fromisoformat(selected['end_time']))))
    print('Alternatif:',alternatives)
    print('KRS:',service.krs.get('KRS001'))
    print('Outbox:',[(e['event_type'],e['status']) for e in service.krs.outbox()])
    print('ICS preview:',export_ical(service,'2026-11-01','2027-01-31','KRS001'))
    assert service.krs.get('KRS001')['status']=='REVISION'
    assert all(e['status']=='SENT' for e in service.krs.outbox())
    print('DEMO PASS: KRS REVISION, Observer + Email/SMS/Push, outbox committed, ICS generated.')

if __name__=='__main__':main()

"""Run once after start.py to populate an example conflict and two KRS records."""
import requests
BASE='http://127.0.0.1:5000/api'
def post(path, data):
    response=requests.post(BASE+path,json=data,timeout=10)
    response.raise_for_status()
    return response.json()
if __name__=='__main__':
    post('/rooms',dict(room_id='R1',room_name='A101',capacity=40))
    post('/rooms',dict(room_id='R2',room_name='B101',capacity=50))
    post('/schedules',dict(schedule_id='SCH001',course_name='Kalkulus I',course_code='MK001',lecturer_name='Bu Ina',day='MONDAY',start_time='08:00',end_time='10:00',room_id='R1',num_students=35))
    post('/observers',dict(type='lecturer',id='D1',name='Bu Ina',email='ina@example.test',schedule_ids=['SCH001','SCH002']))
    for i in range(1,3):
        kid=f'KRS00{i}'
        post('/krs',dict(krs_id=kid,student_id=f'M00{i}',email=f'mahasiswa{i}@example.test',schedule_ids=['SCH001']))
        post('/krs/'+kid+'/transition',dict(target='SUBMITTED',actor='MAHASISWA'))
    post('/krs/KRS002/transition',dict(target='APPROVED',actor='DOSEN_WALI'))
    # Explicit import demonstrates an inherited conflict; ordinary creation rejects it.
    post('/schedules/import',dict(schedule_id='SCH002',course_name='Aljabar',course_code='MK002',lecturer_name='Bu Ina',day='MONDAY',start_time='09:00',end_time='11:00',room_id='R1',num_students=35))
    print('Demo siap: KRS001 SUBMITTED, KRS002 APPROVED. Terapkan alternatif SCH001 untuk melihat REVISION + log 3 kanal.')

"""RFC 5545 weekly semester export with stable UID and increasing SEQUENCE."""
from datetime import date, datetime, timedelta, timezone

def escape(value):
    return str(value).replace('\\','\\\\').replace('\n','\\n').replace(';','\\;').replace(',','\\,').replace('\r','')

def fold(line):
    parts=[]; current=''
    for char in line:
        if len((current+char).encode('utf-8'))>75:
            parts.append(current); current=' '+char
        else: current+=char
    parts.append(current)
    return '\r\n'.join(parts)

def export_ical(service, start, end, krs_id=None):
    if isinstance(start,str): start=date.fromisoformat(start)
    if isinstance(end,str): end=date.fromisoformat(end)
    if start>end: raise ValueError('Semester end precedes start')
    selected=None
    if krs_id:
        record=service.krs.get(krs_id)
        if not record: raise ValueError('KRS not found')
        selected=set(record['schedule_ids'])
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//SEVIMA-Mini//Jadwal Ruangan//ID',
           'CALSCALE:GREGORIAN','METHOD:PUBLISH','BEGIN:VTIMEZONE','TZID:Asia/Jakarta',
           'BEGIN:STANDARD','DTSTART:19700101T000000','TZOFFSETFROM:+0700','TZOFFSETTO:+0700',
           'TZNAME:WIB','END:STANDARD','END:VTIMEZONE']
    with service.krs.lock:
        for schedule in service.list_schedules():
            if selected is not None and schedule.schedule_id not in selected: continue
            first=start+timedelta(days=(schedule.day.value-start.weekday())%7)
            if first>end: continue
            row=service.krs.db.execute('SELECT sequence FROM schedules WHERE id=?',(schedule.schedule_id,)).fetchone()
            until=datetime.combine(end,datetime.max.time(),timezone(timedelta(hours=7))).astimezone(timezone.utc)
            lines.extend(['BEGIN:VEVENT','UID:'+escape(schedule.schedule_id)+'@sevima-mini.local',
                'DTSTAMP:'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'),
                'SEQUENCE:'+str(row['sequence'] if row else 0),
                'DTSTART;TZID=Asia/Jakarta:'+datetime.combine(first,schedule.time_slot.start_time).strftime('%Y%m%dT%H%M%S'),
                'DTEND;TZID=Asia/Jakarta:'+datetime.combine(first,schedule.time_slot.end_time).strftime('%Y%m%dT%H%M%S'),
                'RRULE:FREQ=WEEKLY;UNTIL='+until.strftime('%Y%m%dT%H%M%SZ'),
                'SUMMARY:'+escape(schedule.course_name), 'LOCATION:'+escape(schedule.room.room_name),
                'DESCRIPTION:'+escape('Dosen: '+schedule.lecturer_name), 'END:VEVENT'])
    lines.append('END:VCALENDAR')
    return '\r\n'.join(fold(line) for line in lines)+'\r\n'

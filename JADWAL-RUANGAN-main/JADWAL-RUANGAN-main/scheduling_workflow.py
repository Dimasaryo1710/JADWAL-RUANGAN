"""Atomic scheduling operations and durable Observer subscriptions."""
import json
from datetime import datetime, time
from extensions import observer_key
from workflow import KRSInvalidator

class ScheduleConflictError(ValueError):
    pass

class TransactionalSchedulingMixin:
    def _restore(self):
        from schedule_system import Room, Schedule, DayOfWeek, TimeSlot, StudentObserver, LecturerObserver, AdminObserver
        with self.krs.lock:
            for row in self.krs.db.execute('SELECT payload FROM rooms'):
                obj=json.loads(row[0]); room=Room(**obj); self.rooms[room.room_id]=room
            for row in self.krs.db.execute('SELECT payload FROM schedules'):
                obj=json.loads(row[0]); obj['room']=self.rooms[obj.pop('room_id')]
                obj['day']=DayOfWeek[obj['day']]
                obj['time_slot']=TimeSlot(time.fromisoformat(obj.pop('start_time')),time.fromisoformat(obj.pop('end_time')))
                for key in ('created_at','updated_at'): obj[key]=datetime.fromisoformat(obj[key])
                schedule=Schedule(**obj); self.schedules[schedule.schedule_id]=schedule
            classes={cls.__name__:cls for cls in (StudentObserver,LecturerObserver,AdminObserver)}
            for row in self.krs.db.execute('SELECT payload FROM subscribers'):
                obj=json.loads(row[0]); obs=classes[obj['type']](*obj['args']);obs.schedule_ids=set(obj['scope']) if obj['scope'] is not None else None
                self._observers.append(obs)
        self.conflicts=self.conflict_detection.detect_schedule_conflicts(self.list_schedules())

    def attach(self, observer):
        key=observer_key(observer)
        for existing in self._observers:
            if observer_key(existing)==key:
                self._observers.remove(existing)
                break
        self._observers.append(observer)
        fields={'StudentObserver':('student_id','student_name'), 'LecturerObserver':('lecturer_id','lecturer_name'), 'AdminObserver':('admin_id','admin_name')}
        if type(observer).__name__ in fields:
            a,b=fields[type(observer).__name__]
            scope=getattr(observer,'schedule_ids',None)
            payload=dict(type=type(observer).__name__,args=[getattr(observer,a),getattr(observer,b),observer.email],scope=sorted(scope) if scope is not None else None)
            with self.krs.transaction():
                self.krs.db.execute('INSERT OR REPLACE INTO subscribers VALUES (?,?)',(key,json.dumps(payload)))

    def detach(self, observer):
        key=observer_key(observer)
        self._observers[:]=[o for o in self._observers if observer_key(o)!=key]
        with self.krs.transaction(): self.krs.db.execute('DELETE FROM subscribers WHERE id=?',(key,))

    def _deliver_event(self, event):
        from schedule_system import EventType
        payload=event['payload']; errors=[]
        ids={payload.get('schedule_id')}
        ids.update(payload.get(k,{}).get('schedule_id') for k in ('schedule_1','schedule_2'))
        for observer in list(self._observers):
            scope=getattr(observer,'schedule_ids',None)
            if scope is not None and not scope.intersection(ids): continue
            try: self.notifications.deliver(observer,EventType(event['event_type']),payload,event['event_id'])
            except Exception as exc: errors.append(type(exc).__name__)
        if errors: raise RuntimeError('Observer errors: '+','.join(errors))

    def notify(self, event_type, data):
        with self.krs.transaction(): self.krs.enqueue(event_type.value,data)
        self.dispatcher.dispatch()

    def _snapshot(self, schedule):
        return dict(schedule_id=schedule.schedule_id,course_name=schedule.course_name,course_code=schedule.course_code,
            lecturer_name=schedule.lecturer_name,day=schedule.day.name,start_time=schedule.time_slot.start_time.isoformat(),
            end_time=schedule.time_slot.end_time.isoformat(),room_id=schedule.room.room_id,num_students=schedule.num_students,
            krs_id=schedule.krs_id,created_at=schedule.created_at.isoformat(),updated_at=schedule.updated_at.isoformat())

    def _store_change(self, operation, schedule_id, schedule=None, allow_conflicts=False):
        from schedule_system import EventType, ConflictType
        with self.krs.lock:
            old=self.schedules.get(schedule_id)
            if operation=='create' and old or operation!='create' and not old: return False
            if operation!='delete':
                if schedule.schedule_id!=schedule_id or not self._validate_schedule(schedule): return False
                if old:
                    schedule.created_at=old.created_at
                    old_fields={k:v for k,v in self._snapshot(old).items() if k not in ("created_at","updated_at")}
                    new_fields={k:v for k,v in self._snapshot(schedule).items() if k not in ("created_at","updated_at")}
                    if old_fields==new_fields: return True
                    schedule.updated_at=datetime.now()
            proposed=[s for sid,s in self.schedules.items() if sid!=schedule_id]
            if operation!='delete': proposed.append(schedule)
            conflicts=self.conflict_detection.detect_schedule_conflicts(proposed)
            if not allow_conflicts and operation!='delete':
                resource=[c for c in conflicts if c.conflict_type in (ConflictType.ROOM_CONFLICT,ConflictType.LECTURER_CONFLICT)
                    and (c.schedule_1.schedule_id==schedule_id or c.schedule_2 and c.schedule_2.schedule_id==schedule_id)]
                related=self.krs.related_schedules(schedule_id)
                student=any(s.schedule_id in related and s.day==schedule.day and s.time_slot.overlaps_with(schedule.time_slot)
                            for s in proposed if s.schedule_id!=schedule_id)
                if resource or student: raise ScheduleConflictError('Schedule slot is occupied; reload alternatives')
            target=schedule if operation!='delete' else old
            event_type={'create':EventType.SCHEDULE_CREATED,'update':EventType.SCHEDULE_UPDATED,'delete':EventType.SCHEDULE_DELETED}[operation]
            with self.krs.transaction():
                if operation=='delete': self.krs.db.execute('DELETE FROM schedules WHERE id=?',(schedule_id,))
                else:
                    self.krs.db.execute('INSERT INTO schedules(id,payload,sequence) VALUES (?,?,0) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,sequence=sequence+1',
                                        (schedule_id,json.dumps(self._snapshot(schedule))))
                    if schedule.krs_id: self.krs.link(schedule.krs_id,schedule_id)
                affected=[]
                if operation in ('update','delete'):
                    affected=KRSInvalidator(self.krs).invalidate(schedule_id,'Schedule '+operation+': '+target.course_name)
                payload=target.to_dict();payload['affected_krs']=affected
                self.krs.enqueue(event_type.value,payload)
                for conflict in conflicts:
                    self.krs.enqueue(EventType.CONFLICT_DETECTED.value,conflict.to_dict())
            # No memory state or delivery changes before durable commit succeeds.
            if operation=='delete': self.schedules.pop(schedule_id)
            else: self.schedules[schedule_id]=schedule
            self.conflicts=conflicts
        self.dispatcher.dispatch()
        return True

    def import_schedule(self, schedule):
        """Explicit demo/import entry point for pre-existing conflicting data."""
        return self._store_change('create',schedule.schedule_id,schedule,allow_conflicts=True)

    def transition_krs(self, kid, target, actor, reason=''):
        from workflow import KRSStatus
        with self.krs.transaction():
            record=self.krs.get(kid)
            if not record: raise ValueError('KRS not found')
            if KRSStatus(target)==KRSStatus.SUBMITTED:
                chosen=[self.get_schedule(sid) for sid in record['schedule_ids']]
                if not chosen or any(s is None for s in chosen): raise ValueError('KRS contains missing schedules')
                for schedule in chosen:
                    if not self._validate_schedule(schedule): raise ValueError('Invalid capacity or time')
                    for other in self.list_schedules():
                        if other.schedule_id==schedule.schedule_id or other.day!=schedule.day or not other.time_slot.overlaps_with(schedule.time_slot): continue
                        if (other.room.room_id==schedule.room.room_id or other.lecturer_name.strip().casefold()==schedule.lecturer_name.strip().casefold()
                            or other.schedule_id in record['schedule_ids']): raise ScheduleConflictError('Resolve schedule conflicts before KRS submission')
            self.krs.transition(kid,target,actor,reason)
        return self.krs.get(kid)

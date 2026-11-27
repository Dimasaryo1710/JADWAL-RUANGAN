"""Interval index, persistent KRS records, notification audit and optional LLM ranking."""
import json
import logging
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone


class IntervalIndex:
    """Balanced BST augmented with maximum end times; half-open intervals."""
    def __init__(self, schedules):
        items = sorted(schedules, key=lambda s: s.time_slot.start_time)
        def build(lo, hi):
            if lo >= hi:
                return None
            mid = (lo + hi) // 2
            item = items[mid]
            left, right = build(lo, mid), build(mid + 1, hi)
            maximum = max([item.time_slot.end_time] + [n[3] for n in (left, right) if n])
            return item, left, right, maximum
        self.root = build(0, len(items))

    def query(self, slot):
        result = []
        def visit(node):
            if not node or node[3] <= slot.start_time:
                return
            item, left, right, _ = node
            visit(left)
            if item.time_slot.start_time >= slot.end_time:
                return
            if item.time_slot.overlaps_with(slot):
                result.append(item)
            visit(right)
        visit(self.root)
        return result


class KRSRepository:
    """Shared SQLite unit of work: schedule, KRS and outbox commit together."""
    def __init__(self, path=':memory:'):
        self.lock = threading.RLock()
        self.depth = 0
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS krs (
              krs_id TEXT PRIMARY KEY, student_id TEXT NOT NULL DEFAULT '',
              status TEXT NOT NULL DEFAULT 'DRAFT');
            CREATE TABLE IF NOT EXISTS enrollment (
              krs_id TEXT, schedule_id TEXT, PRIMARY KEY(krs_id, schedule_id));
            CREATE TABLE IF NOT EXISTS audit (
              id INTEGER PRIMARY KEY, krs_id TEXT, schedule_id TEXT,
              reason TEXT, changed_at TEXT);
            CREATE TABLE IF NOT EXISTS rooms (id TEXT PRIMARY KEY, payload TEXT);
            CREATE TABLE IF NOT EXISTS schedules (id TEXT PRIMARY KEY, payload TEXT, sequence INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS outbox (
              event_id TEXT PRIMARY KEY, event_type TEXT, payload TEXT,
              status TEXT DEFAULT 'PENDING', attempts INTEGER DEFAULT 0,
              created_at TEXT, last_error TEXT);
            CREATE TABLE IF NOT EXISTS deliveries (
              idempotency_key TEXT PRIMARY KEY, event_id TEXT, recipient TEXT,
              channel TEXT, payload TEXT, sent_at TEXT);
            CREATE TABLE IF NOT EXISTS subscribers (id TEXT PRIMARY KEY, payload TEXT);
        """)
        columns = {r[1] for r in self.db.execute('PRAGMA table_info(audit)')}
        for name in ('actor', 'from_status', 'to_status'):
            if name not in columns:
                self.db.execute(f'ALTER TABLE audit ADD COLUMN {name} TEXT')
        self.db.execute("UPDATE krs SET status=CASE status WHEN 'valid' THEN 'DRAFT' WHEN 'invalid' THEN 'REVISION' ELSE status END")
        self.db.commit()

    @contextmanager
    def transaction(self):
        with self.lock:
            outer = self.depth == 0
            if outer:
                self.db.execute('BEGIN IMMEDIATE')
            self.depth += 1
            try:
                yield
                if outer:
                    self.db.commit()
            except BaseException:
                if outer:
                    self.db.rollback()
                raise
            finally:
                self.depth -= 1

    def link(self, krs_id, schedule_id):
        with self.transaction():
            self.db.execute("INSERT OR IGNORE INTO krs(krs_id,status) VALUES (?, 'DRAFT')", (krs_id,))
            self.db.execute('INSERT OR IGNORE INTO enrollment VALUES (?,?)', (krs_id, schedule_id))

    def register(self, krs_id, student_id, schedule_ids):
        with self.transaction():
            old = self.get(krs_id)
            if old and old['status'] not in ('DRAFT', 'REVISION'):
                raise ValueError('KRS must be DRAFT or REVISION before editing')
            self.db.execute("INSERT INTO krs VALUES (?,?,'DRAFT') ON CONFLICT(krs_id) DO UPDATE SET student_id=excluded.student_id", (krs_id, student_id))
            self.db.execute('DELETE FROM enrollment WHERE krs_id=?', (krs_id,))
            for sid in set(schedule_ids):
                self.db.execute('INSERT INTO enrollment VALUES (?,?)', (krs_id, sid))

    def for_schedule(self, sid):
        with self.lock:
            return [r[0] for r in self.db.execute('SELECT krs_id FROM enrollment WHERE schedule_id=?', (sid,))]

    def related_schedules(self, sid):
        with self.lock:
            return {r[0] for r in self.db.execute('SELECT DISTINCT schedule_id FROM enrollment WHERE krs_id IN (SELECT krs_id FROM enrollment WHERE schedule_id=?)', (sid,))}

    def transition(self, kid, target, actor, reason='', schedule_id=None):
        from workflow import check_transition
        with self.transaction():
            old = self.get(kid)
            if not old:
                raise ValueError('KRS not found')
            current, new, who = check_transition(old['status'], target, actor)
            self.db.execute('UPDATE krs SET status=? WHERE krs_id=?', (new.value, kid))
            self.db.execute('INSERT INTO audit(krs_id,schedule_id,reason,changed_at,actor,from_status,to_status) VALUES (?,?,?,?,?,?,?)',
                (kid, schedule_id, reason, datetime.now(timezone.utc).isoformat(), who.value, current.value, new.value))

    def invalidate(self, krs_id, sid, reason):
        # Only submitted/approved records need a system transition.
        if self.get(krs_id)['status'] in ('SUBMITTED', 'APPROVED'):
            self.transition(krs_id, 'REVISION', 'SISTEM', reason, sid)

    def get(self, krs_id):
        with self.lock:
            row = self.db.execute('SELECT * FROM krs WHERE krs_id=?', (krs_id,)).fetchone()
            if not row:
                return None
            return dict(row, schedule_ids=[r[0] for r in self.db.execute('SELECT schedule_id FROM enrollment WHERE krs_id=?', (krs_id,))], audit=[dict(r) for r in self.db.execute('SELECT * FROM audit WHERE krs_id=? ORDER BY id', (krs_id,))])

    def list(self):
        with self.lock:
            return [self.get(r[0]) for r in self.db.execute('SELECT krs_id FROM krs ORDER BY krs_id')]

    def enqueue(self, event_type, payload):
        event_id = uuid.uuid4().hex
        self.db.execute('INSERT INTO outbox(event_id,event_type,payload,created_at) VALUES (?,?,?,?)',
            (event_id, event_type, json.dumps(payload), datetime.now(timezone.utc).isoformat()))
        return event_id

    def outbox(self):
        with self.lock:
            return [dict(row, payload=json.loads(row['payload'])) for row in self.db.execute('SELECT * FROM outbox ORDER BY rowid')]


class LogChannel:
    name = 'LOG'
    def send(self, recipient, payload, key):
        logging.info('%s %s recipient=%s %s', self.name, key, recipient, json.dumps(payload, ensure_ascii=False))

class EmailChannel(LogChannel):
    name = 'EMAIL'

class SMSChannel(LogChannel):
    name = 'SMS'

class PushChannel(LogChannel):
    name = 'PUSH'

class NotificationManager:
    """Swappable simulated channels, with a durable per-delivery idempotency key."""
    def __init__(self, repository):
        self.repository = repository
        self.channels = [EmailChannel(), SMSChannel(), PushChannel()]

    @property
    def events(self):
        return [dict(event=r['event_type'], data=r['payload'], event_id=r['event_id'],
                     status=r['status'], attempts=r['attempts'], timestamp=r['created_at'])
                for r in self.repository.outbox()]

    def once(self, event_id, recipient, channel, payload, action):
        repo = self.repository
        key = f'{event_id}:{recipient}:{channel}'
        with repo.transaction():
            if repo.db.execute('SELECT 1 FROM deliveries WHERE idempotency_key=?', (key,)).fetchone():
                return
            action(key)
            repo.db.execute('INSERT INTO deliveries VALUES (?,?,?,?,?,?)',
                (key, event_id, recipient, channel, json.dumps(payload), datetime.now(timezone.utc).isoformat()))

    def deliver(self, observer, event_type, payload, event_id):
        recipient = observer_key(observer)
        self.once(event_id, recipient, 'OBSERVER', payload, lambda _: observer.update(event_type, payload))
        errors = []
        for channel in self.channels:
            try:
                self.once(event_id, recipient, channel.name, payload,
                    lambda key, channel=channel: channel.send(getattr(observer, 'email', recipient), payload, key))
            except Exception as exc:
                errors.append(type(exc).__name__)
        if errors:
            raise RuntimeError('Channel delivery failed: ' + ','.join(errors))


def observer_key(observer):
    identity = next((getattr(observer, attr) for attr in ('student_id','lecturer_id','admin_id')
                     if isinstance(getattr(observer, attr, None), str)), str(id(observer)))
    return type(observer).__name__ + ':' + identity


class OutboxDispatcher:
    def __init__(self, repository, deliver, max_attempts=3):
        self.repository, self.deliver, self.max_attempts = repository, deliver, max_attempts
        self.lock = threading.RLock()

    def dispatch(self):
        # Lock prevents concurrent dispatchers on this service instance.
        with self.lock, self.repository.lock:
            if self.repository.depth:
                raise RuntimeError('Cannot dispatch before transaction commit')
            for event in self.repository.outbox():
                if event['status'] != 'PENDING':
                    continue
                try:
                    self.deliver(event)
                    status, error = 'SENT', None
                except Exception as exc:
                    status = 'FAILED' if event['attempts'] + 1 >= self.max_attempts else 'PENDING'
                    error = type(exc).__name__
                with self.repository.transaction():
                    self.repository.db.execute('UPDATE outbox SET status=?,attempts=attempts+1,last_error=? WHERE event_id=?',
                        (status, error, event['event_id']))


def rank_with_ai(candidates, count, original=None):
    """Optional external LLM ranks validated IDs. Failure uses local CSP ranking."""
    key = os.environ.get('OPENAI_API_KEY')
    if not key or not candidates:
        return candidates[:count]
    import requests
    pool = candidates[:30]
    try:
        response = requests.post('https://api.openai.com/v1/chat/completions',
            headers={'Authorization': f'Bearer {key}'}, timeout=20,
            json={'model': os.environ.get('OPENAI_MODEL', 'gpt-4o-mini'),
                  'response_format': {'type': 'json_object'},
                  'messages': [
                      {'role': 'system', 'content': 'You are a scheduling assistant. Rank candidate IDs by minimal student disruption and prefer morning/afternoon. Return JSON {"ids":[0,1,2]}. Use distinct IDs from input only.'},
                      {'role': 'user', 'content': __import__('rescheduling').bangun_prompt(pool, count, original)}]})
        response.raise_for_status()
        ids = json.loads(response.json()['choices'][0]['message']['content'])['ids']
        if (not isinstance(ids, list) or len(ids) != min(count, len(pool)) or
                any(type(i) is not int or i < 0 or i >= len(pool) for i in ids) or len(set(ids)) != len(ids)):
            raise ValueError('Invalid AI selection')
        return [dict(pool[i], source='openai') for i in ids]
    except Exception:
        logging.warning('AI ranking unavailable; using validated local constraint search')
        return candidates[:count]

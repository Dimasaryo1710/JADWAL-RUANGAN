"""KRS state machine: four states × four targets × three actors."""
from enum import Enum

class KRSStatus(str, Enum):
    DRAFT = 'DRAFT'
    SUBMITTED = 'SUBMITTED'
    APPROVED = 'APPROVED'
    REVISION = 'REVISION'

class Actor(str, Enum):
    MAHASISWA = 'MAHASISWA'
    DOSEN_WALI = 'DOSEN_WALI'
    SISTEM = 'SISTEM'

LEGAL_TRANSITIONS = frozenset({
    (KRSStatus.DRAFT, KRSStatus.SUBMITTED, Actor.MAHASISWA),
    (KRSStatus.REVISION, KRSStatus.SUBMITTED, Actor.MAHASISWA),
    (KRSStatus.SUBMITTED, KRSStatus.APPROVED, Actor.DOSEN_WALI),
    (KRSStatus.SUBMITTED, KRSStatus.REVISION, Actor.DOSEN_WALI),
    (KRSStatus.SUBMITTED, KRSStatus.REVISION, Actor.SISTEM),
    (KRSStatus.APPROVED, KRSStatus.REVISION, Actor.SISTEM),
})

def check_transition(current, target, actor):
    triple = KRSStatus(current), KRSStatus(target), Actor(actor)
    if triple not in LEGAL_TRANSITIONS:
        raise ValueError(f'Illegal KRS transition: {current} -> {target} by {actor}')
    return triple

class KRSInvalidator:
    def __init__(self, repository):
        self.repository = repository

    def invalidate(self, schedule_id, reason):
        affected = []
        for kid in self.repository.for_schedule(schedule_id):
            if self.repository.get(kid)['status'] in ('SUBMITTED', 'APPROVED'):
                self.repository.transition(kid, KRSStatus.REVISION, Actor.SISTEM, reason, schedule_id)
                affected.append(kid)
        return affected

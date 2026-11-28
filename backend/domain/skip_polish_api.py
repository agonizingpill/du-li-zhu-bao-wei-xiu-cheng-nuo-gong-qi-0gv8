from fastapi import APIRouter, Depends

from core.audit import record
from core.auth import actor, allow
from core.db import transaction
from domain import skip_polish_service as service
from domain.skip_polish_schemas import ConfirmSkipPolish, TrialSkipPolish

router = APIRouter()


@router.get('/skip_polish_trials')
def list_skip_polish_trials(user=Depends(actor)):
    with transaction() as conn:
        return service.list_trials(conn)


@router.post('/skip_polish_trials/trial')
def trial_skip_polish(data: TrialSkipPolish, user=Depends(actor)):
    allow(user, ('operator', 'reviewer'))
    with transaction() as conn:
        output = service.trial_skip_polish(conn, user, data)
        record(conn, user, 'skip_polish_trials.trial')
        return output


@router.post('/skip_polish_trials/confirm')
def confirm_skip_polish(data: ConfirmSkipPolish, user=Depends(actor)):
    # Removing a production operation is a review-level business constraint.
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.confirm_skip_polish(conn, user, data)
        record(conn, user, 'skip_polish_trials.confirm')
        return output

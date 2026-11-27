from fastapi import APIRouter, Depends

from src.controllers.access import identity, operator
from src.controllers.issuances import new_issuance, new_reversal, root_view
from src.schemas.issuances import IssuanceEntry, IssuanceInput, ReversalEntry, ReversalInput, RootSnapshot

router = APIRouter(prefix="/issuances", tags=["Issuances"])


@router.get("/root", response_model=RootSnapshot, dependencies=[Depends(identity)])
def root():
    return root_view()


@router.post("", response_model=IssuanceEntry, status_code=201)
def issue(form: IssuanceInput, user=Depends(operator)):
    return new_issuance(form, user)


@router.post("/{issuance_id}/reversal", response_model=ReversalEntry, status_code=201)
def reverse(issuance_id: int, form: ReversalInput, user=Depends(operator)):
    return new_reversal(issuance_id, form, user)

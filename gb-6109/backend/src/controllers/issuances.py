from fastapi import HTTPException

from src.config.resources import engine
from src.services import issuances


def root_view():
    with engine.begin() as db:
        return issuances.root_snapshot(db)


def new_issuance(data, user):
    with engine.begin() as db:
        try:
            return issuances.issue(db, data, user["username"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


def new_reversal(target_id, data, user):
    with engine.begin() as db:
        try:
            return issuances.reverse(db, target_id, data, user["username"])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

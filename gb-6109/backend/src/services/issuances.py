from time import time

from fastapi import HTTPException
from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from src.domain.ledger import (
    RecipeViolation,
    apply_changes,
    baseline_state,
    recipes_from_state,
    replay,
    state_from_values,
    values_from_state,
)
from src.domain.recipe import change_set
from src.models.issuances import issuances, reversals, root_state
from .audit import record

ROOT_ID = 1

APPLIED = "applied"
REJECTED = "rejected"


def _baseline_values():
    return values_from_state(baseline_state())


def _insert_root(db, ratios):
    rows = [dict(id=ROOT_ID, revision=0, ratios=ratios, updated_at=int(time()))]
    if db.dialect.name == "postgresql":
        db.execute(pg_insert(root_state).values(rows).on_conflict_do_nothing(index_elements=[root_state.c.id]))
    elif db.dialect.name == "mysql":
        db.execute(mysql_insert(root_state).values(rows).on_duplicate_key_update(id=root_state.c.id))
    else:
        try:
            db.execute(insert(root_state).values(rows))
        except IntegrityError:
            pass


def ensure_root(db):
    """Make the singleton root row exist; safe to call from reads and writes."""
    if db.scalar(select(root_state.c.id).where(root_state.c.id == ROOT_ID)) is None:
        _insert_root(db, _baseline_values())
    return db.execute(select(root_state).where(root_state.c.id == ROOT_ID)).mappings().one()


def _lock_root(db):
    """Serialise issuance and reversal on the root row.

    The lock is taken before reading the ledger, so a reversal counts every
    issuance that became effective before it acquired the root; a concurrent
    issuance waits its turn and then applies normally on the switched root.
    """
    ensure_root(db)
    return db.execute(
        select(root_state).where(root_state.c.id == ROOT_ID).with_for_update()
    ).mappings().one()


def _issuance_rows(db):
    return [dict(row) for row in db.execute(
        select(issuances).order_by(issuances.c.seq)
    ).mappings()]


def _applied_targets(db):
    return set(db.execute(
        select(reversals.c.target_id).where(reversals.c.status == APPLIED)
    ).scalars())


def _describe(row):
    return {
        "id": row["id"],
        "seq": row["seq"],
        "changes": row["changes"],
        "actor": row["actor"],
        "created_at": row["created_at"],
        "reversed": False,
    }


def _reversal_row(db, reversal_id):
    row = db.execute(select(reversals).where(reversals.c.id == reversal_id)).mappings().one()
    detail = dict(row)
    if detail["earliest_id"] is not None:
        earliest = db.execute(
            select(issuances).where(issuances.c.id == detail["earliest_id"])
        ).mappings().one()
        detail["earliest"] = _describe(earliest)
        detail["earliest"]["reversed"] = detail["earliest_id"] in _applied_targets(db)
    else:
        detail["earliest"] = None
    return detail


def list_issuances(db):
    rows = _issuance_rows(db)
    reversed_ids = _applied_targets(db)
    result = []
    for row in rows:
        entry = _describe(row)
        entry["reversed"] = row["id"] in reversed_ids
        result.append(entry)
    return result


def list_reversals(db):
    ids = db.execute(select(reversals.c.id).order_by(reversals.c.id.desc())).scalars()
    return [_reversal_row(db, reversal_id) for reversal_id in ids]


def root_snapshot(db):
    ensure_root(db)
    root = db.execute(select(root_state).where(root_state.c.id == ROOT_ID)).mappings().one()
    return {
        "revision": root["revision"],
        "updated_at": root["updated_at"],
        "recipes": recipes_from_state(state_from_values(root["ratios"])),
        "issuances": list_issuances(db),
        "reversals": list_reversals(db),
    }


def issue(db, data, actor):
    changes = change_set(data.changes, "changes")
    rows = [change.row() for change in changes]
    root = _lock_root(db)
    current = state_from_values(root["ratios"])
    try:
        updated = apply_changes(current, rows)
    except RecipeViolation as exc:
        raise HTTPException(422, f"签发后配比越界：{exc.detail}") from exc
    seq = (db.scalar(select(func.max(issuances.c.seq))) or 0) + 1
    change = db.execute(insert(issuances).values(
        seq=seq, changes=rows, actor=actor, created_at=int(time())
    ))
    issuance_id = change.inserted_primary_key[0]
    revision = root["revision"] + 1
    db.execute(update(root_state).where(root_state.c.id == ROOT_ID).values(
        revision=revision, ratios=values_from_state(updated), updated_at=int(time())
    ))
    record(db, "issue", actor, "issuance", issuance_id)
    return _issuance_row(db, issuance_id)


def _issuance_row(db, issuance_id):
    row = db.execute(select(issuances).where(issuances.c.id == issuance_id)).mappings().one()
    return _describe(row)


def reverse(db, target_id, data, actor):
    root = _lock_root(db)
    ledger = _issuance_rows(db)
    target = next((row for row in ledger if row["id"] == target_id), None)
    if target is None:
        raise HTTPException(404, "签发记录不存在")
    if target_id in _applied_targets(db):
        raise HTTPException(409, "该签发已经冲销，不能重复冲销")

    # Every previously reversed issuance stays out of the ledger, and this
    # reversal drops one more. Recompute in effective order from the baseline.
    excluded = _applied_targets(db) | {target_id}
    state, violation = replay(ledger, excluded)

    if violation is not None:
        change = db.execute(insert(reversals).values(
            target_id=target_id, status=REJECTED, earliest_id=violation.issuance_id,
            reason=f"{data.reason}｜重算退回：批次 #{violation.seq} {violation.detail}"[:320],
            revision=None, actor=actor, created_at=int(time()),
        ))
        reversal_id = change.inserted_primary_key[0]
        record(db, "reverse_rejected", actor, "issuance", target_id)
        return _reversal_row(db, reversal_id)

    revision = root["revision"] + 1
    db.execute(update(root_state).where(root_state.c.id == ROOT_ID).values(
        revision=revision, ratios=values_from_state(state), updated_at=int(time())
    ))
    change = db.execute(insert(reversals).values(
        target_id=target_id, status=APPLIED, earliest_id=None,
        reason=f"{data.reason}｜重算通过，已一次性切换生效根"[:320],
        revision=revision, actor=actor, created_at=int(time()),
    ))
    reversal_id = change.inserted_primary_key[0]
    record(db, "reverse_applied", actor, "issuance", target_id)
    return _reversal_row(db, reversal_id)

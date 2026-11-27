from dataclasses import dataclass
from typing import Mapping

from .fixtures import BASE
from .recipe import Change, Recipe


def baseline_state():
    """初始生效根：尚未签发时的基准配比。"""
    return {row["recipe"]: Recipe(row["recipe"], row["fine_bp"], row["coarse_bp"]) for row in BASE}


def state_from_values(values):
    return {
        code: Recipe(code, pair[0], pair[1])
        for code, pair in values.items()
    }


def values_from_state(state):
    return {code: [recipe.fine, recipe.coarse] for code, recipe in sorted(state.items())}


def recipes_from_state(state):
    return [
        {"recipe": code, "fine_bp": recipe.fine, "coarse_bp": recipe.coarse}
        for code, recipe in sorted(state.items())
    ]


class RecipeViolation(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Violation:
    issuance_id: int
    seq: int
    code: str
    detail: str


def apply_changes(state: Mapping[str, Recipe], rows):
    """在一份配比快照上套用一批改动；任一配方越界即抛出。"""
    changes = [row if isinstance(row, Change) else Change.from_row(row) for row in rows]
    updated = dict(state)
    for change in changes:
        try:
            recipe = change.apply(updated.get(change.code))
        except ValueError as exc:
            raise RecipeViolation(change.code, f"{change.code} {exc}") from exc
        if recipe.out_of_range():
            raise RecipeViolation(
                change.code,
                f"{change.code} 细料 {recipe.fine} / 粗料 {recipe.coarse} 超出 0–10000 基点",
            )
        updated[change.code] = recipe
    return updated


def replay(issuances, skipped, baseline=None):
    """按生效顺序重放签发；被跳过的签发视为未发生。

    返回 (最新快照, 最早的越界批次)。越界一旦出现就退回，不等待后续批次改回。
    """
    state = dict(baseline if baseline is not None else baseline_state())
    for item in issuances:
        if item["id"] in skipped:
            continue
        try:
            state = apply_changes(state, item["changes"])
        except RecipeViolation as exc:
            return state, Violation(item["id"], item["seq"], exc.code, exc.detail)
    return state, None

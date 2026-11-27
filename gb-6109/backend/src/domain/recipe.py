import re
from dataclasses import dataclass

CODE = re.compile(r"[A-Za-z0-9_-]{1,24}")


def recipe_code(row):
    code = row.get("recipe")
    if not isinstance(code, str) or not CODE.fullmatch(code):
        raise ValueError("配方号仅允许 1 至 24 位字母、数字、下划线或连字符")
    return code


@dataclass(frozen=True)
class Recipe:
    code: str
    fine: int
    coarse: int

    @classmethod
    def from_row(cls, row):
        if not isinstance(row, dict):
            raise ValueError("配方行必须是对象")
        code = recipe_code(row)
        fine, coarse = row.get("fine_bp"), row.get("coarse_bp")
        if type(fine) is not int or type(coarse) is not int or not 0 <= fine <= 10000 or fine + coarse != 10000:
            raise ValueError("细、粗料均需为非负整数基点，总和为 10000")
        return cls(code, fine, coarse)

    def out_of_range(self):
        return not (0 <= self.fine <= 10000 and 0 <= self.coarse <= 10000 and self.fine + self.coarse == 10000)


FIXED = "fixed"
DELTA = "delta"


@dataclass(frozen=True)
class Change:
    """一笔签发对单条配方的改动：定值给绝对配比，增减量给相对基点。"""

    code: str
    kind: str
    fine: int
    coarse: int

    @classmethod
    def from_row(cls, row):
        if not isinstance(row, dict):
            raise ValueError("配方改动必须是对象")
        code = recipe_code(row)
        has_fixed = "fine_bp" in row or "coarse_bp" in row
        has_delta = "fine_delta" in row or "coarse_delta" in row
        if has_fixed and has_delta:
            raise ValueError(f"{code} 一次改动只能选定值或增减量")
        if has_fixed:
            recipe = Recipe.from_row(row)
            return cls(code, FIXED, recipe.fine, recipe.coarse)
        if not has_delta:
            raise ValueError(f"{code} 需给出 fine_bp/coarse_bp 或 fine_delta/coarse_delta")
        fine, coarse = row.get("fine_delta"), row.get("coarse_delta")
        if coarse is None and type(fine) is int:
            coarse = -fine
        if fine is None and type(coarse) is int:
            fine = -coarse
        if type(fine) is not int or type(coarse) is not int or fine + coarse != 0:
            raise ValueError(f"{code} 增减量须为对开的整数基点：细料与粗料一增一减，合计为 0")
        if abs(fine) > 10000:
            raise ValueError(f"{code} 增减量超出 ±10000 基点")
        return cls(code, DELTA, fine, coarse)

    def apply(self, current):
        if self.kind == FIXED:
            return Recipe(self.code, self.fine, self.coarse)
        if current is None:
            raise ValueError(f"配方 {self.code} 没有基准，无法按增减量改动")
        return Recipe(self.code, current.fine + self.fine, current.coarse + self.coarse)

    def row(self):
        if self.kind == FIXED:
            return {"recipe": self.code, "fine_bp": self.fine, "coarse_bp": self.coarse}
        return {"recipe": self.code, "fine_delta": self.fine, "coarse_delta": self.coarse}


def recipe_set(rows, name):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ValueError(f"{name} 须为 1 至 32 条配方")
    recipes = [Recipe.from_row(row) for row in rows]
    if len({recipe.code for recipe in recipes}) != len(recipes):
        raise ValueError(f"{name} 含重复配方号")
    return recipes


def change_set(rows, name):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
        raise ValueError(f"{name} 须为 1 至 32 条配方改动")
    changes = [Change.from_row(row) for row in rows]
    if len({change.code for change in changes}) != len(changes):
        raise ValueError(f"{name} 含重复配方号")
    return changes

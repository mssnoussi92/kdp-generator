"""Conversions d'unités. Le moteur travaille en pouces (comme KDP), les dessins en mm."""

PT_PER_INCH = 72.0
MM_PER_INCH = 25.4


def inch_to_pt(v: float) -> float:
    return v * PT_PER_INCH


def mm_to_pt(v: float) -> float:
    return v / MM_PER_INCH * PT_PER_INCH


def inch_to_mm(v: float) -> float:
    return v * MM_PER_INCH


def mm_to_inch(v: float) -> float:
    return v / MM_PER_INCH


def pt_to_mm(v: float) -> float:
    return v / PT_PER_INCH * MM_PER_INCH

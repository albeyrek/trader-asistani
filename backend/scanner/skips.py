"""Taramada hata verip atlanan adımlar. Yan adımlar taramayı durdurmaz; ama atlandıkları da gizli kalmamalı: sağlık ekranı buradan okur
(Aralık 2026: bilanço takvimi günlerce boş kaldı, hata yalnızca bulut kaydındaydı)."""
NOTES: list[str] = []


def note(step: str, exc: object = None) -> None:
    print(f"  ! {step}" + (f": {exc!r}" if isinstance(exc, BaseException) else f": {exc}" if exc else ""), flush=True)
    if step not in NOTES:
        NOTES.append(step)

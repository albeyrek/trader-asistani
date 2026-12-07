"""Zamanlanmış işlerde mükerrer çalıştırma denetimi (ağ gerekmez): cd backend && python -m pytest -q"""
import datetime as dt

from scanner import dispatch_guard as g

UTC = dt.timezone.utc


def t(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC)


def test_cron_days():
    assert g.cron_days("1-5") == {0, 1, 2, 3, 4}  # pazartesi-cuma
    assert g.cron_days("6") == {5}  # cumartesi
    assert g.cron_days("0,7") == {6}  # pazar
    assert g.cron_days("*") == set(range(7))


def test_last_slot():
    bist, us = "45 15 * * 1-5", "15 22 * * 1-5"
    # Pazartesi 7 Aralık 2026
    assert g.last_slot(bist, t("2026-12-07T21:00")) == t("2026-12-07T15:45")
    assert g.last_slot(bist, t("2026-12-07T15:45")) == t("2026-12-07T15:45")
    # saatinden önce: önceki iş günü (cuma)
    assert g.last_slot(bist, t("2026-12-07T10:00")) == t("2026-12-04T15:45")
    # ABD taraması ertesi gün geç gelirse önceki akşamın saati
    assert g.last_slot(us, t("2026-12-05T03:39")) == t("2026-12-04T22:15")
    assert g.last_slot("30 4 * * *", t("2026-12-07T15:59")) == t("2026-12-07T04:30")
    assert g.last_slot("0 5 * * 6", t("2026-12-07T15:00")) == t("2026-12-05T05:00")


def test_parse_slot():
    assert g.parse_slot("2026-12-07T15:45:00Z") == t("2026-12-07T15:45")


def run(id, status="completed", conclusion="success", title="Gunluk tarama BIST"):
    return {"id": id, "run_number": id, "event": "workflow_dispatch", "status": status, "conclusion": conclusion,
            "display_title": title}


def test_blocking_run():
    own = run(10, "in_progress", None)
    assert g.blocking_run([own], own) is None  # kendisi sayılmaz
    assert g.blocking_run([run(5), own], own)["id"] == 5  # önceki başarılı
    assert g.blocking_run([run(5, "in_progress", None), own], own)["id"] == 5  # önceki sürüyor
    assert g.blocking_run([run(5, "queued", None), own], own)["id"] == 5
    assert g.blocking_run([run(5, conclusion="failure"), own], own) is None  # önceki çöktü: yedek çalışsın
    assert g.blocking_run([run(5, conclusion="cancelled"), own], own) is None
    assert g.blocking_run([run(5, title="Gunluk tarama BIST+US"), own], own) is None  # başka piyasa
    assert g.blocking_run([run(12), own], own) is None  # sonra başlayan bunu durdurmaz (ikisi birden atlamasın)


def test_manual_run_always_runs():
    assert g.decide("", "", t("2026-12-07T18:00")) == (True, "elle başlatıldı")

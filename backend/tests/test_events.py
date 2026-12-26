"""Bilanço takvimi: Nasdaq susarsa Yahoo, o da susarsa önceki tarihler; sağlık ekranı eksikliği söyler."""
import json
from datetime import date, timedelta

import pandas as pd
import pytest

from scanner import events, health

TODAY = date(2026, 12, 28)


def ev(d: date, source: str = "Nasdaq", status: str = "expected") -> dict:
    return {"date": d.isoformat(), "status": status, "source": source, "time": None}


def down(*_):
    raise OSError("Read timed out")


@pytest.fixture(autouse=True)
def hizli(monkeypatch, tmp_path):
    monkeypatch.setattr(events, "REQUEST_PAUSE_SEC", 0)
    monkeypatch.setattr(events, "DATA_DIR", tmp_path)
    monkeypatch.setattr(events, "EVENTS_FILE", tmp_path / "events.json")
    monkeypatch.setattr(events, "STATUS_FILE", tmp_path / "events_status.json")


def test_nasdaq_calisirken_yahoo_sorulmaz(monkeypatch):
    monkeypatch.setattr(events, "_nasdaq_day", lambda d: {"US:AAA": ev(d)} if d in (date(2026, 12, 24), date(2027, 1, 14)) else {})
    monkeypatch.setattr(events, "_yahoo_day", lambda *a: pytest.fail("Yahoo sorulmamalı"))
    out, info = events.us_calendar(TODAY, {"US:ESKI": ev(date(2027, 1, 5))})
    assert out == {"US:AAA": ev(date(2027, 1, 14))}      # geçmiş yerine yaklaşan tarih; cevap gelen günün eski kaydı taşınmaz
    assert info["source"] == "Nasdaq" and info["missing"] == 0


def test_nasdaq_susunca_yahoo_devreye_girer(monkeypatch):
    calls = []
    monkeypatch.setattr(events, "_nasdaq_day", lambda d: calls.append(d) or down())
    monkeypatch.setattr(events, "_yahoo_day", lambda d, t: {"US:JPM": ev(d, "Yahoo", "estimated")} if d == date(2027, 1, 14) else {})
    out, info = events.us_calendar(TODAY)
    assert len(calls) == events.NASDAQ_GIVE_UP             # 19 gün boyunca beklenmez
    assert out["US:JPM"]["status"] == "estimated" and info["source"] == "Yahoo" and info["missing"] == 0
    assert "şirket değiştirebilir" in events.event_note(out["US:JPM"], date(2027, 1, 12))


@pytest.mark.parametrize("empty", [down, lambda *a: {}])   # hata ya da günlerce boş cevap: ikisi de "takvim yok" demek
def test_ikisi_de_susunca_onceki_tarihler_korunur(monkeypatch, empty):
    monkeypatch.setattr(events, "_nasdaq_day", empty)
    monkeypatch.setattr(events, "_yahoo_day", empty)
    monkeypatch.setattr(events, "bist_calendar", lambda *a: {})
    old = {"US:JPM": ev(date(2027, 1, 14)), "US:GECMIS": ev(TODAY - timedelta(days=3)), "US:COKESKI": ev(date(2026, 11, 4)),
           "BIST:AKBNK": ev(date(2027, 2, 2), "KAP", "estimated")}
    events.EVENTS_FILE.write_text(json.dumps(old), encoding="utf-8")
    events.STATUS_FILE.write_text(json.dumps({"US": {"last_ok": "2026-12-20T22:20:00+00:00"}}), encoding="utf-8")
    out = events.build({"US": {"JPM", "GECMIS", "COKESKI"}, "BIST": {"AKBNK"}}, TODAY)
    assert out["US:JPM"]["date"] == "2027-01-14" and out["US:GECMIS"]["status"] == "reported"
    assert "US:COKESKI" not in out and "BIST:AKBNK" in out
    assert events.load() == out and events.load_status()["US"]["last_ok"].startswith("2026-12-20")


def test_yahoo_satirlari(monkeypatch):
    import yfinance as yf
    df = pd.DataFrame({"Event Start Date": pd.to_datetime(["2026-12-24 21:00", "2026-12-24 13:30", "2026-12-25 02:00"], utc=True),
                       "Timing": ["AMC", "BMO", "AMC"], "EPS Estimate": [1.234, None, 0.5], "Reported EPS": [1.3, None, 0.6]}, index=["BRK-B", "YOK", "GECE"])
    monkeypatch.setattr(yf, "Calendars", lambda **k: type("C", (), {"get_earnings_calendar": lambda self, **q: df})())
    out = events._yahoo_day(date(2026, 12, 24), TODAY)
    assert set(out) == {"US:BRK.B", "US:GECE"}             # sonucu gelmeyen geçmiş bilanço alınmaz; saat New York'a göre
    assert out["US:BRK.B"]["time"] == "kapanış sonrası" and out["US:BRK.B"]["eps_forecast"] == "$1.23"


def test_saglik_bos_takvimi_soyler():
    now = pd.Timestamp("2026-12-28T16:00:00Z")
    ok = {"count": 71, "source": "Yahoo", "last_ok": "2026-12-26T01:20:00+00:00"}
    st = lambda **k: health.calendar_checks({"US": {**ok, **k}}, now)[0]["status"]  # noqa: E731
    assert (st(), st(count=0), st(last_ok=None), st(last_ok="2026-12-21T22:20:00+00:00")) == ("ok", "warn", "warn", "warn")
    assert health.calendar_checks({}, now) == []

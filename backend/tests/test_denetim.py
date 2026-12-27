"""Aralık 2026 denetimi: sessizce çalışmayan korumalar bir daha gizli kalmasın."""
import json
from datetime import date

import pandas as pd
import pytest

from scanner import assistant, health, kap_history, news, rates, skips


def cand(sym: str) -> dict:
    return {"symbol": sym, "market": "US", "news": [], "checks": [{"label": "Haberler", "ok": False, "text": "Kayda değer haber yok"}, {"label": "Trend"}]}


def row(sym: str, **k) -> pd.Series:
    return pd.Series({"market": "US", "symbol": sym, "yf_symbol": sym, "name": f"{sym} Inc.", "volatility": "Düşük", "combined_score": 50.0,
                      "news_score": None, "news_risk": "Düşük", "overall_risk": "Düşük", "alerts": "[]", "top_news": None, **k})


CLEAN = {"news_score": 3.0, "news_positive": 2, "news_negative": 0, "news_risk": "Düşük", "overall_risk": "Düşük", "alerts": "[]", "top_news": "[]"}


def test_haberi_okunmamis_aday_listeye_girmeden_okunur():
    asked = []

    def read(r):
        asked.append(r["symbol"])
        return {**CLEAN, "news_risk": "Yüksek", "overall_risk": "Yüksek"} if r["symbol"] == "KOTU" else CLEAN

    syms = ["OKUNMUS", "KOTU", "TEMIZ", "SIRADA"]
    picked, rejected = assistant.pick([cand(s) for s in syms], 2, {s: row(s) for s in syms}, {"US:OKUNMUS"}, read)
    assert [c["symbol"] for c in picked] == ["OKUNMUS", "TEMIZ"] and rejected == ["KOTU"]
    assert asked == ["KOTU", "TEMIZ"]                       # okunmuş olan ve listeye sığmayan sorulmaz
    assert "2 olumlu" in picked[1]["checks"][0]["text"]


def test_haber_kaynagi_susarsa_haber_yok_denmez():
    picked, rejected = assistant.pick([cand("A")], 3, {"A": row("A")}, set(), lambda r: None)
    assert not rejected and "okunamadı" in picked[0]["checks"][0]["text"]


def test_ag_verilmezse_internete_cikilmaz():
    picked, _ = assistant.pick([cand("A"), cand("B")], 1, {}, set(), None)
    assert [c["symbol"] for c in picked] == ["A"] and picked[0]["checks"][0]["text"] == "Kayda değer haber yok"


@pytest.mark.parametrize("title,risk", [("ACME files for Chapter 11 bankruptcy", "Yüksek"), ("ACME opens new office", "Düşük"), (None, "Düşük")])
def test_tek_hissenin_haberi(monkeypatch, tmp_path, title, risk):
    monkeypatch.setattr(news, "ITEMS_FILE", tmp_path / "items.parquet")
    monkeypatch.setattr(news, "ARCHIVE_FILE", tmp_path / "archive.parquet")
    now = pd.Timestamp.now(tz="UTC")
    items = [] if title is None else [{"symbol": "ACME", "market": "US", "source": "Yahoo Finance", "published": now, "title": title,
                                       "summary": "", "url": "u", "kap_subject": ""}]
    monkeypatch.setattr(news, "fetch_yahoo_news", lambda *a: items)
    out = news.read_symbol(row("ACME", name="Acme Inc."))
    assert out["news_risk"] == risk
    assert bool(assistant.news_passes(pd.DataFrame([{**row("ACME").to_dict(), **out}])).iloc[0]) == (risk != "Yüksek")


def test_yalnizca_genel_duyuru_olan_gun_yeniden_sorulmaz(monkeypatch, tmp_path):
    monkeypatch.setattr(kap_history, "DATA_DIR", tmp_path)
    monkeypatch.setattr(kap_history, "HISTORY_FILE", tmp_path / "kap.parquet")
    asked = []
    general = {"subject": "Genel Açıklama", "summary": "MKK duyurusu", "stockCodes": None, "publishDate": "20.12.2026 10:00:00", "disclosureIndex": 1}
    monkeypatch.setattr(kap_history, "_query", lambda d: asked.append(d) or [general])
    for _ in range(2):
        kap_history.update(date(2026, 12, 19), date(2026, 12, 20), pause=0)
    assert len(asked) == 2


def test_saglik_yeni_kontroller(monkeypatch, tmp_path):
    prices = pd.DataFrame({"yf_symbol": "XU100.IS", "date": pd.to_datetime(["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"])})
    lists = lambda *d: health.list_checks([{"market": "BIST", "date": x} for x in d], prices)[0]  # noqa: E731
    assert lists("2026-12-21", "2026-12-22", "2026-12-23")["status"] == "ok"
    assert lists("2026-12-21", "2026-12-23")["detail"].endswith("22.12") and lists("2026-12-21", "2026-12-23")["status"] == "warn"
    scan = pd.DataFrame({"market": ["BIST", "BIST", "US", "US"], "market_cap": [1.0, 2.0, None, None]})
    assert [c["status"] for c in health.coverage_checks(scan)] == ["ok", "warn"]
    monkeypatch.setattr(rates, "FILE", tmp_path / "yok.json")
    assert health.rate_check(date(2027, 1, 5))["status"] == "ok" and health.rate_check(date(2027, 3, 1))["status"] == "warn"


def test_atlanan_adim_saglik_ekranina_cikar(monkeypatch):
    monkeypatch.setattr(skips, "NOTES", [])
    base = {"overall": "ok", "checks": []}
    assert health.finish(base)["overall"] == "ok"
    skips.note("arena", ValueError("x"))
    skips.note("arena", ValueError("y"))
    out = health.finish(health.finish(base))
    assert out["overall"] == "warn" and len(out["checks"]) == 1 and "1 adım atlandı: arena" in out["checks"][0]["detail"]
    assert health.finish({"overall": "error", "checks": []})["overall"] == "error"
    json.dumps(out)

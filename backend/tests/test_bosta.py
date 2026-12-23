import json

import numpy as np
import pandas as pd

from scanner import bostalab, paper, rates


def test_tcmb_tablosu_okunur_ve_siralanir():
    page = "<script>01.01.20 9.00 9.00</script><td>23.10.26</td><td>34.50</td><td>39.00</td><td>20.02.02</td><td>57,00</td><td>62,00</td>"
    assert rates.parse(page) == [["2002-02-20", 57.0], ["2026-10-23", 34.5]]


def test_bozuk_sayfa_eski_kopyayi_ezmez(tmp_path, monkeypatch):
    monkeypatch.setattr(rates, "FILE", tmp_path / "f.json")
    resp = type("R", (), {"text": "<td>23.10.26</td><td>34.50</td><td>39.00</td>", "raise_for_status": lambda self: None})()
    monkeypatch.setattr(rates.requests, "get", lambda *a, **k: resp)
    assert rates.refresh() is False and not rates.FILE.exists()
    s = rates.load(0.5)
    seed = json.loads(rates.SEED_FILE.read_text(encoding="utf-8"))
    assert len(s) == len(seed) >= rates.MIN_ROWS and np.isclose(s.iloc[-1], seed[-1][1] * 0.5) and s.index.is_monotonic_increasing


def _run(idle, rate=None, closes=None):
    n = 60
    d = pd.bdate_range("2025-01-06", periods=n)
    c = np.full(n, 100.0) if closes is None else closes
    bar = lambda s: pd.DataFrame({"date": d, "yf_symbol": s, "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1e7})  # noqa: E731
    prices = pd.concat([bar("AAA.IS"), bar(paper.MAIN_INDEX["BIST"])])
    sig = pd.DataFrame([{"date": d[0], "symbol": "AAA", "yf": "AAA.IS", "entry_low": 1.0, "entry_high": 2.0, "stop": 0.5, "target1": 9.0,
                         "atr": 1.0, "exit_rule": None, "risk_scale": 1.0, "regime": ""}])  # bölgeye hiç gelmez: para hep boşta
    return paper.simulate(sig, prices, "BIST", start="2025-01-06", idle=idle, idle_rate=rate), d


def test_bosta_para_takvim_gunuyle_faiz_alir_ve_varsayilan_degismez():
    rate = pd.Series({pd.Timestamp("2024-01-01"): 36.5})
    cash, d = _run("cash", rate)
    assert cash["return_pct"] == 0.0  # idle="cash" iken oran verilse de faiz yok
    fund, _ = _run("fund", rate)
    days = (d[-1] - d[1]).days
    expected = np.prod([1 + 0.001 * k for k in np.diff(d[1:].to_numpy()).astype("timedelta64[D]").astype(int)]) - 1
    assert np.isclose(fund["return_pct"], expected * 100, atol=0.01) and fund["return_pct"] > 0.1 * days


def test_ilan_edilmemis_oran_kullanilmaz():
    future = pd.Series({pd.Timestamp("2026-01-01"): 99.0})
    assert _run("fund", future)[0]["return_pct"] == 0.0


def _row(g75=6, dd=-30.0, idx_dd=-36.0):
    r = lambda c, x, e, l: {"cagr": c, "max_dd": x, "years": {"2020": e, "2024": l}, "trades": 1000}  # noqa: E731,E741
    return {"nakit": r(40, -30.0, 10, 10), "fon75": r(40 + g75, dd, 12, 20), "fon60": r(40 + g75 * 0.8, dd, 11, 18), "fon90": r(48, dd, 13, 22),
            "endeks": r(45, idx_dd, 15, 15)}


def test_karar():
    assert bostalab.decide([_row()] * 20)["pass"]
    assert not bostalab.decide([_row(g75=2)] * 20)["checks"]["fon75>=+3"]
    assert not bostalab.decide([_row(dd=-31.0)] * 20)["checks"]["dusus"]
    assert not bostalab.decide([_row(idx_dd=-20.0)] * 20)["checks"]["endeksten_dengeli>=14"]


def test_uygulama_ozeti_yalniz_bist_icin_ve_oran_bilgisiyle():
    d = pd.bdate_range("2025-01-06", periods=30)
    bar = lambda s: pd.DataFrame({"date": d, "yf_symbol": s, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1e7})  # noqa: E731
    prices = pd.concat([bar("AAA.IS"), bar(paper.MAIN_INDEX["BIST"])])
    sig = pd.DataFrame([{"date": d[0], "symbol": "AAA", "yf": "AAA.IS", "entry_low": 1.0, "entry_high": 2.0, "stop": 0.5, "target1": 9.0,
                         "atr": 1.0, "exit_rule": None, "risk_scale": 1.0, "regime": ""}])
    s = paper.idle_fund(sig, prices, "BIST", "2025-01-06", {})
    assert s["return_pct"] > 1.0 and s["net_share"] == rates.FUND_NET and np.isclose(s["rate_pct"], rates.load().iloc[-1], atol=0.06)
    json.dumps(s)
    assert paper.idle_fund(sig, prices, "US", "2025-01-06", {}) is None

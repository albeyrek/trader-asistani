"""Küçük alım kuralı (paper.simulate min_fill) ve önceden yazılmış karar şartı (kucukalimlab)."""
import pandas as pd

from scanner import kucukalimlab as lab
from scanner import paper

DAYS = pd.bdate_range("2026-11-02", periods=30)


def _row(day, sym):
    # planlanan alım 166 adet (1.660 $): altı alımdan sonra kasada birkaç adetlik para kalır
    return {"date": day, "symbol": sym, "yf": sym, "entry_low": 9.9, "entry_high": 10.1, "stop": 9.4, "target1": 20.0, "atr": 0.3,
            "exit_rule": {"target": "plan", "hold": 20}, "risk_scale": 1.0}


def _prices(syms, volume=1e7):
    return pd.concat([pd.DataFrame({"yf_symbol": s, "date": DAYS, "open": 10.0, "high": 10.05, "low": 9.95, "close": 10.0, "volume": volume})
                      for s in [*syms, "^GSPC"]], ignore_index=True)


def _run(min_fill, n=8, signals_on=6, days=12, **kw):
    syms, fills = [f"S{i}" for i in range(n)], []
    r = paper.simulate(pd.DataFrame([_row(DAYS[signals_on], s) for s in syms]), _prices(syms, **kw), "US", start="2026-10-30",
                       min_fill=min_fill, fills=fills, end=str(DAYS[days].date()))
    return r, fills


def test_kasa_bitince_kucuk_alim_yer_tutmaz():
    now, f0 = _run(0.0)
    new, f1 = _run(0.5)
    assert [x[1] for x in f0][:4] == ["S0", "S1", "S2", "S3"]
    assert f0[-1][3] < 0.5 * f0[-1][2] and f0[-1][4] == "para"          # bugünkü düzen: son alım kasada kalan kadar
    assert all(x[3] >= 0.5 * x[2] for x in f1) and len(f1) < len(f0)    # kural: yarım plandan küçüğü yok
    assert new["open_count"] == now["open_count"] - 1


def test_kural_kapaliyken_sonuc_ayni():
    syms = [f"S{i}" for i in range(8)]
    sig, px = pd.DataFrame([_row(DAYS[6], s) for s in syms]), _prices(syms)
    assert paper.simulate(sig, px, "US", start="2026-10-30") == paper.simulate(sig, px, "US", start="2026-10-30", min_fill=0.0, fills=[])


def test_bekleyen_emir_omru_bitince_silinir_ve_para_acilinca_alinir():
    """Para yokken emir bekler; süresi içinde para açılırsa alınır, açılmazsa düşer."""
    syms = [f"S{i}" for i in range(7)]
    px = _prices(syms)
    sig = pd.DataFrame([_row(DAYS[6], s) for s in syms])
    for freed, got in ((8, True), (14, False)):  # S0'ın hedefe ulaştığı gün: emir ömrü (5 iş günü) içinde / dışında
        p = px.copy()
        p.loc[(p["yf_symbol"] == "S0") & (p["date"] == DAYS[freed]), "high"] = 25.0
        fills = []
        paper.simulate(sig, p, "US", start="2026-10-30", min_fill=0.5, fills=fills, end=str(DAYS[20].date()))
        late = [x for x in fills if x[0] >= DAYS[freed]]
        assert bool(late) is got, (freed, fills)


def test_hacim_siniri_da_sayilir():
    _, fills = _run(0.0, n=1, volume=2000)
    assert fills and fills[0][4] == "hacim" and lab.fill_stats(fills)["small"] == 1
    assert _run(0.5, n=1, volume=2000)[1] == []


def _sum(cagr, dd, years, small=0.3):
    return {"cagr": cagr, "max_dd": dd, "ratio": round(cagr / -dd, 3), "years": years, "small_share": small}


def _pair(gain=0.0, near=1.0, small=0.3):
    base = {"2021": 5.0, "2022": 5.0, "2023": 5.0, "2024": 5.0}
    up = {y: v + gain for y, v in base.items()}
    return {"simdiki": _sum(5.0, -40.0, base, small), "m50": _sum(5.0 + gain, -40.0, up), "m25": _sum(5.0 + near, -40.0, up),
            "m75": _sum(5.0 + near, -40.0, up)}


def test_karar_sarti():
    good, flat = _pair(4.0), _pair(0.0, near=0.0)
    assert lab.decide(good, [good] * 14 + [flat] * 6)["verdict"] == "GEÇTİ"
    assert lab.decide(good, [good] * 13 + [flat] * 7)["verdict"] == "GEÇMEDİ"
    assert lab.decide(good, [_pair(4.0, near=-1.0)] * 20)["verdict"] == "GEÇMEDİ"      # komşular tutmuyor
    assert lab.decide(_pair(4.0, small=0.04), [good] * 20)["verdict"] == "ETKİSİZ"     # kural neredeyse hiç devreye girmiyor

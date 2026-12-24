"""Pusula: endeksin kendi ortalamasına göre yeri, kısa ve orta vade için işe yarar bir yön/risk göstergesi mi?

python -m scanner.pusulalab        (bulutta: .github/workflows/analyst.yml, modül "pusulalab")

Kullanıcı isteği (24 Aralık 2026): model kısa ve orta vadede iyi bir pusula olsun. Hisse seçimini değiştirmeden önce sınanan soru: "piyasada olmalı mı,
kenarda mı durmalı?" Veri: BIST 100 (1997'den) ve S&P 500 (1928'den). 2016 öncesi bu projede hiçbir kural seçiminde kullanılmadı: ESKİ dönem asıl
sınav, YENİ dönem (2016-) doğrulama.
Gösterge (yalnızca o günün kapanışına kadar): endeks n günlük ortalamasının üstünde mi? Sık dönmesin diye bant: ortalamanın %b üstüne çıkınca YEŞİL,
%b altına inince KIRMIZI, arada önceki renk sürer. Renk ertesi günün kapanışından itibaren uygulanır; her geçiş %0,2 masraf.
  orta vade: n=200, b=%2, ufuk 60 iş günü (komşular n=150 ve 250)      kısa vade: n=50, b=%1, ufuk 20 iş günü (komşular n=40 ve 60)
Karşılaştırma: "pusula" = yeşilde endekste, kırmızıda nakitte; "hep endekste". Nakit: BIST'te TCMB gecelik faizi x 0,75 (rates.py; tablo 2002'den,
bu yüzden BIST portföyü Mart 2002'den), ABD'de faizsiz (temkinli). Temettü yok.
RİSK PUSULASI kabulü (piyasa ve vade başına; hepsi):
  1) en büyük düşüş hem ESKİ hem YENİ dönemde hep-endekstekinin en çok 0,75 katı
  2) yıllık getiri iki dönemde de hep-endekstekinden en çok 1 puan düşük
  3) ESKİ dönemde iki komşu da (1) ve (2)'yi sağlıyor
YÖN PUSULASI kabulü (ek; hepsi): yeşildeki ufuk getirisi ortalaması kırmızıdakinden yüksek ve yükselme sıklığı en az 5 puan fazla, iki dönemde de;
  ESKİ dönemde ortalama farkının t'si >= 2 (örtüşmeyen örneklerle).
Geçen pusula uygulamada bilgi kartı olarak önerilir: risk pusulası "ne kadar temkinli olmalı", yön pusulası "yükselme olasılığı" der. Geçmeyen vade için
uygulama yön söylemez. Öneri kuralları bu deneyle değişmez.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import paper, rates
from .config import DATA_DIR
from .prices import download_prices

OUT_FILE = DATA_DIR / "model" / "pusulalab_test.json"
SPLIT = pd.Timestamp("2016-01-01")
START = {"BIST": "2002-03-01", "US": "1930-01-01"}  # portföy karşılaştırmasının başı
SPECS = {"orta": {"n": 200, "band": 0.02, "horizon": 60, "neighbors": (150, 250)}, "kisa": {"n": 50, "band": 0.01, "horizon": 20, "neighbors": (40, 60)}}
SWITCH_COST = 0.002
MIN_YEARS = 5


def compass(close: pd.Series, n: int, band: float) -> pd.Series:
    """True = yeşil. Bant içinde önceki renk sürer; ortalama oluşmadan renk yok (NaN)."""
    ma = close.rolling(n, min_periods=n).mean()
    raw = pd.Series(np.where(close > ma * (1 + band), 1.0, np.where(close < ma * (1 - band), 0.0, np.nan)), close.index).where(ma.notna())
    return raw.ffill()


def curve(close: pd.Series, color: pd.Series, rate: pd.Series | None) -> tuple[pd.Series, pd.Series]:
    """(pusula, hep endekste) günlük değerleri. t günü oluşan renk t+1 kapanışından sonra uygulanır (iki gün kaydırma)."""
    ret = close.pct_change().fillna(0.0)
    pos = color.shift(2)
    gap = close.index.to_series().diff().dt.days.fillna(0)
    cash = (rate.reindex(rate.index.union(close.index)).ffill().reindex(close.index).shift().fillna(0) / 100 * gap / 365) if rate is not None else 0.0
    cost = pos.diff().abs().fillna(0) * SWITCH_COST
    follow = (1 + pos.fillna(0) * ret + (1 - pos.fillna(0)) * cash - cost).cumprod()
    return follow, (1 + ret).cumprod()


def stats(v: pd.Series) -> dict:
    v = v / v.iloc[0]
    years = (v.index[-1] - v.index[0]).days / 365.25
    return {"cagr": round((v.iloc[-1] ** (1 / years) - 1) * 100, 2), "max_dd": round((v / v.cummax() - 1).min() * 100, 1)}


def forward(close: pd.Series, color: pd.Series, horizon: int) -> dict:
    """Renge göre sonraki `horizon` günün getirisi (giriş ertesi günün kapanışı); t, örtüşmeyen örneklerin başlangıç kaymaları üzerinden ortancası."""
    f = close.shift(-horizon - 1) / close.shift(-1) - 1
    d = pd.DataFrame({"f": f, "c": color}).dropna()
    g, r = d.loc[d["c"] == 1, "f"], d.loc[d["c"] == 0, "f"]
    ts = []
    for k in range(0, horizon, max(horizon // 10, 1)):
        s = d.iloc[k::horizon]
        a, b = s.loc[s["c"] == 1, "f"], s.loc[s["c"] == 0, "f"]
        if len(a) > 5 and len(b) > 5:
            ts.append((a.mean() - b.mean()) / np.sqrt(a.var() / len(a) + b.var() / len(b)))
    pct = lambda x: round(float(x) * 100, 1)  # noqa: E731
    return {"green_mean": pct(g.mean()), "red_mean": pct(r.mean()), "green_up": pct((g > 0).mean()), "red_up": pct((r > 0).mean()),
            "green_p10": pct(g.quantile(0.1)), "red_p10": pct(r.quantile(0.1)), "green_share": pct(len(g) / len(d)), "t": round(float(np.median(ts)), 2) if ts else 0.0}


def measure(close: pd.Series, n: int, band: float, horizon: int, rate: pd.Series | None, start: str) -> dict:
    color = compass(close, n, band)
    out = {}
    for name, part in (("eski", close.index < SPLIT), ("yeni", close.index >= SPLIT)):
        keep = part & (close.index >= pd.Timestamp(start)) & color.notna().to_numpy()
        idx = close.index[keep]
        if len(idx) < MIN_YEARS * 240:
            continue
        follow, hold = curve(close, color, rate)
        fwd_keep = close.index[part & color.notna().to_numpy()]
        out[name] = {"pusula": stats(follow.loc[idx]), "endeks": stats(hold.loc[idx]), "from": idx[0].date().isoformat(), "to": idx[-1].date().isoformat(),
                     "switches": int(color.loc[idx].diff().abs().sum()), "forward": forward(close.loc[fwd_keep], color.loc[fwd_keep], horizon)}
    return out


def safer(m: dict, period: str) -> bool:
    p, h = m[period]["pusula"], m[period]["endeks"]
    return bool(p["max_dd"] >= 0.75 * h["max_dd"] and p["cagr"] >= h["cagr"] - 1.0)


def decide(main: dict, neighbors: dict[int, dict]) -> dict:
    risk = {"eski": safer(main, "eski"), "yeni": safer(main, "yeni"), "komsular": all(safer(m, "eski") for m in neighbors.values())}
    fw = {p: main[p]["forward"] for p in ("eski", "yeni")}
    yon = {"ortalama": all(f["green_mean"] > f["red_mean"] for f in fw.values()), "siklik>=5": all(f["green_up"] >= f["red_up"] + 5 for f in fw.values()),
           "t>=2": fw["eski"]["t"] >= 2}
    risk, yon = {k: bool(v) for k, v in risk.items()}, {k: bool(v) for k, v in yon.items()}
    return {"risk": {"checks": risk, "pass": all(risk.values())}, "yon": {"checks": yon, "pass": all(risk.values()) and all(yon.values())}}


def main() -> None:
    t0 = time.time()
    px = download_prices(list(paper.MAIN_INDEX.values()), "max")
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in ("BIST", "US"):
        close = px[px["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index().dropna()
        rate = rates.load() if market == "BIST" else None
        print(f"== {market}: {close.index[0].date()} – {close.index[-1].date()} ({len(close):,} gün)")
        for term, s in SPECS.items():
            m = measure(close, s["n"], s["band"], s["horizon"], rate, START[market])
            nb = {n: measure(close, n, s["band"], s["horizon"], rate, START[market]) for n in s["neighbors"]}
            j = decide(m, nb)
            for n, x in {s["n"]: m, **nb}.items():
                for period, v in x.items():
                    f = v["forward"]
                    print(f"{market} {term} n={n:3} {period} ({v['from'][:4]}-{v['to'][:4]}): pusula %{v['pusula']['cagr']:.1f}/%{v['pusula']['max_dd']:.0f}  hep endeks "
                          f"%{v['endeks']['cagr']:.1f}/%{v['endeks']['max_dd']:.0f}  geçiş {v['switches']} | {s['horizon']} gün sonra yeşil %{f['green_mean']} (yükselen %{f['green_up']}) "
                          f"kırmızı %{f['red_mean']} (%{f['red_up']})  kötü %10: {f['green_p10']} / {f['red_p10']}  t {f['t']}")
            print(f"{market} {term}: RİSK {'GEÇTİ' if j['risk']['pass'] else 'GEÇMEDİ'} {j['risk']['checks']}  YÖN {'GEÇTİ' if j['yon']['pass'] else 'GEÇMEDİ'} {j['yon']['checks']}", flush=True)
            out["markets"][f"{market} {term}"] = {"variants": {str(s["n"]): m, **{str(k): v for k, v in nb.items()}}, "decision": j}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

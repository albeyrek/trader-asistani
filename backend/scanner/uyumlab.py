"""Piyasa değişince uyarlanmak kazandırıyor mu? (A) yakın geçmişe ağırlık veren model, (B) son aylarda çalışan yaklaşıma geçmek.

python -m scanner.uyumlab [BIST] [US]        (bulutta: .github/workflows/analyst.yml, modül "uyumlab")

Kullanıcı isteği (24 Aralık 2026): "geçmişe takılı kaldığımız için canlıda kazanamıyoruz; canlı piyasada kazanmayı öğrenelim." Bütün karşılaştırmalar
verinin SON GÜNÜNE kadar sürer; Haziran 2026 sonrası (düşen piyasa) ayrıca yazılır.

A) UNUTAN MODEL. Aday: doğrusal model + sektör; örneklerin ağırlığı yarı ömürle azalır: h52 (asıl, 52 hafta), h26 ve h104 (komşular); taban h0 (ağırlıksız).
   Model 4 haftada bir yeniden eğitilir (yarıştaki 26 yerine: uyarlanma hızı da sınansın), embargo aynı. Kabul (h52, h0'a karşı): haftalık ilk-5 farkı
   ortalama >= +0,03R; t >= 2,0; yılların >= %60'ında pozitif; 2023 öncesi ve sonrası ayrı ayrı pozitif; iki komşunun da farkı pozitif. Geçerse model
   yarışına aday olarak eklenir (yarışın kendi şampiyon şartı ayrıca gerekir).

B) UYARLANAN STRATEJİ. Kollar (her biri tek başına, canlı portföy düzeniyle, BIST'te boştaki para fonda): asil (bugünkü liste, kural sıralaması), bant
   (bantlab d25), donus (CHoCH dipten, 3R), toparlanma (d30), ayrıca endeks ve bekle (BIST: para piyasası fonu; ABD: faizsiz nakit).
   Her ay başında, o güne kadarki son L iş gününün getirisine bakılır; değişiklik izleyen hafta uygulanır, her geçiş %1 masraf:
     en_iyi: getirisi en yüksek kol          form: asil, bekle'den kötüyse bekle; değilse asil
   L = 60 (asıl), komşular 40 ve 90. Karşılaştırma: hep asil. 20 tekrar (hisselerin rastgele %10'u çıkar).
   Kabul (en_iyi ve form ayrı; L=60; hepsi):
     1) KAZANÇ (ortanca yıllık >= +3 puan, ortanca düşüş en çok 2 puan kötü) YA DA TUTARLILIK (ortanca yıllık >= -1 puan, düşüş >= 5 puan daha sığ)
     2) getiri/düşüş oranı >= 14 tekrarda asil'den yüksek      3) aynı oran 2022 ve öncesinde de 2023 ve sonrasında da ortancada düşük değil
     4) Haziran 2026 sonrasında ortanca getiri asil'den düşük değil (uyarlanmanın asıl vaadi)
     5) iki komşu L de >= 14 tekrarda oranı yükseltiyor
   Geçerse uygulamada ayrı "uyarlanan" sanal portföy ve temkin önerisi olarak sunulur; canlı kurala dönüşmesi ayrı PR ve kullanıcı onayıyla.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import bantlab, chochlab, exits, featlab, learn, paper, rates, research, squeeze, toparlanmalab
from . import history as hist
from .abdlab import base as tiebreak
from .abdlab import make as make_squeeze
from .assistant import REGIME_LIMITS
from .bilancolab import versus
from .config import DATA_DIR
from .dengelab import stats, weekly
from .modelportfoylab import NEED, REPEATS, fast_paper

OUT_FILE = DATA_DIR / "model" / "uyumlab_test.json"
HALF_LIVES = {"h0": None, "h52": 52, "h26": 26, "h104": 104}
STEP_WEEKS = 4
LOOKBACKS = (60, 40, 90)
SWITCH_COST, DROP = 0.01, 0.10
RECENT = pd.Timestamp("2026-06-13")
SLEEVES = ("asil", "bant", "donus", "toparlanma", "endeks", "bekle")


# ------------------------------------------------------------------ A: unutan model

def forgetful(d: pd.DataFrame, embargo: int, half_life: int | None) -> pd.DataFrame:
    """STEP_WEEKS'te bir yeniden eğitilen doğrusal model; ağırlık 0,5^(yaş/yarı ömür). Yalnızca test gününden embargo kadar önce bilinen örnekler."""
    feats, parts = research.features_of("sector"), []
    start = d["date"].min() + pd.Timedelta(weeks=learn.MIN_TRAIN_WEEKS * 2)
    while start < d["date"].max():
        end = start + pd.Timedelta(weeks=STEP_WEEKS)
        train, test = d[d["date"] <= start - pd.Timedelta(days=embargo)], d[(d["date"] > start) & (d["date"] <= end) & d["live"]]
        if len(train) >= 1500 and len(test):
            f, model = research.usable(train, feats), research._ridge()
            w = None if half_life is None else 0.5 ** ((start - train["date"]).dt.days.to_numpy() / 7 / half_life)
            model.fit(train[f], train["y_dm"], ridge__sample_weight=w)
            parts.append(test.assign(pred=model.predict(test[f])))
        start = end
    return pd.concat(parts) if parts else pd.DataFrame()


def decide_model(cmp: dict[str, dict]) -> dict:
    c = {**cmp["h52"]["checks"], "komsular_pozitif": bool(cmp["h26"]["edge"] > 0 and cmp["h104"]["edge"] > 0)}
    return {"checks": c, "pass": all(c.values())}


# ------------------------------------------------------------------ B: uyarlanan strateji

def adapt(level: pd.DataFrame, lookback: int, rule: str) -> tuple[pd.Series, pd.Series]:
    """level: haftalık değerler (sütun = kol). (portföy değeri, seçilen kol). Ayın ilk haftasında, bir ÖNCEKİ haftanın sonuna kadarki getiriyle seçilir."""
    n = max(round(lookback / 5), 1)
    ret, trail = level.pct_change().fillna(0.0), level / level.shift(n) - 1
    pick, value, values, picks, prev = "asil", 1.0, [], [], None
    for i, day in enumerate(level.index):
        if prev is not None and day.month != prev.month and i >= 1 and trail.iloc[i - 1].notna().all():
            t = trail.iloc[i - 1]
            new = t.idxmax() if rule == "en_iyi" else ("asil" if t["asil"] >= t["bekle"] else "bekle")
            if new != pick:
                pick, value = new, value * (1 - SWITCH_COST)
        value *= 1 + ret[pick].iloc[i]
        values.append(value)
        picks.append(pick)
        prev = day
    return pd.Series(values, level.index), pd.Series(picks, level.index)


def ratio(s: dict) -> float:
    return s["cagr"] / -s["max_dd"] if s["max_dd"] < 0 else np.inf


def summarize(v: pd.Series) -> dict:
    cut = lambda part: stats(part / part.iloc[0]) if len(part) > 20 else None  # noqa: E731
    recent = v[v.index >= RECENT]
    return {**stats(v), "once": cut(v[v.index < "2023-01-01"]), "sonra": cut(v[v.index >= "2023-01-01"]),
            "son": round((recent.iloc[-1] / recent.iloc[0] - 1) * 100, 2) if len(recent) > 1 else 0.0}


def decide_adapt(reps: list[dict], rule: str) -> dict:
    med = lambda f: float(np.median([f(p) for p in reps]))  # noqa: E731
    k = f"{rule}_60"
    cagr, dd = med(lambda p: p[k]["cagr"] - p["asil"]["cagr"]), med(lambda p: p[k]["max_dd"] - p["asil"]["max_dd"])
    wins = {n: sum(ratio(p[f"{rule}_{n}"]) > ratio(p["asil"]) for p in reps) for n in LOOKBACKS}
    half = {h: med(lambda p, h=h: ratio(p[k][h]) - ratio(p["asil"][h])) for h in ("once", "sonra")}
    recent = med(lambda p: p[k]["son"] - p["asil"]["son"])
    checks = {"kazanc_ya_da_tutarlilik": (cagr >= 3 and dd >= -2) or (cagr >= -1 and dd >= 5), "oran>=14": wins[60] >= NEED,
              "iki_donem": min(half.values()) >= 0, "haziran_sonrasi": recent >= 0, "komsular>=14": wins[40] >= NEED and wins[90] >= NEED}
    checks = {a: bool(b) for a, b in checks.items()}
    return {"median_cagr_diff": round(cagr, 2), "median_dd_diff": round(dd, 2), "ratio_wins": wins, "half_ratio_diff": {a: round(b, 2) for a, b in half.items()},
            "recent_diff": round(recent, 2), "checks": checks, "pass": all(checks.values())}


def sleeve_signals(prices: pd.DataFrame, market: str, order) -> tuple[dict[str, pd.DataFrame], pd.Series]:
    """Kolların bütün sinyalleri (bir kez hesaplanır; tekrarlar hisse çıkararak süzer) ve rejimin pozisyon çarpanı."""
    keep = {}

    def adjust(g, m):
        if m != market:
            return g.iloc[:0]
        keep["scale"] = g.drop_duplicates("date").set_index("date")["regime"].sort_index().map(lambda r: REGIME_LIMITS[r][1])
        return order(g, m)

    raw = {"bant": bantlab.build(prices, market)["d25"], "donus": chochlab.build(prices, market), "toparlanma": toparlanmalab.build(prices, market)["d30"]}
    _, inputs = paper.backtest_signals(adjust=adjust)
    return {"asil": inputs[market][0], **raw}, keep["scale"]


def run_model(market: str, d: pd.DataFrame, embargo: int, t0: float) -> dict:
    wk = {k: research.weekly(forgetful(d, embargo, h), "pred") for k, h in HALF_LIVES.items()}
    cmp = {k: versus(wk[k], wk["h0"]) for k in ("h52", "h26", "h104")}
    for k, w in wk.items():
        last = w[w["date"] >= "2026-01-01"]
        print(f"{market} model {k:4} ilk5 {w['top_r'].mean():+.3f}R (kural {w['rule_r'].mean():+.3f})  2026: {last['top_r'].mean():+.3f}R (kural {last['rule_r'].mean():+.3f})"
              + (f"  h0'a karşı {cmp[k]['edge']:+.3f}R t {cmp[k]['t']}" if k in cmp else "") + f"  son hafta {w['date'].max().date()}  [{time.time() - t0:.0f} sn]", flush=True)
    j = decide_model(cmp)
    print(f"{market} A (unutan model): {'GEÇTİ' if j['pass'] else 'GEÇMEDİ'} {j['checks']}", flush=True)
    return {"versus": cmp, "decision": j}


def run_adapt(market: str, prices: pd.DataFrame, order, t0: float) -> dict:
    signals, scale = sleeve_signals(prices, market, order)
    kw = paper._sim_kwargs(market, paper._sector_map())
    fund = {"idle": "fund", "idle_rate": rates.load()} if market == "BIST" else {}
    index = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index()
    weeks = pd.date_range(paper.BACKTEST_START, index.index[-1], freq="W-FRI")
    rate = rates.load() if market == "BIST" else pd.Series({pd.Timestamp("2000-01-01"): 0.0})
    day_rate = rate.reindex(rate.index.union(weeks)).ffill().reindex(weeks).shift().bfill()
    wait = (1 + day_rate / 100 * 7 / 365).cumprod()
    every, reps = sorted(set().union(*[set(s["yf"]) for s in signals.values()])), []
    for seed in range(REPEATS + 1):
        gone = set(np.random.default_rng(seed).choice(every, int(round(len(every) * DROP)), replace=False)) if seed else set()
        level = {"endeks": weekly(index, weeks), "bekle": wait}
        for k, s in signals.items():
            s = s[~s["yf"].isin(gone) & (s["date"] >= paper.BACKTEST_START)]
            sig = s if k == "asil" else bantlab.to_signals(s, scale) if k == "bant" else chochlab.make_sig(s, 3.0, True)
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **kw, **fund)
            level[k] = weekly(pd.Series({pd.Timestamp(a): b for a, b, _ in res["curve"]}).sort_index(), weeks)
        level = pd.DataFrame(level)[list(SLEEVES)].bfill()
        level = level / level.iloc[0]
        row = {k: summarize(level[k]) for k in SLEEVES}
        for rule in ("en_iyi", "form"):
            for n in LOOKBACKS:
                v, picks = adapt(level, n, rule)
                row[f"{rule}_{n}"] = {**summarize(v), "gecis": int((picks != picks.shift()).sum() - 1), "pay": {a: round(float(b) * 100) for a, b in picks.value_counts(normalize=True).items()},
                                      "simdi": picks.iloc[-1]}
        reps.append(row)
        print(f"{market} {seed:2}: " + "  ".join(f"{k} %{row[k]['cagr']:.1f}/%{row[k]['max_dd']:.0f}/son%{row[k]['son']:.0f}" for k in (*SLEEVES, "en_iyi_60", "form_60")) + f"  [{time.time() - t0:.0f} sn]", flush=True)
    for k in reps[0]:
        g = lambda f, k=k: float(np.median([p[k][f] for p in reps[1:]]))  # noqa: E731
        print(f"{market} ortanca {k:11} yıllık %{g('cagr'):5.1f}  düşüş %{g('max_dd'):6.1f}  Haziran 2026 sonrası %{g('son'):6.1f}" + (f"  geçiş {g('gecis'):.0f}  pay {reps[0][k]['pay']}  şimdi {reps[0][k]['simdi']}" if "gecis" in reps[0][k] else ""))
    j = {r: decide_adapt(reps[1:], r) for r in ("en_iyi", "form")}
    for r, v in j.items():
        print(f"{market} B ({r}): {'GEÇTİ' if v['pass'] else 'GEÇMEDİ'} {v}", flush=True)
    return {"variants": reps[0], "repeats": reps[1:], "decision": j}


def main() -> None:
    t0 = time.time()
    markets = tuple(sys.argv[1:]) or ("BIST", "US")
    prices = hist.load_long()
    fast_paper(prices)
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else {}
    sec_map, sq = research.sector_map(), make_squeeze("e30")
    if "US" in markets:
        sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)
    order = lambda g, m: sq(tiebreak(g, m), prices) if m == "US" else tiebreak(g, m)  # noqa: E731
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for market in markets:
        syms = samples.loc[samples["market"] == market, "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: sec_map[s] for s in syms if s in sec_map})
        d, embargo = research.dataset(market, samples, trades, secs, research.selected_rule(market, rep))
        a = run_model(market, d, embargo, t0)
        b = run_adapt(market, prices, order, t0)
        out["markets"][market] = {"variants": b["variants"], "model": a, "adapt": b}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

"""Dengeli karışım: küçük bir BIST stratejisi payı, ABD endeksini daha tutarlı yapıyor mu? (dolar bazında, 20 tekrar)

python -m scanner.dengelab        (bulutta: .github/workflows/analyst.yml, modül "dengelab")

Neden? BIST stratejisi testte TL ile yılda ~%41, dolarla ~%5 kazandırıyor. İkisi az ilişkili olduğu için karışım kötü yılları azaltabilir.
DİKKAT: fikir, aynı dönemin tek çalıştırmalık ön bakışında (23 Aralık 2026) iyi göründükten SONRA yazıldı. Bu yüzden şart sıkı tutuldu ve geçse
bile kanıt sayılmaz: en çok, uygulamada deneysel kart + ileriye dönük izleme önerilir.

Karışım (hepsi dolar bazında, haftalık): w payı BIST stratejisi, 1-w payı ABD endeksi; üç ayda bir hedef paya dönülür, el değiştiren tutarın
%0,5'i masraf (kur farkı dahil). Asıl w = %25 (k25); komşular %15 (k15) ve %35 (k35). Karşılaştırma: yalnız ABD endeksi (endeks) ve aynı payı BIST
endeksine veren karışım (k25_endeks). Endeks fiyatları temettüsüzdür; ABD'de temettü (~%1,3) ile fon ücretinin birbirini yaklaşık götürdüğü
varsayılır. Vergi yok. BIST stratejisinde boştaki para faiz almaz (temkinli).
BIST stratejisi iki biçimde, her biri 20 tekrarla (hisselerin rastgele %10'u çıkar, başlangıç 0-25 hafta kayar; modelportfoylab.perturb):
  model: canlıdaki sıralama, geleceği görmeyen tahminlerle (Temmuz 2019'dan)     kural: eski kural sıralaması (2018'den; 2018 krizi dahil)
Kabul (HEM model HEM kural dizisinde, k25 için hepsi):
  1) yıllık getiri: ortanca fark (k25 - endeks) >= -1 puan      2) en büyük düşüş: ortancası endeksten kötü değil
  3) Sharpe >= 14 tekrarda endeksten yüksek                      4) en kötü takvim yılı >= 14 tekrarda endeksten iyi
  5) 2022 ve öncesi ile 2023 ve sonrasında ayrı ayrı: ortanca Sharpe farkı >= 0
  6) endekse karşı en iyi yılı çıkarılınca da ortanca Sharpe farkı >= 0 (tek yıla dayanmasın)
  7) strateji bir şey katıyor: Sharpe >= 14 tekrarda k25_endeks'ten yüksek
  8) komşular k15 ve k35 de >= 14 tekrarda endeksten yüksek Sharpe
Geçmezse uygulamaya eklenmez. Hiçbir sonuç öneri kurallarını değiştirmez.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import exits, learn, paper, research
from . import history as hist
from .abdlab import base as tiebreak
from .config import DATA_DIR
from .modelportfoylab import NEED, REPEATS, fast_paper, perturb, walk_forward_scores

OUT_FILE = DATA_DIR / "model" / "dengelab_test.json"
FX = "USDTRY=X"
WEIGHTS = {"k25": 0.25, "k15": 0.15, "k35": 0.35}
TRADE_COST = 0.005


def weekly(s: pd.Series, weeks: pd.DatetimeIndex) -> pd.Series:
    """Haftanın son bilinen değeri (gelecekten doldurma yok)."""
    return s.reindex(s.index.union(weeks)).ffill().reindex(weeks)


def blend(ret: pd.DataFrame, weights: dict[str, float], cost: float = TRADE_COST) -> pd.Series:
    """Haftalık getirilerden karışım değeri; üç ayda bir (Ocak, Nisan, Temmuz, Ekim ilk haftası) hedef paya dönülür."""
    target = np.array(list(weights.values()))
    hold, out, prev = target.copy(), [], None
    for d, r in zip(ret.index, ret[list(weights)].to_numpy()):
        hold = hold * (1 + r)
        if prev is not None and d.month != prev.month and d.month in (1, 4, 7, 10):
            total = hold.sum()
            total -= np.abs(target * total - hold).sum() * cost  # satılan + alınan tutar
            hold = target * total
        out.append(hold.sum())
        prev = d
    return pd.Series(out, ret.index)


def sharpe(r: pd.Series) -> float:
    return float(r.mean() / r.std() * np.sqrt(52)) if len(r) > 1 and r.std() > 0 else 0.0


def stats(v: pd.Series) -> dict:
    r = v.pct_change().dropna()
    years = (v.index[-1] - v.index[0]).days / 365.25
    last = v.groupby(v.index.year).last()
    by_year = last / last.shift().fillna(v.iloc[0]) - 1
    return {"cagr": round(((v.iloc[-1] / v.iloc[0]) ** (1 / years) - 1) * 100, 2), "max_dd": round((v / v.cummax() - 1).min() * 100, 2),
            "sharpe": round(sharpe(r), 3), "worst_year": round(by_year.min() * 100, 1), "neg_years": int((by_year < 0).sum()),
            "years": {str(y): round(x * 100, 1) for y, x in by_year.items()}}


def compare(values: pd.DataFrame) -> dict:
    """Bir tekrar: her düzenin özeti ve k25'in endekse karşı dönemsel Sharpe farkları."""
    out = {k: stats(values[k]) for k in values}
    r = values.pct_change().dropna()
    diff = lambda part: sharpe(part["k25"]) - sharpe(part["endeks"])  # noqa: E731
    year = r.index.year
    adv = {y: out["k25"]["years"][str(y)] - out["endeks"]["years"][str(y)] for y in sorted(set(year))}
    best = max(adv, key=adv.get)
    out["farklar"] = {"once": diff(r[year <= 2022]), "sonra": diff(r[year >= 2023]), "en_iyi_yil": best, "en_iyi_yilsiz": diff(r[year != best])}
    return out


def decide(rows: list[dict]) -> dict:
    m = lambda f: float(np.median([f(x) for x in rows]))  # noqa: E731
    wins = lambda a, b: sum(x[a]["sharpe"] > x[b]["sharpe"] for x in rows)  # noqa: E731
    cagr = m(lambda x: x["k25"]["cagr"] - x["endeks"]["cagr"])
    dd = m(lambda x: x["k25"]["max_dd"]) - m(lambda x: x["endeks"]["max_dd"])
    worst = sum(x["k25"]["worst_year"] > x["endeks"]["worst_year"] for x in rows)
    parts = {k: round(m(lambda x, k=k: x["farklar"][k]), 3) for k in ("once", "sonra", "en_iyi_yilsiz")}
    w = {"endeks": wins("k25", "endeks"), "k25_endeks": wins("k25", "k25_endeks"), "k15": wins("k15", "endeks"), "k35": wins("k35", "endeks")}
    checks = {"getiri>=-1": cagr >= -1.0, "dusus": dd >= 0, "sharpe>=14": w["endeks"] >= NEED, "kotu_yil>=14": worst >= NEED,
              "iki_donem": parts["once"] >= 0 and parts["sonra"] >= 0, "en_iyi_yilsiz": parts["en_iyi_yilsiz"] >= 0,
              "strateji_katkisi>=14": w["k25_endeks"] >= NEED, "komsular>=14": w["k15"] >= NEED and w["k35"] >= NEED}
    checks = {k: bool(v) for k, v in checks.items()}
    return {"cagr_diff": round(cagr, 2), "dd_diff": round(dd, 2), "sharpe_wins": w, "worst_year_wins": worst, "sharpe_diffs": parts,
            "checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    fast_paper(prices)
    close = lambda s: prices[prices["yf_symbol"] == s].set_index("date")["close"].sort_index()  # noqa: E731
    fx, us, bist = close(FX), close(paper.MAIN_INDEX["US"]), close(paper.MAIN_INDEX["BIST"])
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    smap = research.sector_map()
    syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
    secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: smap[s] for s in syms if s in smap})
    scores = walk_forward_scores(samples, trades, secs, research.selected_rule("BIST", rep))
    kw = paper._sim_kwargs("BIST", paper._sector_map())
    end = min(fx.index.max(), us.index.max(), bist.index.max())
    print(f"Kur {fx.index.min().date()} – {fx.index.max().date()}; test sonu {end.date()} [{time.time() - t0:.0f} sn]", flush=True)

    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "markets": {}}
    for arm in ("model", "kural"):
        first = scores["date"].min() if arm == "model" else pd.Timestamp(paper.BACKTEST_START)
        rows = []
        for seed in range(REPEATS + 1):
            info = {}

            def adjust(g, m, arm=arm, seed=seed, info=info):
                if m != "BIST":
                    return g.iloc[:0]
                if arm == "model":
                    g = g.merge(scores, on=["yf_symbol", "date"], how="inner")
                dropped, info["start"] = perturb(g["yf_symbol"].unique().tolist(), seed, first)
                g = tiebreak(g[~g["yf_symbol"].isin(dropped)], m)
                return g.assign(quality=g["pred"]) if arm == "model" else g

            _, inputs = paper.backtest_signals(adjust=adjust)
            res = paper.simulate(inputs["BIST"][0], prices, "BIST", start=info["start"].date().isoformat(), **kw)
            eq = pd.Series({pd.Timestamp(d): e for d, e, _ in res["curve"]}).sort_index()
            weeks = pd.date_range(max(eq.index[0], fx.index[0]), end, freq="W-FRI")
            usd = weekly(fx, weeks)
            level = pd.DataFrame({"strateji": weekly(eq, weeks) / usd, "bist": weekly(bist, weeks) / usd, "endeks": weekly(us, weeks)}).dropna()
            ret = level.pct_change().fillna(0.0)
            values = pd.DataFrame({"endeks": level["endeks"] / level["endeks"].iloc[0], "strateji": level["strateji"] / level["strateji"].iloc[0],
                                   **{k: blend(ret, {"strateji": w, "endeks": 1 - w}) for k, w in WEIGHTS.items()},
                                   "k25_endeks": blend(ret, {"bist": 0.25, "endeks": 0.75})})
            rows.append({**compare(values), "start": level.index[0].date().isoformat()})
            x = rows[-1]
            print(f"{arm} {seed:2} ({x['start']}): " + "  ".join(f"{k} %{x[k]['cagr']:.1f}/%{x[k]['max_dd']:.0f}/S{x[k]['sharpe']:.2f}"
                                                               for k in ("endeks", "k25", "k15", "k35", "k25_endeks", "strateji")) + f"  [{time.time() - t0:.0f} sn]", flush=True)
        j = decide(rows[1:])
        for k in ("endeks", "k25", "k15", "k35", "k25_endeks", "strateji"):
            g = lambda f, k=k: float(np.median([x[k][f] for x in rows[1:]]))  # noqa: E731
            print(f"{arm} ortanca {k:10} yıllık %{g('cagr'):5.1f}  düşüş %{g('max_dd'):6.1f}  Sharpe {g('sharpe'):.2f}  en kötü yıl %{g('worst_year'):6.1f}  eksi yıl {g('neg_years'):.0f}")
        print(f"{arm}: {'GEÇTİ' if j['pass'] else 'GEÇMEDİ'} {j}", flush=True)
        out["markets"][f"BIST+US ({arm})"] = {"variants": {k: rows[0][k] for k in ("k25", "k15", "k35", "k25_endeks")}, "repeats": rows[1:], "decision": j}
    verdict = all(m["decision"]["pass"] for m in out["markets"].values())
    out["pass"] = verdict
    print(f"KARAR: dengeli karışım {'GEÇTİ' if verdict else 'GEÇMEDİ'}", flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

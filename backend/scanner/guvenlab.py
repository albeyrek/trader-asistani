"""Güvene göre pozisyon (BIST): modelin güvendiği adayda pozisyon büyür, güvenmediğinde küçülür; portföyde işe yarar mı?

python -m scanner.guvenlab        (bulutta: .github/workflows/analyst.yml, modül "guvenlab")

Neden? BIST'te şampiyon model (doğrusal + sektör) sıralamayı devraldı. Yol haritasındaki "Güvene göre pozisyon" maddesi şampiyon
çıkınca denenecekti. Karşılaştırma tabanı "simdiki": aynı model sıralaması, pozisyon çarpanı değişmez.
Her liste gününde, listeye giren adaylar modelin puanına (pred) göre üçe bölünür (yalnızca o günün listesi; geleceği görmez):
  alt üçte bir / orta / üst üçte bir (yüzdelik sıra <= 1/3, > 2/3). Çarpan mevcut rejim çarpanının üstüne biner; pozisyon üst sınırı ve likidite sınırı aynen geçerli.
Seçenekler (sonuca bakmadan sabit):
  kademe25: üst x1,25 / orta x1 / alt x0,75      (komşu: kademe50)
  kademe50: üst x1,5  / orta x1 / alt x0,5       (komşu: kademe25)
  alt_yarim: yalnızca alt üçte bir x0,5          (komşu: kademe50)
Kabul (varsayılan, gevşetilmez): (getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı <= 2 puan) ya da (yıllık getiri en az
3 puan iyi ve oran kötüleşmiyor); yılların en az %60'ında simdiki'den iyi; komşu seçenek de simdiki'den iyi (yıllık getiri ya da oran).
Geçse bile canlıya yalnızca ayrı PR ve kullanıcı onayıyla alınır. Bu deney canlıda hiçbir şeyi değiştirmez.
"""
import json
import os
import time
from pathlib import Path

import pandas as pd

from . import exits, learn, paper, research
from . import history as hist
from .abdlab import base as tiebreak
from .config import DATA_DIR
from .drawdown import summary
from .entrylab import decide as _decide
from .liverank import walk_forward_scores
from .modelportfoylab import fast_paper

OUT_FILE = DATA_DIR / "model" / "guvenlab_test.json"
VARIANTS = {"kademe25": (1.25, 1.0, 0.75), "kademe50": (1.5, 1.0, 0.5), "alt_yarim": (1.0, 1.0, 0.5)}
NEIGHBORS = {"kademe25": ["kademe50"], "kademe50": ["kademe25"], "alt_yarim": ["kademe50"]}


def decide(rows: dict) -> dict:
    from . import entrylab
    old = entrylab.NEIGHBORS
    entrylab.NEIGHBORS = NEIGHBORS
    try:
        return _decide(rows)
    finally:
        entrylab.NEIGHBORS = old


def scale_by_confidence(sig: pd.DataFrame, scores: pd.DataFrame, mult: tuple[float, float, float]) -> pd.DataFrame:
    pred = sig.merge(scores.rename(columns={"yf_symbol": "yf"}), on=["yf", "date"], how="left")["pred"].to_numpy()
    sig = sig.assign(_pred=pred)
    pct = sig.groupby("date")["_pred"].rank(pct=True)
    mult_col = pd.Series(float(mult[1]), index=sig.index)
    mult_col[pct > 2 / 3] = mult[0]
    mult_col[pct <= 1 / 3] = mult[2]
    return sig.assign(risk_scale=sig["risk_scale"] * mult_col).drop(columns="_pred")


def main() -> None:
    t0 = time.time()
    prices = hist.load_long()
    fast_paper(prices)
    smap = paper._sector_map()
    samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    rs = research.sector_map()
    syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
    secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: rs[s] for s in syms if s in rs})
    scores = walk_forward_scores(samples, trades, secs, research.selected_rule("BIST", rep))
    first = scores["date"].min()
    print(f"BIST model puanları: {len(scores):,} aday, {first.date()} - {scores['date'].max().date()} [{time.time() - t0:.0f} sn]", flush=True)
    kw = paper._sim_kwargs("BIST", smap)
    def adjust(g, m):
        if m != "BIST":
            return g.iloc[:0]
        return tiebreak(g.merge(scores, on=["yf_symbol", "date"], how="inner"), m).assign(quality=lambda x: x["pred"])

    _, inputs = paper.backtest_signals(adjust=adjust)
    base_sig = inputs["BIST"][0].reset_index(drop=True)
    rows = {}
    for key, mult in {"simdiki": None, **VARIANTS}.items():
        sig = base_sig if mult is None else scale_by_confidence(base_sig, scores, mult)
        res = paper.simulate(sig, prices, "BIST", start=first.date().isoformat(), **kw)
        rows[key] = summary(res)
        r = rows[key]
        print(f"BIST {key:10} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:6.1f}  oran {r['ratio']}  işlem {r['trades']}  ort.R {r['avg_r']} "
              f"[{time.time() - t0:.0f} sn]", flush=True)
    verdict = decide(rows)
    for k, r in rows.items():
        if k != "simdiki":
            print(f"BIST {k}: iyileşti={r['improves']} yılların_iyisi={r['years_better']}")
    print(f"BIST KARAR: {verdict}", flush=True)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "variants": VARIANTS, "rows": rows, "decision": verdict}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

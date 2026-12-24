"""Test portföyü, canlıdaki sıralamayla: BIST'te model yarışının şampiyonu, ABD'de kural + sıkışma önceliği.

Yayınlanan test eskiden iki piyasada da çıplak kural puanını kullanıyordu; canlıda sıralamayı başka bir düzen yaptığı için "test beklentisi" canlıyla
aynı şeyi ölçmüyordu. Model puanları geleceği görmez: her dönem, o dönemden (embargo kadar) önce bitmiş işlemlerle eğitilen modelle puanlanır.
"""
import json

import numpy as np
import pandas as pd

from . import exits, learn, research
from . import history as hist

MISSING = 1e6  # modelin puanlayamadığı aday o gün sona kalır (canlıdaki gibi), kendi arasında kural puanıyla


def walk_forward_scores(samples: pd.DataFrame, trades: pd.DataFrame, secs: pd.DataFrame, rule: str, market: str = "BIST",
                        key: str = "sektor_dogrusal", to_now: bool = False) -> pd.DataFrame:
    """Canlı süzgeçten geçen her örnek için, o tarihten önce bitmiş işlemlerle eğitilmiş `key` türü modelin tahmini. Sonucu belli olmayan ya da
    dolmayan adaylar da puanlanır (canlıda da seçim anında bilinmez). to_now: son test diliminden sonraki (sonucu henüz belli olmayan) adaylar,
    sonucu belli bütün örneklerle eğitilen modelle puanlanır; onlar zaten embargo kadar öncesinde biter."""
    d, embargo = research.dataset(market, samples, trades, secs, rule)
    s = samples[(samples["market"] == market) & learn.live_like(samples)].copy()
    s[learn.FEATURES] = s[learn.FEATURES].replace([np.inf, -np.inf], np.nan)
    s = s.join(secs, on=["date", "yf_symbol"])
    _, make, kind, target = research.CANDIDATES[key]
    parts = []

    def score(train: pd.DataFrame, part: pd.DataFrame) -> None:
        f = research.usable(train, research.features_of(kind))
        parts.append(part[["yf_symbol", "date"]].assign(pred=research._predict(research.fit_model(make, train, f, target), part[f], target)))

    for train, test in research.folds(d, embargo):
        score(train, s[(s["date"] >= test["date"].min()) & (s["date"] <= test["date"].max())])
    late = s[s["date"] > d["date"].max()]
    if to_now and len(late):
        score(d, late)
    return pd.concat(parts, ignore_index=True).drop_duplicates(["yf_symbol", "date"])


def apply_scores(g: pd.DataFrame, scores: pd.DataFrame) -> pd.DataFrame:
    """Puanı olan tarihlerde sıralama modelin; hiç puan olmayan (modelin yeterli geçmişi yokken) tarihlerde kural puanı kalır."""
    g = g.merge(scores, on=["yf_symbol", "date"], how="left")
    scored_day = g.groupby("date")["pred"].transform(lambda p: p.notna().any())
    ranked = g["pred"].where(g["pred"].notna(), g["quality"] - MISSING)
    return g.assign(quality=g["quality"].where(~scored_day, ranked)).drop(columns="pred")


def live_order(prices: pd.DataFrame):
    """(adjust, bilgi): paper.backtest_signals için canlı sıralama ve piyasa başına hangi düzenin kullanıldığı."""
    from . import featlab, squeeze
    from .abdlab import base, make
    champ, scores = research.load_champion("BIST"), None
    info = {"BIST": {"kind": "rules"}, "US": {"kind": "rules+squeeze"}}
    if champ and champ.get("key") in research.CANDIDATES:
        samples, trades = pd.read_parquet(learn.SAMPLES_FILE), pd.read_parquet(exits.TRADES_FILE)
        rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
        smap = research.sector_map()
        syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: smap[s] for s in syms if s in smap})
        scores = walk_forward_scores(samples, trades, secs, research.selected_rule("BIST", rep), key=champ["key"], to_now=True)
        info["BIST"] = {"kind": "champion", "name": champ["name"], "from": scores["date"].min().date().isoformat()}
    sq = make("e30")
    sq.cache = featlab.per_symbol(prices[~prices["yf_symbol"].str.endswith(".IS")], squeeze.feats, squeeze.FEATS)

    def adjust(g: pd.DataFrame, market: str) -> pd.DataFrame:
        g = base(g, market)
        if market == "US":
            return sq(g, prices)
        return apply_scores(g, scores) if scores is not None else g

    return adjust, info


def load_prices() -> pd.DataFrame:
    return hist.load_long()

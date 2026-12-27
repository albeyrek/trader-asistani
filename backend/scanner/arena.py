"""Canlı arena: denenen yaklaşımlar gerçek piyasada yan yana, sanal parayla.

python -m scanner.arena        (her günlük dışa aktarımda: arena.json)

Geçmiş test yanıltabilir; tek canlı liste de ayda yalnızca birkaç işlem verir. Burada her yaklaşımın kuralı ARENA_START'ta donduruldu ve her gün o güne
kadarki fiyatlarla aynı sermaye, masraf ve pozisyon düzeniyle (paper.simulate) baştan oynatılır: sonuç, o günden sonraki GERÇEK piyasadır.
  resmi: ARENA_START sonrası (karar buna göre)      bilgi: INFO_START sonrası (yaklaşımlar bu dönem yaşandıktan sonra seçildiği için kanıt değildir)
"asil", asistanın gerçekten yayınlanmış listeleridir. BIST'te bütün yaklaşımların boştaki parası para piyasası fonunda sayılır (rates.py).
Kuralı değişen bir yaklaşım yeni adla ve yeni başlangıçla eklenir; sonuçlar geriye dönük düzeltilmez.
"""
import json

import numpy as np
import pandas as pd

from . import bantlab, chochlab, paper, rates, skips, toparlanmalab
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "arena.json"
ARENA_START, INFO_START = "2026-12-24", "2026-11-02"
HISTORY_DAYS = 420     # sinyaller en çok 250 günlük pencere kullanır
PROMOTE = {"closed": 40, "avg_r": 0.25}   # öne çıkma şartı: ayrıca asıl listeyi ve endeksi geçmeli (research/forward.json)
NAMES = {"asil": "Asistanın önerileri", "bant": "Bandın dibinden alma", "donus": "Dipten dönüş (CHoCH)", "toparlanma": "Onaylı toparlanma",
         "bekle": "Para piyasası fonunda bekleme", "endeks": "Endeks fonu"}


def signals(prices: pd.DataFrame, market: str, choch: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """Yaklaşım -> INFO_START'tan 5 gün öncesinden bugüne simulate girdisi."""
    is_bist = prices["yf_symbol"].str.endswith(".IS")
    px = prices[(is_bist if market == "BIST" else ~is_bist) & ~prices["yf_symbol"].str.startswith("^") & ~prices["yf_symbol"].str.contains("=X", regex=False)]
    index = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index()
    since = pd.Timestamp(INFO_START) - pd.Timedelta(days=5)
    bad, (min_px, min_dv) = paper.anomalies(prices, market), chochlab.LIQ[market]
    parts: dict[str, list] = {"bant": [], "toparlanma": []}
    for yf, g in px.groupby("yf_symbol"):
        if yf in bad or yf == paper.MAIN_INDEX[market] or len(g) < 260:
            continue
        g = g.sort_values("date").tail(HISTORY_DAYS)
        if not g["close"].iloc[-1] * g["volume"].tail(20).mean() >= min_dv / 5:  # açıkça likit olmayanı baştan geç (hız)
            continue
        for key, s in (("bant", bantlab.bottom_signals(g, bantlab.BUY_AT["d25"])), ("toparlanma", toparlanmalab.signals(g, index, toparlanmalab.DEPTHS["d30"]))):
            s = s[(s["date"] >= since) & (s["close"] >= min_px) & (s["dv"] >= min_dv)]
            if len(s):
                parts[key].append(s.assign(yf=yf, symbol=yf.removesuffix(".IS")))
    raw = {k: pd.concat(v, ignore_index=True) if v else pd.DataFrame() for k, v in parts.items()}
    if choch is None:
        choch = chochlab.build(px, market)
    raw["donus"] = choch[(choch["yf"].str.endswith(".IS") == (market == "BIST")) & (choch["date"] >= since)] if len(choch) else pd.DataFrame()
    flat = pd.Series(1.0, index=[since])
    return {k: (bantlab.to_signals(v, flat) if k == "bant" else chochlab.make_sig(v, 3.0, True)) if len(v) else pd.DataFrame() for k, v in raw.items()}


def play(sig: pd.DataFrame, prices: pd.DataFrame, market: str, start: str, kw: dict) -> dict | None:
    """Sinyali olmayan yaklaşım da yarışır: para (BIST'te) fonda bekler."""
    if len(sig):
        # başlangıçtan önceki sinyaller alınmaz: her yaklaşım aynı gün sıfırdan başlar
        sig = sig[sig["date"] >= pd.Timestamp(start)]
    if not len(sig):
        return None
    r = paper.simulate(sig, prices, market, start=start, **kw)
    if not r:
        return None
    rs = [x["r"] for x in r["closed"]]
    return {"return_pct": r["return_pct"], "max_dd_pct": r["max_dd_pct"], "closed": r["trades"], "open": r["open_count"], "win_rate": r["win_rate"],
            "avg_r": round(float(np.mean(rs)), 2) if rs else None}


def passive(prices: pd.DataFrame, market: str, start: str) -> dict[str, dict]:
    """Endeks fonu ve (BIST) para piyasası fonu, aynı gün başlayarak."""
    ix = prices[prices["yf_symbol"] == paper.MAIN_INDEX[market]].set_index("date")["close"].sort_index()
    v = ix[ix.index >= pd.Timestamp(start)]
    out = {}
    if len(v):
        out["endeks"] = {"return_pct": round((v.iloc[-1] / v.iloc[0] - 1) * 100, 2), "max_dd_pct": round((v / v.cummax() - 1).min() * 100, 2)}
        if market == "BIST":
            rate, gap = rates.load(), v.index.to_series().diff().dt.days.fillna(0)
            daily = 1 + rate.reindex(rate.index.union(v.index)).ffill().reindex(v.index).shift().fillna(0) / 100 * gap / 365
            out["bekle"] = {"return_pct": round((daily.prod() - 1) * 100, 2), "max_dd_pct": 0.0}
    return out


def rank(rows: list[dict]) -> list[dict]:
    """Resmi dönemin getirisine göre; hepsi eşitse (ilk günler) bilgi döneminin getirisine göre."""
    val = lambda r, k: (r.get(k) or {}).get("return_pct", 0.0)  # noqa: E731
    return sorted(rows, key=lambda r: (-val(r, "official"), -val(r, "info"), r["key"]))


def leader(rows: list[dict]) -> str | None:
    """Öne çıkma şartını sağlayan yaklaşım: yeterli işlem, ort. R ve hem asıl listeyi hem endeksi geçen getiri."""
    by = {r["key"]: r.get("official") or {} for r in rows}
    bar = max(by.get("asil", {}).get("return_pct", 0.0), by.get("endeks", {}).get("return_pct", 0.0), by.get("bekle", {}).get("return_pct", 0.0))
    ok = [r for r in rows if r["key"] in ("bant", "donus", "toparlanma") and (r.get("official") or {}).get("closed", 0) >= PROMOTE["closed"]
          and (r["official"].get("avg_r") or 0) >= PROMOTE["avg_r"] and r["official"]["return_pct"] > bar]
    return max(ok, key=lambda r: r["official"]["return_pct"])["key"] if ok else None


def build(prices: pd.DataFrame, history: list[dict], yf_of: dict[str, str], choch: pd.DataFrame | None = None) -> dict:
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "start": ARENA_START, "info_start": INFO_START, "promote": PROMOTE, "markets": {}}
    for market in ("BIST", "US"):
        try:
            sigs = {"asil": paper.history_signals(history, market, yf_of), **signals(prices, market, choch)}
            kw = {**paper._sim_kwargs(market, paper._sector_map()), "bars_cache": {}, "max_closed": 10**6,
                  **({"idle": "fund", "idle_rate": rates.load()} if market == "BIST" else {})}
            rows = {k: {"key": k, "name": NAMES[k]} for k in [*sigs, "endeks", *(["bekle"] if market == "BIST" else [])]}
            for field, start in (("official", ARENA_START), ("info", INFO_START)):
                base = passive(prices, market, start)
                idle = base.get("bekle", {"return_pct": 0.0, "max_dd_pct": 0.0})
                for k in rows:
                    rows[k][field] = base.get(k) if k in ("endeks", "bekle") else play(sigs[k], prices, market, start, kw) or {**idle, "closed": 0, "open": 0, "win_rate": None, "avg_r": None}
            table = rank(list(rows.values()))
            out["markets"][market] = {"rows": table, "leader": leader(table)}
        except Exception as exc:  # bir piyasanın hatası diğerini ve ana dışa aktarmayı durdurmasın
            skips.note(f"arena {market}", exc)
    return out


def main() -> None:
    from . import assistant_track
    from . import prices as px
    out = build(px.load_prices(), assistant_track.load_history(), {})
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    for m, v in out["markets"].items():
        for r in v["rows"]:
            print(m, r["name"], r["official"], r["info"])


if __name__ == "__main__":
    main()

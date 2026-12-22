"""Bilanço özellikleri BIST model sıralamasını iyileştiriyor mu?

python -m scanner.bilancolab        (bulutta: .github/workflows/analyst.yml, modül "bilancolab")

Veri: İş Yatırım mali tabloları (ücretsiz) + KAP yayın tarihleri; bir rakam yalnızca yayınlandığı günden SONRA kullanılır
(bkz. financials.py). Adaylar model yarışıyla aynı örnekler, kayan pencere, embargo ve ilk-5 ölçüsüyle sınanır:
  bilanco (asıl)        bugünkü şampiyon sektor_dogrusal özellikleri + özsermaye kârlılığı, faaliyet marjı, satış büyümesi,
                        kâr değişimi / özsermaye, borçluluk, raporun yaşı (doğrusal model)
  bilanco_deger (bilgi) + kâr / piyasa değeri ve özsermaye / piyasa değeri (pay sayısı bugünkü; bedelli artırımı olan
                        şirketlerde geçmiş piyasa değeri yaklaşıktır, bu yüzden karar dayanağı değil)
  bilanco_agac (bilgi)  bilanco özellikleriyle ağaç modeli (GBM)
Kabul (yalnızca "bilanco"; üçü birden):
  a) yarışın şampiyon şartı (research.judge: kurallara karşı t >= 2,5; en az +0,05R; yılların >= %60'ı; en iyi yıl çıkınca da),
  b) bugünkü şampiyon sektor_dogrusal'a karşı haftalık ilk-5 farkı: ortalama >= +0,03R, t >= 2,0, yılların >= %60'ında
     pozitif, 2023 öncesinde ve 2023'ten sonra ayrı ayrı pozitif,
  c) BIST örneklerinin >= %70'inde bilanço verisi var.
Geçerse aday haftalık yarışa eklenir ve veri günlük işe bağlanır; geçmezse canlıda hiçbir şey değişmez.
Yalnızca BIST: ABD için ücretsiz ve geçmişi uzun resmi kaynak (SEC) iletişim bilgisi istediği için ayrıca onay gerekir.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import exits, financials, kap_history, learn, research
from . import history as hist
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "bilancolab_test.json"
CHAMPION = "sektor_dogrusal"
MIN_EDGE, MIN_T, MIN_YEARS, MIN_COVERAGE = 0.03, 2.0, 0.60, 0.70


def evaluate(d: pd.DataFrame, embargo: int, make, feats: list[str], target: str = "y_dm") -> pd.DataFrame:
    """research.evaluate ile aynı kayan test; özellik listesi dışarıdan verilir."""
    parts = []
    for train, test in research.folds(d, embargo):
        f = research.usable(train, feats)
        m = research.fit_model(make, train, f, target)
        t = test[test["live"]].copy()
        t["pred"] = research._predict(m, t[f], target)
        parts.append(t)
    return pd.concat(parts) if parts else pd.DataFrame()


def versus(new: pd.DataFrame, champ: pd.DataFrame) -> dict:
    """İki modelin haftalık ilk-5 sonucu: yeni − şampiyon."""
    m = new[["date", "top_r"]].merge(champ[["date", "top_r"]], on="date", suffixes=("_new", "_champ"))
    diff = m["top_r_new"] - m["top_r_champ"]
    t = float(diff.mean() / diff.std() * np.sqrt(len(diff))) if len(diff) > 1 and diff.std() > 0 else 0.0
    by_year = diff.groupby(m["date"].dt.year).mean()
    before, after = diff[m["date"].dt.year < 2023], diff[m["date"].dt.year >= 2023]
    checks = {
        f"fark>={MIN_EDGE}": bool(diff.mean() >= MIN_EDGE),
        f"t>={MIN_T}": bool(t >= MIN_T),
        "yillarin_%60_pozitif": bool((by_year > 0).mean() >= MIN_YEARS),
        "iki_donemde_pozitif": bool(len(before) and len(after) and before.mean() > 0 and after.mean() > 0),
    }
    return {"edge": round(float(diff.mean()), 4), "t": round(t, 2), "weeks": int(len(diff)),
            "years": {str(y): round(float(v), 4) for y, v in by_year.items()}, "checks": checks, "pass": all(checks.values())}


def main() -> None:
    t0 = time.time()
    samples = pd.read_parquet(learn.SAMPLES_FILE)
    trades = pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    prices = hist.load_long()
    smap = research.sector_map()
    rule = research.selected_rule("BIST", rep)
    syms = samples.loc[samples["market"] == "BIST", "yf_symbol"].unique()
    secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: smap[s] for s in syms if s in smap})
    d, embargo = research.dataset("BIST", samples, trades, secs, rule)
    print(f"BIST: {len(d):,} örnek, {d['yf_symbol'].nunique()} hisse, hedef r_{rule}", flush=True)

    raw = financials.fetch([s.removesuffix(".IS") for s in sorted(d["yf_symbol"].unique())])
    kap = pd.read_parquet(kap_history.HISTORY_FILE, columns=["published", "symbol", "subject"]) \
        if kap_history.HISTORY_FILE.exists() else None
    table = financials.feature_table(raw, kap)
    d = financials.attach(d, table)
    coverage = float(d["fin_roe"].notna().mean())
    from_kap = float((table["pub_source"] == "kap").mean()) if len(table) else 0.0
    print(f"Bilanço: {raw['symbol'].nunique()} şirket, {len(table):,} dönem (yayın tarihi KAP'tan %{from_kap * 100:.0f}); "
          f"örneklerin %{coverage * 100:.0f}'inde veri  [{time.time() - t0:.0f} sn]", flush=True)

    _, ridge, kind, _ = research.CANDIDATES[CHAMPION]
    base = research.features_of(kind)
    gbm = research.CANDIDATES["sektor"][1]
    variants = {
        CHAMPION: (ridge, base),
        "bilanco": (ridge, base + financials.QUALITY),
        "bilanco_deger": (ridge, base + financials.QUALITY + financials.VALUE),
        "bilanco_agac": (gbm, base + financials.QUALITY),
    }
    weekly, res = {}, {}
    for key, (make, feats) in variants.items():
        oos = evaluate(d, embargo, make, feats)
        weekly[key] = research.weekly(oos, "pred")
        res[key] = research.judge(weekly[key], research._ic(oos))
        r = res[key]
        line = (f"{key:16} ilk{learn.TOP_K} {r['top_r']:+.3f}R (kural {r['rule_r']:+.3f}) fark {r['edge']:+.3f} "
                f"t {r['edge_t']:.2f} yıl pozitif %{r['years_positive'] * 100:.0f} {'şampiyon şartı ✓' if r['passed'] else '✗'}")
        if key != CHAMPION:
            r["vs_champion"] = v = versus(weekly[key], weekly[CHAMPION])
            line += f" | şampiyona karşı {v['edge']:+.3f}R t {v['t']:.2f}"
        print(line, flush=True)

    checks = {"sampiyon_sarti": bool(res["bilanco"]["passed"]), "sampiyona_karsi": bool(res["bilanco"]["vs_champion"]["pass"]),
              "veri_kapsami": bool(coverage >= MIN_COVERAGE)}
    verdict = all(checks.values())
    print(f"KARAR: bilanco {'GEÇTİ' if verdict else 'GEÇMEDİ'} {checks} {res['bilanco']['vs_champion']['checks']}", flush=True)
    out = {"rows": res, "coverage": coverage, "pub_from_kap": from_kap, "checks": checks, "pass": verdict}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

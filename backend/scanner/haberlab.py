"""Bütün KAP haberleri analizle birlikte sıralamaya girerse BIST'te seçim iyileşir mi?

python -m scanner.haberlab        (bulutta: .github/workflows/analyst.yml, modül "haberlab")

Bugün haber yalnızca kötü haberli adayı eler. Burada son 10 yılın bütün KAP bildirimleri (olumlu, olumsuz, sıradan) hisse ve gün
bazında sayıya çevrilir ve teknik + sektör özellikleriyle aynı modele verilir; ağırlıkları model geçmişten öğrenir. Bir bildirim
yalnızca yayınlandığı günden SONRAKİ günün sinyalinde kullanılır.
Özellikler: son 7 günün bildirim sayısı; son 28 gündeki yoğunluğun şirketin kendi yıllık ortalamasına oranı; son 7 ve 28 günün duygu
toplamı (uygulamadaki sentiment.classify kuralları); son 28 günde geri alım, temettü, ortak/yönetici pay işlemi, yeni iş, bedelli,
bedelsiz ve SPK tedbiri var mı (kap_events türleri).
Adaylar (model yarışıyla aynı örnekler, kayan pencere, embargo, ilk-5 ölçüsü):
  haber (asıl)        bugünkü şampiyon sektor_dogrusal özellikleri + KAP özellikleri (doğrusal model)
  haber_agac (bilgi)  aynı özelliklerle ağaç modeli (GBM)
Kabul (yalnızca "haber"; üçü birden, bilancolab ile aynı ölçü):
  a) yarışın şampiyon şartı (research.judge),
  b) şampiyon sektor_dogrusal'a karşı haftalık ilk-5 farkı: ortalama >= +0,03R, t >= 2,0, yılların >= %60'ında pozitif, 2023
     öncesinde ve sonrasında ayrı ayrı pozitif,
  c) BIST örneklerinin >= %70'inde KAP geçmişi var.
Geçerse aday haftalık yarışa eklenir (ayrı PR); geçmezse canlı sıralama değişmez, kötü haber elemesi olduğu gibi kalır.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import exits, kap_events, kap_history, learn, research, sentiment
from . import history as hist
from .bilancolab import CHAMPION, MIN_COVERAGE, evaluate, versus
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "haberlab_test.json"
FLAGS = {"geri_alim": ("geri_alim_program", "geri_alim_islem"), "temettu": ("temettu",), "pay_islemi": ("pay_satis",),
         "yeni_is": ("yeni_is",), "bedelli": ("bedelli",), "bedelsiz": ("bedelsiz_karar", "bedelsiz_onay"), "tedbir": ("spk_tedbir",)}
FEATURES = ["kap_n7", "kap_yogunluk", "kap_duygu7", "kap_duygu28"] + [f"kap_{k}" for k in FLAGS]


def label(kap: pd.DataFrame) -> pd.DataFrame:
    """Bildirim -> duygu ve olay türü. Aynı konu/özet çiftleri tek kez sınıflandırılır."""
    k = kap[["symbol", "published", "subject", "summary"]].copy()
    k["subject"], k["summary"] = k["subject"].fillna("").astype(str), k["summary"].fillna("").astype(str)
    uniq = k[["subject", "summary"]].drop_duplicates()
    uniq["duygu"] = [sentiment.classify(b, "", "tr", a).sentiment for a, b in zip(uniq["subject"], uniq["summary"])]
    uniq["olay"] = [kap_events.classify(a, b) for a, b in zip(uniq["subject"], uniq["summary"])]
    k = k.merge(uniq, on=["subject", "summary"], how="left")
    k["gun"] = pd.to_datetime(k["published"]).dt.normalize()
    return k


def attach(d: pd.DataFrame, k: pd.DataFrame) -> pd.DataFrame:
    """Örneklere (yf_symbol, date) o günden ÖNCE yayınlanmış bildirimlerin pencere toplamlarını ekler."""
    out = d.copy()
    out[FEATURES] = np.nan
    start = k["gun"].min()
    by_sym = dict(tuple(k.sort_values("gun").groupby("symbol")))
    dates = pd.to_datetime(out["date"]).dt.normalize()
    for yf, idx in out.groupby("yf_symbol").groups.items():
        g = by_sym.get(yf.removesuffix(".IS"))
        if g is None:
            continue
        days = g["gun"].to_numpy(dtype="datetime64[D]")
        at = dates.loc[idx].to_numpy(dtype="datetime64[D]")
        end = np.searchsorted(days, at, side="left")  # aynı günün haberi dahil değil

        def window(values: np.ndarray, back: int) -> np.ndarray:
            total = np.concatenate([[0.0], np.cumsum(values, dtype=float)])
            return total[end] - total[np.searchsorted(days, at - np.timedelta64(back, "D"), side="left")]

        ones = np.ones(len(g))
        year = window(ones, 365)
        known = (year > 0) & (at >= np.datetime64((start + pd.Timedelta(days=365)).date()))
        cols = {"kap_n7": np.minimum(window(ones, 7), 15), "kap_yogunluk": np.log((window(ones, 28) + 1) / (year * 28 / 365 + 1)),
                "kap_duygu7": np.clip(window(g["duygu"].to_numpy(), 7), -2, 2),
                "kap_duygu28": np.clip(window(g["duygu"].to_numpy(), 28), -4, 4)}
        for name, kinds in FLAGS.items():
            cols[f"kap_{name}"] = (window(g["olay"].isin(kinds).to_numpy(), 28) > 0).astype(float)
        for c, v in cols.items():
            out.loc[idx, c] = np.where(known, v, np.nan)
    return out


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

    kap = pd.read_parquet(kap_history.HISTORY_FILE)
    kap = label(kap[kap["symbol"].isin({s.removesuffix(".IS") for s in syms})])
    d = attach(d, kap)
    coverage = float(d["kap_n7"].notna().mean())
    print(f"BIST: {len(d):,} örnek; {len(kap):,} KAP bildirimi ({kap['gun'].min().date()} – {kap['gun'].max().date()}); "
          f"örneklerin %{coverage * 100:.0f}'inde haber geçmişi  [{time.time() - t0:.0f} sn]", flush=True)

    _, ridge, kind, _ = research.CANDIDATES[CHAMPION]
    base = research.features_of(kind)
    variants = {CHAMPION: (ridge, base), "haber": (ridge, base + FEATURES),
                "haber_agac": (research.CANDIDATES["sektor"][1], base + FEATURES)}
    weekly, res = {}, {}
    for key, (make, feats) in variants.items():
        oos = evaluate(d, embargo, make, feats)
        weekly[key] = research.weekly(oos, "pred")
        res[key] = r = research.judge(weekly[key], research._ic(oos))
        line = (f"{key:16} ilk{learn.TOP_K} {r['top_r']:+.3f}R (kural {r['rule_r']:+.3f}) fark {r['edge']:+.3f} t {r['edge_t']:.2f} "
                f"yıl pozitif %{r['years_positive'] * 100:.0f} {'şampiyon şartı ✓' if r['passed'] else '✗'}")
        if key != CHAMPION:
            r["vs_champion"] = v = versus(weekly[key], weekly[CHAMPION])
            line += f" | şampiyona karşı {v['edge']:+.3f}R t {v['t']:.2f}"
        print(line, flush=True)

    # Bilgi: doğrusal modelin öğrendiği yön (bütün veri, ölçeklenmiş katsayı)
    f = research.usable(d, base + FEATURES)
    model = research.fit_model(ridge, d, f, "y_dm")
    names = [c for c in f if c in FEATURES]
    coef = dict(zip(f, model[-1].coef_))
    weights = {c: round(float(coef[c]), 4) for c in sorted(names, key=lambda c: -abs(coef[c]))}
    print("Öğrenilen ağırlıklar:", weights, flush=True)

    checks = {"sampiyon_sarti": bool(res["haber"]["passed"]), "sampiyona_karsi": bool(res["haber"]["vs_champion"]["pass"]),
              "veri_kapsami": bool(coverage >= MIN_COVERAGE)}
    verdict = all(checks.values())
    print(f"KARAR: haber {'GEÇTİ' if verdict else 'GEÇMEDİ'} {checks} {res['haber']['vs_champion']['checks']}", flush=True)
    out = {"rows": res, "coverage": coverage, "weights": weights, "checks": checks, "pass": verdict}
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

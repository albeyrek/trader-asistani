"""Bayat model testi: 7 hafta eski bir olasılık modeli, güncel eğitilmiş modelden daha mı kötü tahmin eder?

python -m scanner.modelbayatlab        (bulutta: .github/workflows/analyst.yml, modül "modelbayatlab")

Neden? Haftalık öğrenmede yeni model "güvenilirlik" testini (haftalık fark t >= 2) geçemeyince önceki güvenilir model korunuyor;
sonuç: karttaki kazanma olasılığı 5 Aralık'ta eğitilmiş (verisi 30 Ekim'e kadar) modelden geliyor. Sıralama yetkisi bu modelde değil
(model yarışı şampiyonunda), model yalnızca olasılık gösteriyor. Soru: bu olasılık için güncel model daha mı iyi?
Yöntem (geleceği görmeden): 2021-01-01'den başlayarak 8 haftalık test blokları. Her blok için
  taze model: veri kesimi = blok başı (öncesinde EMBARGO_DAYS atılır),
  bayat model: veri kesimi = blok başından 49 gün (7 hafta) önce.
İkisi de canlıdaki olasılık modeliyle aynı tür (model.json clf_spec) ve aynı özelliklerle eğitilir; blokta canlıya benzer (live_like)
sonucu belli örneklerde Brier skoru karşılaştırılır. Ek olarak her ikisi de "hep taban oranı" tahminiyle kıyaslanır.
Karar (sonuçtan önce): "BAYAT PAHALI" = hepsi: (a) taze model Brier'i, blokların >= %60'ında bayattan düşük; (b) ortalama göreli
Brier iyileşmesi >= %0,5; (c) son 12 aydaki bloklarda da (a) geçerli. Geçerse öneri: kartta her zaman en yeni modelin olasılığı
gösterilsin (sıralama yetkisinden bağımsız, "güvenilir" bayrağına bakmadan; taze model taban oranını geçtiği sürece). Geçmezse
bayat model korunur (değişiklik yok). Ek şart (taze modelin gösterilebilmesi): taze Brier'i blokların >= %90'ında taban oranından düşük.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import learn
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "modelbayatlab_test.json"
START = pd.Timestamp("2021-01-01")
BLOCK_WEEKS = 8
STALE_DAYS = 49


def brier(p, y) -> float:
    return float(np.mean((np.asarray(p) - np.asarray(y)) ** 2))


def fit(make, data: pd.DataFrame, cutoff: pd.Timestamp):
    train = data[data["date"] <= cutoff - pd.Timedelta(days=learn.EMBARGO_DAYS)]
    if len(train) < learn.MIN_TRAIN or train["y"].nunique() < 2:
        return None, train
    return make().fit(train[learn.FEATURES], train["y"]), train


def main() -> None:
    t0 = time.time()
    meta = json.loads(learn.META_FILE.read_text(encoding="utf-8")) if learn.META_FILE.exists() else {}
    spec = meta.get("clf_spec", "gbm")
    make = learn._clf_specs()[spec]
    data = learn.resolved(pd.read_parquet(learn.SAMPLES_FILE))
    live = learn.live_like(data)
    end = data["date"].max()
    rows = []
    t = START
    while t + pd.Timedelta(weeks=BLOCK_WEEKS) <= end:
        t2 = t + pd.Timedelta(weeks=BLOCK_WEEKS)
        test = data[live & (data["date"] > t) & (data["date"] <= t2)]
        fresh, train_f = fit(make, data, t)
        stale, train_s = fit(make, data, t - pd.Timedelta(days=STALE_DAYS))
        if fresh is not None and stale is not None and len(test) >= 200:
            y = test["y"].to_numpy()
            pf = fresh.predict_proba(test[learn.FEATURES])[:, 1]
            ps = stale.predict_proba(test[learn.FEATURES])[:, 1]
            base = brier(np.full(len(y), train_f["y"].mean()), y)
            rows.append({"from": t.date().isoformat(), "to": t2.date().isoformat(), "n": int(len(test)),
                         "fresh": brier(pf, y), "stale": brier(ps, y), "base": base})
            r = rows[-1]
            print(f"{r['from']}  n={r['n']:6}  taze {r['fresh']:.4f}  bayat {r['stale']:.4f}  taban {r['base']:.4f}  "
                  f"[{time.time() - t0:.0f} sn]", flush=True)
        t = t2
    df = pd.DataFrame(rows)
    out = {"clf_spec": spec, "blocks": rows}
    if len(df):
        better = df["fresh"] < df["stale"]
        rel = float(((df["stale"] - df["fresh"]) / df["stale"]).mean())
        last = df[df["from"] >= (end - pd.Timedelta(days=365)).date().isoformat()]
        last_share = float((last["fresh"] < last["stale"]).mean()) if len(last) else float("nan")
        skill = float((df["fresh"] < df["base"]).mean())
        checks = {
            "a_taze_bloklarin_%60_iyi": bool(better.mean() >= 0.6),
            "b_ortalama_goreli_iyilesme>=0.5%": bool(rel >= 0.005),
            "c_son_12_ay_%60_iyi": bool(len(last) and last_share >= 0.6),
            "taze_bloklarin_%90_tabandan_iyi": bool(skill >= 0.9),
        }
        verdict = "BAYAT PAHALI" if all(checks.values()) else "BAYAT YETERLİ (değişiklik yok)"
        out.update(blocks_n=len(df), fresh_better_share=round(float(better.mean()), 3), mean_rel_gain=round(rel, 5),
                   last12_share=round(last_share, 3), skill_share=round(skill, 3), checks=checks, verdict=verdict)
        print(f"blok {len(df)} | taze iyi payı {better.mean():.2f} | ort. göreli iyileşme %{rel * 100:.2f} | son 12 ay payı "
              f"{last_share:.2f} | tabandan iyi payı {skill:.2f}")
        print(checks, "->", verdict)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

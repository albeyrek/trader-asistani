"""BIST sağlamlık testi: kazanç birkaç olağanüstü yıla ve iyimser varsayımlara mı dayanıyor?

python -m scanner.sagliklab        (bulutta: .github/workflows/analyst.yml, modül "sagliklab")

Bu bir tanı testidir (canlı kuralı değiştirmez). Canlı kurallar ve portföy düzeniyle 2018'den beri BIST:
  simdiki      : şimdiki varsayımlar (işlem başına tek yön maliyet %0,25)
  maliyet2x    : maliyet %0,50 (daha geniş fark ve kayma)
  maliyet3x    : maliyet %0,75
  kotu_dolum   : her alım giriş bölgesinin ÜST sınırından dolar (sınırın içinde en kötü fiyat)
  ikisi        : maliyet2x + kotu_dolum
Ek olarak her satır için 2020 ve 2022 yılları çıkarılıp kalan yılların bileşik yıllık getirisi hesaplanır.
Karar (sonuçtan önce): "SAĞLAM" = hepsi birden: (a) şimdiki, 2020 ve 2022 çıkarılınca yıllık getiri >= %10; (b) maliyet2x yıllık
getiri >= %30; (c) kotu_dolum yıllık getiri >= %25. Aksi halde "KIRILGAN" (hangi şart tutmadı raporda yazılır).
Kırılgan çıkarsa canlı kural otomatik değişmez; rapor kullanıcıya pozisyon boyutunu gözden geçirmeyi önerir.
"""
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import paper
from .config import DATA_DIR
from .drawdown import summary

OUT_FILE = DATA_DIR / "model" / "sagliklab_test.json"
VARIANTS = {
    "maliyet2x": {"cost_mult": 2.0}, "maliyet3x": {"cost_mult": 3.0},
    "kotu_dolum": {"fill_worst": True}, "ikisi": {"cost_mult": 2.0, "fill_worst": True},
}
EXCLUDE = ("2020", "2022")


def cagr_without(years: dict, drop=EXCLUDE) -> float | None:
    rest = [v for y, v in years.items() if y not in drop]
    if not rest:
        return None
    return round(float((np.prod([1 + v / 100 for v in rest]) ** (1 / len(rest)) - 1) * 100), 2)


def verdict(rows: dict) -> dict:
    checks = {
        "a_2020_2022_cikarilinca_yillik>=10": (rows["simdiki"]["cagr_ex"] or -99) >= 10,
        "b_maliyet2x_yillik>=30": rows["maliyet2x"]["cagr"] >= 30,
        "c_kotu_dolum_yillik>=25": rows["kotu_dolum"]["cagr"] >= 25,
    }
    return {"checks": {k: bool(v) for k, v in checks.items()}, "verdict": "SAĞLAM" if all(checks.values()) else "KIRILGAN"}


def main() -> None:
    t0 = time.time()
    prices, inputs = paper.backtest_signals()
    smap = paper._sector_map()
    sig = inputs["BIST"][0]
    kw = paper._sim_kwargs("BIST", smap)
    base_cost = paper.COST["BIST"]
    rows = {}
    try:
        for key, v in {"simdiki": {}, **VARIANTS}.items():
            v = dict(v)
            paper.COST["BIST"] = base_cost * v.pop("cost_mult", 1.0)
            res = paper.simulate(sig, prices, "BIST", start=paper.BACKTEST_START, **kw, **v)
            rows[key] = summary(res)
            rows[key]["cagr_ex"] = cagr_without(rows[key]["years"])
            r = rows[key]
            print(f"BIST {key:11} yıllık %{r['cagr']:6.2f}  (2020 ve 2022 çıkarılınca %{r['cagr_ex']})  düşüş %{r['max_dd']:7.2f}  "
                  f"oran {r['ratio']}  işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
    finally:
        paper.COST["BIST"] = base_cost
    print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "rows": rows, **verdict(rows)}
    print(out["checks"], "->", out["verdict"])
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

"""Giriş zamanlaması testi: bölgeye gelince hemen almak mı, gün sonu teyidiyle ertesi gün almak mı daha iyi?

python -m scanner.entrytiminglab        (bulutta: .github/workflows/analyst.yml, modül "entrytiminglab")

Seçenekler ve kabul şartı sonuca bakmadan önce sabitlendi (canlı kurallar ve portföy düzeni aynen):
  simdiki: bölgeye dokunan gün, bölge içi fiyattan al (canlı kural)
  teyit_kapanis: bölgeye dokunan günün kapanışı bölgenin alt sınırının altına düşmediyse ertesi gün açılışta al
  teyit_yesil: yukarıdakine ek olarak o günün mumu yeşil (kapanış > açılış) olmalı
  (bekleme süresi canlıdaki ENTRY_DAYS=5 gündür; teyit gelmezse emir sönmeden iptal olur)
  kabul: (getiri/düşüş oranı en az %10 iyi ve yıllık getiri kaybı <= 2 puan) ya da (yıllık getiri en az 3 puan iyi ve
  oran kötüleşmiyor); yılların en az %60'ında şimdikinden iyi; diğer teyit seçeneği (komşu) de şimdikinden iyi.
"""
import json
import time

import pandas as pd

from . import paper
from .config import DATA_DIR
from .drawdown import summary
from .entrylab import decide

OUT_FILE = DATA_DIR / "model" / "entrytiminglab_test.json"
VARIANTS = {
    "teyit_kapanis": {"confirm": "kapanis"},
    "teyit_yesil": {"confirm": "yesil"},
}
NEIGHBORS = {"teyit_kapanis": ["teyit_yesil"], "teyit_yesil": ["teyit_kapanis"]}


def main() -> None:
    import os
    from pathlib import Path
    from . import entrylab
    entrylab.NEIGHBORS = {**entrylab.NEIGHBORS, **NEIGHBORS}
    t0 = time.time()
    prices, inputs = paper.backtest_signals()
    smap = paper._sector_map()
    out = {"generated_at": pd.Timestamp.now(tz="UTC").isoformat(), "variants": VARIANTS, "markets": {}}
    for market, (sig, _, _) in inputs.items():
        kw = paper._sim_kwargs(market, smap)
        rows = {}
        for key, v in {"simdiki": {}, **VARIANTS}.items():
            res = paper.simulate(sig, prices, market, start=paper.BACKTEST_START, **kw, **v)
            rows[key] = summary(res)
            r = rows[key]
            print(f"{market} {key:14} yıllık %{r['cagr']:6.2f}  düşüş %{r['max_dd']:7.2f}  oran {r['ratio']}  "
                  f"işlem {r['trades']}  ort. {r['avg_r']}R", flush=True)
        dec = decide(rows)
        out["markets"][market] = {"variants": rows, **dec}
        print(pd.DataFrame({k: v["years"] for k, v in rows.items()}).to_string(), flush=True)
        print(f"{market}: kabul edilen {dec['passed'] or 'yok'} -> seçilen {dec['chosen'] or 'değişiklik yok'}", flush=True)
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

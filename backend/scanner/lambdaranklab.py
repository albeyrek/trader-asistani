"""LambdaRank adayı, model yarışının şampiyon şartına göre (yarışın kendisini ve şampiyon dosyalarını değiştirmeden).

python -m scanner.lambdaranklab        (bulutta: .github/workflows/analyst.yml, modül "lambdaranklab")

research.py'deki yarışla aynı veri, aynı kayan test ve aynı şampiyon şartı (research.judge: haftalık fark t >= 2,5, en az +0,05R,
yılların >= %60'ında pozitif, en iyi yıl çıkarılınca da üstün). Karşılaştırma için yarışın en iyi mevcut adayları ("sektor_dogrusal",
"sektor") ile aynı koşulda çalıştırılır. Şampiyon dosyası yazılmaz, canlı sıralama değişmez; sonuç raporda yorumlanır.
Önceden yazılan karar: "lambdarank" şartı geçerse haftalık yarış bunu zaten şampiyon yapar (research.py'ye eklendi); geçmezse
aday yarışta kalır ve her hafta yeniden denenir.
"""
import json
import os
import time
from pathlib import Path

import pandas as pd

from . import exits, learn, research
from . import history as hist
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "lambdaranklab_test.json"
KEYS = ("sektor_dogrusal", "sektor", "lambdarank")


def main() -> None:
    t0 = time.time()
    if "lambdarank" not in research.CANDIDATES:
        print("lightgbm yok: aday çalıştırılamadı")
        return
    samples = pd.read_parquet(learn.SAMPLES_FILE)
    trades = pd.read_parquet(exits.TRADES_FILE)
    rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    prices = hist.load_long()
    smap = research.sector_map()
    out = {"markets": {}}
    for market in ("BIST", "US"):
        rule = research.selected_rule(market, rep)
        syms = samples.loc[samples["market"] == market, "yf_symbol"].unique()
        secs = research.sector_frame(prices[prices["yf_symbol"].isin(syms)], {s: smap[s] for s in syms if s in smap})
        d, embargo = research.dataset(market, samples, trades, secs, rule)
        res = {}
        for key in KEYS:
            oos = research.evaluate(d, embargo, key)
            if oos.empty:
                continue
            res[key] = {"name": research.CANDIDATES[key][0], **research.judge(research.weekly(oos, "pred"), research._ic(oos))}
            r = res[key]
            print(f"{market} {key:16} ilk{learn.TOP_K} {r['top_r']:+.3f}R (kural {r['rule_r']:+.3f}) fark {r['edge']:+.3f} t {r['edge_t']:.2f} "
                  f"yıl pozitif %{r['years_positive'] * 100:.0f} | {'ŞAMPİYON ŞARTINI GEÇTİ' if r['passed'] else '; '.join(r['why_not'])}"
                  f"  [{time.time() - t0:.0f} sn]", flush=True)
        out["markets"][market] = res
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"Bitti ({time.time() - t0:.0f} sn)")


if __name__ == "__main__":
    main()

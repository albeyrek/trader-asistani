"""Canlı BIST stopları: stoplar aynı günlerde / aynı sektörlerde mi toplandı (bağlantılı risk), yoksa genel mi?

python -m scanner.canlistoplab        (bulutta: .github/workflows/analyst.yml, modül "canlistoplab")

Tanı testidir (canlı kuralı değiştirmez). Asistanın gerçek öneri geçmişinden kapanan BIST işlemleri ve aynı dönemin test
işlemleri karşılaştırılır. Sonuçtan önce yazılan yorum şartı:
  "BAĞLANTILI" = stopların >= %50'si, aynı çıkış gününde en az 3 stopun olduğu günlere düşüyor VEYA tek bir sektör stopların
  >= %40'ını oluşturuyor. Aksi halde "DAĞINIK". Ayrıca canlı stop oranı ile test stop oranı yan yana yazılır.
Bağlantılı çıkarsa öneri: aynı gün/sektör sınırı (zaten sektör sınırı 3, haftalık sınır testi ayrı bir fikir). Canlı kural değişmez.
"""
import json
import os
from pathlib import Path

import pandas as pd

from . import assistant_track as at
from . import history as hist
from . import paper
from .config import DATA_DIR

OUT_FILE = DATA_DIR / "model" / "canlistoplab_test.json"


def main() -> None:
    prices = hist.load_long()
    smap = paper._sector_map() or {}
    h = at.load_history()
    yf_of = {c["symbol"]: c.get("yf") for x in h if x["market"] == "BIST" for c in x["candidates"]}
    trades = [t for t in at.trades_of(h, prices, "BIST") if t.get("status") in ("stop", "target", "timeout", "trail")]
    df = pd.DataFrame(trades)
    out = {"closed": len(df)}
    if df.empty:
        print("kapanan canlı BIST işlemi yok")
    else:
        df["sector"] = [smap.get(yf_of.get(s), "?") for s in df["symbol"]]
        stops = df[df["status"] == "stop"]
        print(df[["date", "symbol", "sector", "setup", "regime", "status", "r", "exit_date"]].to_string())
        by_day = stops.groupby("exit_date").size()
        clustered = int(by_day[by_day >= 3].sum())
        top_sector = stops["sector"].value_counts()
        share_day = clustered / max(len(stops), 1)
        share_sec = float(top_sector.iloc[0] / max(len(stops), 1)) if len(top_sector) else 0.0
        verdict = "BAĞLANTILI" if share_day >= 0.5 or share_sec >= 0.4 else "DAĞINIK"
        print("stop sayısı", len(stops), "/ kapanan", len(df), "| aynı çıkış gününde >=3 stop payı", round(share_day, 2),
              "| en kalabalık sektör payı", round(share_sec, 2), top_sector.head(3).to_dict(), "->", verdict)
        print("stoplar çıkış gününe göre:", by_day.to_dict())
        # aynı dönemin test işlemleri
        _, inputs = paper.backtest_signals()
        sig = inputs["BIST"][0]
        res = paper.simulate(sig, prices, "BIST", start=paper.BACKTEST_START, max_closed=10 ** 6, **paper._sim_kwargs("BIST", smap))
        bt = pd.DataFrame(res["closed"])
        first = df["date"].min()
        bt_all, bt_recent = bt, bt[bt["entry_date"] >= first]
        share = lambda d: round(float((d["how"] == "stop").mean()), 3) if len(d) else None  # noqa: E731
        print(f"test stop oranı: tüm dönem {share(bt_all)} (n={len(bt_all)}), canlı dönemle aynı tarihler {share(bt_recent)} "
              f"(n={len(bt_recent)}, ort. R {round(float(bt_recent['r'].mean()), 2) if len(bt_recent) else None}); "
              f"canlı stop oranı {round(len(stops) / len(df), 3)} (n={len(df)}, ort. R {round(float(df['r'].mean()), 2)})")
        out.update(stops=len(stops), share_same_day=round(share_day, 3), share_top_sector=round(share_sec, 3),
                   top_sectors=top_sector.head(3).to_dict(), verdict=verdict, by_exit_day={str(k): int(v) for k, v in by_day.items()},
                   test_stop_share_all=share(bt_all), test_stop_share_live_period=share(bt_recent),
                   live_stop_share=round(len(stops) / len(df), 3))
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if os.environ.get("ANALYST_OUT"):
        (Path(os.environ["ANALYST_OUT"]) / OUT_FILE.name).write_text(OUT_FILE.read_text(encoding="utf-8"), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Tarama sonuçlarını GitHub Pages'te yayınlanacak statik JSON dosyalarına çevirir:
python -m scanner.export [--out site]

site/data/
  meta.json                     son veri tarihi, hisse sayıları, güvenilirlik notları
  {BIST,US}/up.json             en yüksek skorlu 100 hisse  ({total, items})
  {BIST,US}/down.json           en düşük skorlu 100 hisse
  {BIST,US}/alerts.json         uyarısı olan hisseler
  {BIST,US}/index.json          tüm hisselerin özet satırları (arama ve izleme listesi telefonda yapılır)
  stock/{BIST,US}/{KOD}.json    hisse detayı (grafik, gerekçeler, haberler)
  watch_meta.json               haber bekçisi (Cloudflare Worker) için hisse kodları, şirket adı anahtarları,
                                sınıflandırma kuralları ve eşikler (tek kaynak: Python kodu)
  levels.json                   gün içi alarmlar için son kapanış, destek, direnç, stop seviyeleri
  market.json                   piyasa rejimi: endeksler, genişlik ve geçmişi, rejim etiketi, sektörler
  health.json                   sistem sağlığı: veri tazeliği, kaynaklar, öğrenme yaşı, canlı sonuç sapması
  changelog.json                değişiklik günlüğü: asistanın davranışını etkileyen değişiklikler (el ile + otomatik)
  assistant.json                asistan: günün alım adayları, işlem planları, kural tabanlı yorumlar
  assistant_score.json          asistan karnesi: geçmiş adaylar plana uyulsaydı sonuç (R)
  assistant_history.json        karnenin ham geçmişi
  model.json                    öğrenen model: eğitim tarihi, ileriye dönük test sonuçları, öğrenilenler
  timemachine/{yıl}.json        zaman makinesi: geçmiş her haftada asistanın seçimleri ve sonrasında olanlar
  scorecard.json                sinyal karnesi: geçmiş listelerin 5/10/20 gün sonraki fazla getirisi
  signals_history.json          karnenin ham geçmişi (önbellek silinirse buradan devam edilir)
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import pandas as pd

from . import market as market_view  # "market" döngü değişkeni olarak da kullanılıyor
from . import assistant, assistant_track, changelog, exits, health, learn, paper, research, scorecard, skips, us_strategy, views
from .config import DATA_DIR, ROOT
from .news import HIGH_SEVERITY, ITEMS_FILE, SOFT_CATEGORIES, _name_token
from .prices import load_prices, to_weekly
from .scan import RESULTS_FILE
from .sentiment import rules_json
from .watch import MAX_PER_DEVICE, MIN_ABS_SENTIMENT

TOP_N = 100


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _list(df: pd.DataFrame, total: int | None = None) -> dict:
    """total: listenin kesilmeden önceki boyu (uygulama '470 hisse' gibi gösterir)."""
    return {"total": len(df) if total is None else total,
            "items": [views.row(r, views.LIST_FIELDS) for _, r in df.iterrows()]}


AGENDA_ARCHIVE = DATA_DIR / "agenda_history.json"
AGENDA_KEEP_DAYS = 800


def archive_agenda(agenda: dict | None, day: str) -> None:
    """Gündemin günlük özeti saklanır (haber geçmişi olmadığı için model şimdilik öğrenemiyor; birkaç ay sonra
    öğrenebilsin diye bugünden itibaren biriktirilir). Aynı gün tekrar çalışırsa güncellenir."""
    if not agenda:
        return
    hist = json.loads(AGENDA_ARCHIVE.read_text(encoding="utf-8")) if AGENDA_ARCHIVE.exists() else []
    risk = agenda.get("risk") or {}
    entry = {
        "date": day, "risk_score": risk.get("score"), "risk_level": risk.get("level"),
        "risk_components": risk.get("components"),
        "themes": {t["theme"]: {"count": t["count"], "tone": t["tone"]} for t in agenda.get("themes", [])},
        "sectors": {s["sector"]: s["score"] for s in agenda.get("sectors", [])},
        "ai_titles": [t["title"] for t in (agenda.get("ai") or {}).get("themes", [])],
    }
    hist = [h for h in hist if h["date"] != day] + [entry]
    AGENDA_ARCHIVE.write_text(json.dumps(hist[-AGENDA_KEEP_DAYS:], ensure_ascii=False), encoding="utf-8")


def export(out: Path) -> None:
    t0 = time.time()
    data = out / "data"
    if data.exists():
        shutil.rmtree(data)
    all_prices = load_prices()  # endeksler dahil
    raw_scan = pd.read_parquet(RESULTS_FILE)
    side = views.SideData(all_prices, raw_scan)  # bilanço, temel veriler, göreli güç, sektörler
    scan = side.enrich(raw_scan)
    choch_raw = None
    try:  # filtreler ekranı için dipten dönüş (CHoCH) alanları; radar da aynı sinyalleri kullanır
        from . import radar
        choch_raw = radar.all_signals(all_prices)
        scan = radar.scan_columns(choch_raw, scan, all_prices)
    except Exception as exc:  # deneysel alanlar ana dışa aktarmayı durdurmasın
        skips.note("dönüş alanları", exc)
    news = pd.read_parquet(ITEMS_FILE) if ITEMS_FILE.exists() else None
    updated = pd.Timestamp(RESULTS_FILE.stat().st_mtime, unit="s", tz="UTC")

    _write(data / "meta.json", views.meta(scan, updated))
    for market, g in scan.groupby("market"):
        _write(data / market / "up.json", _list(g.sort_values("combined_score", ascending=False).head(TOP_N), len(g)))
        _write(data / market / "down.json", _list(g.sort_values("combined_score").head(TOP_N), len(g)))
        alerts = g[g["alerts"].fillna("[]") != "[]"].sort_values("combined_score")
        _write(data / market / "alerts.json", _list(alerts))
        _write(data / market / "index.json", _list(g.sort_values("symbol")))

    prices = all_prices[all_prices["yf_symbol"].isin(scan["yf_symbol"])]
    daily = dict(tuple(prices.groupby("yf_symbol")))
    weekly = dict(tuple(to_weekly(prices).groupby("yf_symbol")))
    news_by = dict(tuple(news.groupby(["market", "symbol"]))) if news is not None else {}
    for i, (_, r) in enumerate(scan.iterrows(), 1):
        sym = r["yf_symbol"]
        if sym not in daily:
            continue
        detail = views.stock_detail(r, daily[sym], weekly.get(sym, daily[sym].iloc[:0]),
                                    news_by.get((r["market"], r["symbol"])), side)
        _write(data / "stock" / r["market"] / f"{r['symbol']}.json", detail)
        if i % 1000 == 0:
            print(f"  {i}/{len(scan)} hisse detayı")

    _write(data / "watch_meta.json", {
        "bist": sorted(scan.loc[scan["market"] == "BIST", "symbol"]),
        "names": {f"{r.market}:{r.symbol}": _name_token(r.name) for r in scan.itertuples()},
        "yf": {r.symbol: r.yf_symbol for r in scan[scan["market"] == "US"].itertuples()},
        "rules": rules_json(),
        "thresholds": {
            "high_severity": HIGH_SEVERITY,
            "soft_categories": sorted(SOFT_CATEGORIES),
            "min_abs_sentiment": MIN_ABS_SENTIMENT,
            "max_per_device": MAX_PER_DEVICE,
        },
    })
    # Piyasa rejimi: endeksler, genişlik, rejim etiketi (tüm fiyatlar gerekir: endeksler taranan hisselerde değil)
    overview = market_view.overview(all_prices, scan, side.sectors)
    _write(data / "market.json", overview)
    # Sistem sağlığı: veri sorunu olan piyasada asistan aday vermez; canlı sonuçlar testten belirgin kötüyse temkinli
    # (sapma için dünkü karne kullanılır: bugünün adayları henüz sonuçlanmadı)
    model_meta = json.loads(learn.META_FILE.read_text(encoding="utf-8")) if learn.META_FILE.exists() else None
    exits_rep = json.loads(exits.REPORT_JSON.read_text(encoding="utf-8")) if exits.REPORT_JSON.exists() else None
    prev_score = assistant_track.evaluate(assistant_track.load_history(), all_prices)
    yf_map = {f"{r.market}:{r.symbol}": r.yf_symbol for r in scan.itertuples()}
    # Asistanın sanal portföyü (dünkü listelerle; bugünkü henüz alınmadı): düşüş freni ve aynı yaştaki test portföyleriyle karşılaştırma
    try:
        paper_now = paper.live(assistant_track.load_history(), all_prices, yf_map)
    except Exception as exc:  # hesaplanamazsa asistan frensiz devam eder
        skips.note("sanal portföy", exc)
        paper_now = {}
    bt = json.loads(paper.BACKTEST_FILE.read_text(encoding="utf-8")).get("markets", {}) if paper.BACKTEST_FILE.exists() else {}
    hl = health.safe_build(scan, all_prices, news, prev_score, model_meta, exits_rep, health.kap_archive(),
                           {m: {"days": paper.age_days(r, all_prices), "return_pct": r["return_pct"]} for m, r in paper_now.items()},
                           {m: r.get("young") for m, r in bt.items()}, assistant_track.load_history())
    hl["paper_dd"] = {m: paper.drawdown_now(r) for m, r in paper_now.items()}
    _write(data / "health.json", hl)
    health.archive_universe(raw_scan, str(scan["date"].max()))
    print(f"  sağlık: {hl['overall']} ({sum(c['status'] != 'ok' for c in hl['checks'])} uyarı/hata)")
    _write(data / "changelog.json", changelog.update(model_meta, exits_rep, str(scan["date"].max())))
    # Asistan: günün alım adayları ve işlem planları; geçmiş adayların sonucu (asistan karnesi)
    asst = assistant.build(scan, all_prices, overview, side, updated, hl)
    archive_agenda(asst.get("agenda_snapshot"), str(scan["date"].max()))
    asst.pop("agenda_snapshot", None)
    _write(data / "assistant.json", asst)
    yf_of = {f"{r.market}:{r.symbol}": r.yf_symbol for r in scan.itertuples()}
    a_hist = assistant_track.record(assistant_track.load_history(), asst, yf_of)
    assistant_track.save_history(a_hist)
    _write(data / "assistant_history.json", a_hist)
    _write(data / "assistant_score.json", assistant_track.evaluate(a_hist, all_prices))
    # Sanal portföy: canlı (asistanın gerçek listeleri, her gün) + 2018'den beri test (haftalık öğrenmede hesaplanır)
    backtest_rep = json.loads(paper.BACKTEST_FILE.read_text(encoding="utf-8")) if paper.BACKTEST_FILE.exists() else None
    _write(data / "paper.json", {"live": paper.live(a_hist, all_prices, yf_of), "backtest": backtest_rep,
                                 "settings": {"capital": paper.CAPITAL, "cost_pct": {k: v * 100 for k, v in paper.COST.items()},
                                              "risk_pct": paper.RISK_PCT * 100, "max_positions": paper.MAX_POSITIONS,
                                              "participation_pct": paper.PARTICIPATION * 100}})
    # Öğrenen model: nasıl öğrendiği, test sonuçları, neye baktığı (haftalık eğitim: scanner/learn.py)
    if model_meta:
        _write(data / "model.json", model_meta)
    # ABD strateji araştırması: karşılaştırma (haftalık öğrenmede), deneysel momentum portföyünün bugünkü hisseleri ve
    # canlı testi (her gün)
    try:
        us_rep = json.loads(us_strategy.REPORT_JSON.read_text(encoding="utf-8")) if us_strategy.REPORT_JSON.exists() else None
        sym_of = {r.yf_symbol: r.symbol for r in scan[scan["market"] == "US"].itertuples()}
        cur = us_strategy.current_portfolio(all_prices, us_strategy.EXPERIMENT)
        for h in cur["holdings"]:
            h["symbol"] = sym_of.get(h["yf"], h["yf"].replace("-", "."))
        fwd = us_strategy.forward(all_prices)
        if fwd:
            fwd["holdings"] = [sym_of.get(y, y.replace("-", ".")) for y in fwd["holdings"]]
        _write(data / "us_strategy.json", {
            "recommended": us_strategy.RECOMMENDED, "experiment": us_strategy.EXPERIMENT, "current": cur, "forward": fwd,
            "report": {k: {kk: vv for kk, vv in v.items() if kk != "curve"} for k, v in us_rep["strategies"].items()}
            if us_rep else None,
            "curves": {k: us_rep["strategies"][k]["curve"] for k in (us_strategy.RECOMMENDED, us_strategy.EXPERIMENT)
                       if us_rep and k in us_rep["strategies"]},
        })
    except Exception as exc:  # araştırma çıktısı ana dışa aktarmayı durdurmasın
        skips.note("ABD strateji çıktısı", exc)
    # Deneysel listeler (asıl adaylardan ayrı): dönüş radarı (CHoCH) ve BIST uzun vade (scanner/radar.py)
    try:
        from . import radar
        _write(data / "radar.json", radar.build(all_prices, scan, choch_raw))
    except Exception as exc:  # deneysel çıktı ana dışa aktarmayı durdurmasın
        skips.note("deneysel listeler", exc)
    # Canlı arena: dondurulmuş yaklaşımların gerçek piyasada sanal yarışı (scanner/arena.py)
    try:
        from . import arena
        _write(data / "arena.json", arena.build(all_prices, a_hist, yf_of, choch_raw))
    except Exception as exc:
        skips.note("arena", exc)
    # Çıkış kuralları karşılaştırması (haftalık öğrenmede güncellenir: scanner/exits.py)
    if exits_rep:
        rep = exits_rep
        _write(data / "exits.json", {"generated_at": rep["generated_at"], "selected": rep.get("selected", {}),
                                     "policies": rep["policies"]["live"], "walk_forward": rep["walk_forward"]["live"]})
    # Model yarışı (haftalık öğrenmede: scanner/research.py) ve isabet yol haritası (backend/roadmap.json)
    if research.RESEARCH_FILE.exists():
        _write(data / "research.json", json.loads(research.RESEARCH_FILE.read_text(encoding="utf-8")))
    roadmap_file = ROOT / "roadmap.json"
    if roadmap_file.exists():
        _write(data / "roadmap.json", json.loads(roadmap_file.read_text(encoding="utf-8")))
    # Zaman makinesi: geçmiş haftalarda asistanın seçimleri ve sonuçları (yıl başına bir dosya)
    if learn.TIMEMACHINE_FILE.exists():
        tm = json.loads(learn.TIMEMACHINE_FILE.read_text(encoding="utf-8"))
        for year, markets in tm.items():
            _write(data / "timemachine" / f"{year}.json", markets)
        _write(data / "timemachine" / "index.json", {"years": sorted(tm)})
    # Sinyal karnesi: bugünün listelerini kaydet, geçmiştekilerin sonraki getirisini ölç
    history = scorecard.record(scorecard.load_history(), scan)
    scorecard.save_history(history)
    _write(data / "signals_history.json", history)
    _write(data / "scorecard.json", scorecard.evaluate(history, all_prices, scan))
    # Gün içi fiyat alarmları için seviyeler: "PİYASA:KOD" -> [yahoo kodu, son kapanış, destek, direnç, stop]
    _write(data / "levels.json", views.levels_map(scan))
    # Atlanan adımlar ancak şimdi belli: sağlık dosyası son haliyle yeniden yazılır
    _write(data / "health.json", health.finish(hl))
    # GitHub Pages'in Jekyll işlemesini kapat (alt çizgili dosyalar vb. sorun çıkarmasın)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    index = out / "index.html"
    if not index.exists():
        index.write_text("<!doctype html><meta charset=utf-8><title>Trader Asistanı veri</title>"
                         "<p>Trader Asistanı uygulamasının veri dosyaları. Yatırım tavsiyesi değildir.</p>",
                         encoding="utf-8")
    size = sum(f.stat().st_size for f in data.rglob("*.json")) / 1e6
    print(f"Dışa aktarma tamam: {len(scan)} hisse, {size:.0f} MB ({time.time() - t0:.0f} sn)")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default=str(ROOT.parent / "site"))
    export(Path(p.parse_args().out))


if __name__ == "__main__":
    main()

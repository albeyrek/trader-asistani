"""Deney sayacı: kaç deney ve kaç seçenek denendi? (çoklu test dürüstlüğü)

python -m scanner.trials        -> backend/research/trials.json

Aynı veride çok fikir denendikçe şans eseri "geçen" kural çıkma ihtimali artar (bkz. Deflated Sharpe / PBO yazıları). Bu sayaç,
backend/research/requests altındaki her isteği ve results altındaki sonuç dosyalarındaki seçenek x piyasa sayısını toplar;
haftalık rapor "bugüne dek N deney, M seçenek" cümlesini yazar. Sayı alt sınırdır (eski çalışmalar, elle denenenler yok).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent / "research"
OUT = HERE / "trials.json"


def variants_in(path: Path) -> int:
    """Bir sonuç dosyasındaki seçenek x piyasa sayısı (bilinmiyorsa 1)."""
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    if isinstance(d.get("markets"), dict):
        return sum(max(len(m.get("variants", m.get("candidates", {})) or {}), 1) for m in d["markets"].values() if isinstance(m, dict))
    if isinstance(d.get("rows"), dict):
        return len(d["rows"])
    if isinstance(d.get("variants"), dict):
        return len(d["variants"])
    return 1


def collect() -> dict:
    reqs = sorted((HERE / "requests").glob("*.json"))
    experiments, variants = [], 0
    for r in reqs:
        try:
            req = json.loads(r.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        n = sum(variants_in(p) for p in (HERE / "results" / req["id"]).glob("*_test.json")) or 1
        variants += n
        experiments.append({"id": req["id"], "title": req.get("title"), "variants": n})
    return {"experiments": len(experiments), "variants": variants, "items": experiments}


def main() -> None:
    out = collect()
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Bugüne dek {out['experiments']} deney, en az {out['variants']} seçenek x piyasa denendi.")


if __name__ == "__main__":
    main()

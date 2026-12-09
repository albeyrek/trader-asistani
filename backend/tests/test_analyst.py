"""Analist deney koşucusu (ağ gerekmez): cd backend && python -m pytest -q"""
import json

from scanner import analyst


def req(**kw):
    return {"id": "2026-12-12-giris-zamanlamasi", "module": "entrylab", "args": [], "acceptance": "oran %10 iyi",
            "timeout_min": 90, **kw}


def test_validate_ok():
    assert analyst.validate(req()) == []
    assert analyst.validate(req(module="labs.hacim", args=["--market", "BIST"])) == []


def test_validate_rejects_unsafe():
    assert analyst.validate(req(id="../main"))  # dosya yolu kaçışı
    assert analyst.validate(req(module="os; rm -rf /"))  # modül adı dışında bir şey
    assert analyst.validate(req(args=["$(curl x)"]))  # kabuk ifadesi
    assert analyst.validate(req(acceptance=" "))  # kabul şartı önceden yazılmalı
    assert analyst.validate(req(timeout_min=500))


def test_pending(tmp_path):
    rq, rs = tmp_path / "requests", tmp_path / "results"
    rq.mkdir()
    (rq / "a.json").write_text(json.dumps(req(id="2026-12-05-a")), encoding="utf-8")
    (rq / "b.json").write_text(json.dumps(req(id="2026-12-12-b")), encoding="utf-8")
    (rs / "2026-12-05-a").mkdir(parents=True)
    (rs / "2026-12-05-a" / "done.json").write_text("{}", encoding="utf-8")
    assert [f.name for f, _ in analyst.pending(rq, rs)] == ["b.json"]
    assert analyst.pending(tmp_path / "yok", rs) == []

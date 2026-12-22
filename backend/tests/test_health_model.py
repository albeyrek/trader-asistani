import pandas as pd

from scanner.health import learning_checks


def _ago(days: int) -> str:
    return (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days, hours=1)).isoformat()


def _model(meta: dict) -> dict:
    return next(c for c in learning_checks(meta, None, None) if c["id"] == "model")


def test_reddedilen_yeni_model_uyari_uretmez():
    c = _model({"trained_at": _ago(16), "last_attempt": {"at": _ago(0), "adopted": False}})
    assert c["status"] == "ok"
    assert "testi geçemedi" in c["detail"]


def test_ogrenme_calismiyorsa_uyarir():
    assert _model({"trained_at": _ago(30), "last_attempt": {"at": _ago(20), "adopted": False}})["status"] == "error"
    assert _model({"trained_at": _ago(10)})["status"] == "warn"  # eski biçim: deneme kaydı yoksa eğitim tarihi


def test_devreye_giren_model():
    c = _model({"trained_at": _ago(2), "last_attempt": {"at": _ago(2), "adopted": True}})
    assert c["status"] == "ok" and c["detail"].startswith("Son güncelleme 2 gün")

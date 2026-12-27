"""Yönetici alımları: yalnızca gerçek piyasa alımı sayılır, geleceğe bakılmaz, adres yoksa istek atılmaz."""
import io
import zipfile

import numpy as np
import pandas as pd
import pytest

from scanner import insiders, yoneticilab


def _zip(trans: list[tuple], owners: list[tuple], subs: list[tuple]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for (name, cols), rows in zip(insiders.TABLES.items(), (subs, owners, trans)):
            z.writestr(name, "\n".join("\t".join(map(str, r)) for r in [(*cols, "FAZLA"), *((*r, "x") for r in rows)]))
    return buf.getvalue()


def test_yalnizca_yonetici_piyasa_alimi_sayilir():
    trans = [("A1", "01-DEC-2026", "P", "0", 1000, 60, "A"), ("A1", "02-DEC-2026", "P", "0", 100, 50, "A"),  # iki parça: 65.000
             ("A2", "01-DEC-2026", "A", "0", 1000, 60, "A"),      # hisse ödülü
             ("A3", "01-DEC-2026", "S", "0", 1000, 60, "D"),      # satış
             ("A4", "01-DEC-2026", "P", "0", 1000, 60, "A"),      # yalnızca büyük ortak
             ("A5", "01-DEC-2026", "P", "0", 1000, 60, "A"),      # düzeltme bildirimi
             ("A6", "01-DEC-2026", "P", "1", 1000, 60, "A")]      # takas
    owners = [("A1", "7", "Director"), ("A1", "8", "Officer"), ("A2", "7", "Officer"), ("A3", "7", "Officer"), ("A4", "9", "TenPercentOwner"),
              ("A5", "7", "Officer"), ("A6", "7", "Officer")]
    subs = [(f"A{i}", "03-DEC-2026", "4/A" if i == 5 else "4", "NYSE: BRK.B") for i in range(1, 7)]
    df = insiders.parse(_zip(trans, owners, subs))
    assert df.to_dict("records") == [{"filed": pd.Timestamp("2026-12-03"), "yf": "BRK-B", "owner": "7", "value": 65000.0}]


def test_beklenmeyen_dosya_sessizce_gecilmez():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in insiders.TABLES:
            z.writestr(n, "BASKA\tSUTUN\n1\t2\n")
    with pytest.raises(ValueError):
        insiders.parse(buf.getvalue())


def test_gelecege_bakilmaz():
    buys = pd.DataFrame({"filed": pd.to_datetime(["2026-09-01", "2026-12-01", "2026-12-10"]), "yf": "ACME", "owner": ["1", "2", "3"], "value": [1.0, 10.0, 100.0]})
    asked = pd.DataFrame({"yf_symbol": ["ACME", "ACME", "YOK"], "date": pd.to_datetime(["2026-12-10", "2026-12-11", "2026-12-11"])}, index=[5, 9, 11])
    out = insiders.bought(buys, asked, 90)
    assert out["value"].tolist() == [10.0, 110.0, 0.0] and out["owners"].tolist() == [1, 2, 0]  # aynı gün bildirilen sayılmaz


def test_adres_yoksa_istek_atilmaz(monkeypatch):
    monkeypatch.delenv("SEC_CONTACT", raising=False)
    monkeypatch.setattr(insiders.sys, "platform", "linux")
    monkeypatch.setattr(insiders.sys, "argv", ["insiders"])
    monkeypatch.setattr(insiders.requests, "get", lambda *a, **k: pytest.fail("istek atılmamalı"))
    with pytest.raises(SystemExit):
        insiders.main()


def test_karar_sarti():
    r = lambda c, dd=-20.0: {"cagr": c, "max_dd": dd, "years": {"2021": c, "2024": c}}  # noqa: E731
    pair = lambda a, n, fake=4: {"canli": r(4), "al90": r(a), "al60": r(n), "al120": r(n), "sahte": r(fake)}  # noqa: E731
    assert yoneticilab.decide([pair(8, 6)] * 20, 400)["verdict"] == "GEÇTİ"
    assert yoneticilab.decide([pair(6, 6)] * 20, 400)["verdict"] == "GEÇMEDİ"      # ortanca +2 yetmez
    assert yoneticilab.decide([pair(8, 3)] * 20, 400)["verdict"] == "GEÇMEDİ"      # komşular kötü: tesadüf
    assert yoneticilab.decide([pair(8, 6, fake=7)] * 20, 400)["verdict"] == "GEÇMEDİ"  # karıştırılmış işaret de aynı işi görüyor: bilgi yok
    assert yoneticilab.decide([pair(8, 6)] * 20, 40)["verdict"] == "YETERSİZ VERİ"


def test_kontrol_isareti_gun_icinde_karisir():
    dates = pd.Series(pd.to_datetime(["2026-01-02"] * 50 + ["2026-01-09"] * 50))
    hit = np.array([True] * 5 + [False] * 45 + [True] * 20 + [False] * 30)
    out = yoneticilab.shuffle_within_day(hit, dates, 1)
    assert out[:50].sum() == 5 and out[50:].sum() == 20 and (out != hit).any()


def test_eksik_tekrarla_karar_verilmez():
    with pytest.raises(SystemExit):
        yoneticilab.finish({0: {}, 1: {}}, 400)


def test_yeni_klasordeki_dosya_bulunur_eksik_donem_durdurur(monkeypatch, tmp_path):
    from types import SimpleNamespace
    monkeypatch.setattr(insiders, "ZIP_DIR", tmp_path)
    monkeypatch.setattr(insiders, "PAUSE_SEC", 0)
    asked = []

    def get(url, **_):
        asked.append(url)
        return SimpleNamespace(status_code=200 if "datastandards" in url else 404, content=b"zip", raise_for_status=lambda: None)

    monkeypatch.setattr(insiders.requests, "get", get)
    assert insiders.download(2026, 2, {}) == b"zip" and len(asked) == 2
    monkeypatch.setattr(insiders, "download", lambda *a: None)
    monkeypatch.setattr(insiders, "contact", lambda: "x@y")
    monkeypatch.setattr(insiders.sys, "argv", ["insiders", "2020", "2020"])
    with pytest.raises(SystemExit, match="2020q1"):
        insiders.main()

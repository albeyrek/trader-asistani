from datetime import date

import numpy as np
import pandas as pd

from scanner import financials as fin


def _raw(rows):
    base = {"symbol": "AAA", "group": "XI_29", "op_profit": np.nan, "assets": 200.0, "equity": 100.0, "capital": 10.0}
    return pd.DataFrame([{**base, **r} for r in rows], columns=fin.COLUMNS)


def test_donemler_bitmis_ceyrekler():
    p = fin.periods(2025, date(2026, 12, 22))
    assert p[0] == (2026, 9) and p[-1] == (2025, 3) and (2026, 12) not in p


def test_servis_cevabi_satira_donusur():
    values = [{"itemCode": "1BL", "value1": "200", "value2": None}, {"itemCode": "3Z", "value1": "-5", "value2": "7"}]
    rows = fin.parse(values, [(2025, 3), (2024, 12)], "AAA", "XI_29")
    assert len(rows) == 1 and rows[0]["net"] == -5 and rows[0]["assets"] == 200  # varlığı olmayan dönem atlanır


def _table():
    rows = [dict(year=2023, period=3, revenue=20, net=2), dict(year=2023, period=12, revenue=100, net=10),
            dict(year=2024, period=3, revenue=30, net=3), dict(year=2024, period=12, revenue=200, net=30),
            dict(year=2025, period=3, revenue=60, net=13)]
    kap = pd.DataFrame({"published": pd.to_datetime(["2025-05-05 18:30", "2025-03-10 19:00", "2024-05-02 09:00"]),
                        "symbol": ["AAA"] * 3, "subject": ["Finansal Rapor"] * 3})
    return fin.feature_table(_raw(rows), kap)


def test_son_12_ay_ve_buyume():
    t = _table().set_index(["year", "period"])
    q = t.loc[(2025, 3)]
    assert q["ttm_revenue"] == 60 + 200 - 30 and q["ttm_net"] == 13 + 30 - 3
    assert np.isclose(q["fin_sales_g"], 230 / (30 + 100 - 20) - 1)
    assert np.isclose(q["fin_roe"], 40 / 100) and np.isclose(q["fin_debt"], 0.5)
    assert np.isclose(q["fin_profit_g"], (40 - 11) / 100)


def test_yayin_gunu_kap_yoksa_gecikme():
    t = _table().set_index(["year", "period"])
    assert t.loc[(2025, 3), "published"] == pd.Timestamp("2025-05-05") and t.loc[(2025, 3), "pub_source"] == "kap"
    assert t.loc[(2024, 12), "published"] == pd.Timestamp("2025-03-10")
    # KAP kaydı yoksa yasal süreye göre güvenli gecikme
    alone = fin.feature_table(_raw([dict(year=2024, period=12, revenue=1, net=1)]), None).iloc[0]
    assert alone["pub_source"] == "gecikme" and alone["published"] == pd.Timestamp("2024-12-31") + pd.Timedelta(days=105)


def test_rapor_yayinlanmadan_gorunmez():
    d = pd.DataFrame({"yf_symbol": ["AAA.IS"] * 3 + ["ZZZ.IS"], "close": 4.0,
                      "date": pd.to_datetime(["2025-05-05", "2025-05-06", "2026-06-01", "2025-05-06"])})
    out = fin.attach(d, _table())
    assert np.isclose(out.loc[0, "fin_roe"], 0.30)  # yayın günü: hâlâ önceki (2024 yıl sonu) rapor
    assert np.isclose(out.loc[1, "fin_roe"], 0.40)  # ertesi gün yeni rapor
    assert np.isnan(out.loc[2, "fin_roe"])  # rapor çok eski
    assert np.isnan(out.loc[3, "fin_roe"])  # verisi olmayan hisse
    assert np.isclose(out.loc[1, "fin_ey"], 40 / (4.0 * 10.0))
    assert list(out["yf_symbol"]) == list(d["yf_symbol"])  # satır sırası korunur

import numpy as np

from scanner import assistant_track, paper, trials


def test_beklenti_dagilimi():
    rs = [-1.0, -1.0, -1.0, 2.0] * 20  # %25 kazanç, 3'lü kayıp serisi
    e = paper.expectation(rs)
    assert e["win_rate"] == 25.0 and e["streak_max"] == 3 and e["avg_win_r"] == 2.0 and e["avg_loss_r"] == -1.0
    assert e["negative_windows_pct"] == 100.0  # her 20 işlemde 5 kazanç (+10R) ve 15 kayıp (-15R): toplam -5R
    assert paper.expectation(rs[:30]) is None  # az işlemde dağılım verilmez


def test_sikisma_izleme_ayrimi():
    closed = [{"r": 1.0, "squeeze": True}, {"r": -1.0, "squeeze": True}, {"r": 0.5, "squeeze": False}, {"r": 2.0}]
    out = assistant_track._squeeze_split(closed)
    assert out == {"flagged": 2, "flagged_avg_r": 0.0, "other": 1, "other_avg_r": 0.5}
    assert assistant_track._squeeze_split([{"r": 1.0}]) is None


def test_deney_sayaci_calisir():
    out = trials.collect()
    assert out["experiments"] >= 1 and out["variants"] >= out["experiments"]
    assert np.isfinite(out["variants"])

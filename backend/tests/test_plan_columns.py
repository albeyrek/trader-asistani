import numpy as np
import pandas as pd

from scanner import views


def test_filtre_yuzdeleri():
    df = pd.DataFrame({"close": [100.0, 50.0], "stop": [95.0, 45.0], "resistance": [115.0, np.nan], "high_52w": [120.0, 50.0]})
    out = views.plan_columns(df)
    assert out["stop_pct"].tolist() == [5.0, 10.0]
    assert out["target_pct"].iloc[0] == 15.0 and np.isnan(out["target_pct"].iloc[1])  # direnç yoksa hedef boş
    assert out["from_high_pct"].tolist() == [-16.67, 0.0]
    # R/R = hedef % / stop %  (3'ten büyük olanlar filtrelenebilsin)
    assert abs(out["target_pct"].iloc[0] / out["stop_pct"].iloc[0] - 3.0) < 1e-9


def test_liste_alanlari_var():
    for f in ("risk_reward", "adx", "stop_pct", "target_pct", "from_high_pct"):
        assert f in views.LIST_FIELDS

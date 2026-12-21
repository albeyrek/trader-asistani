import numpy as np
import pandas as pd
import pytest

from scanner import research

pytest.importorskip("lightgbm")


def test_lambdarank_gunlere_gore_siralamayi_ogrenir():
    rng = np.random.default_rng(0)
    n = 3000
    d = pd.DataFrame({"date": np.repeat(pd.date_range("2022-01-01", periods=100), 30)[:n],
                      "f1": rng.normal(size=n), "f2": rng.normal(size=n)})
    d["y_rule"] = d["f1"] * 0.5 + rng.normal(size=n)
    d["y_rank"] = (d.groupby("date")["y_rule"].rank(pct=True, method="average") * 5).clip(upper=4.999).astype(int)
    assert "lambdarank" in research.CANDIDATES
    m = research.fit_model(research._lgbrank, d, ["f1", "f2"], "y_rank")
    ic = pd.Series(m.predict(d[["f1", "f2"]])).corr(d["y_rule"], method="spearman")
    assert ic > 0.3  # sinyal (f1) bulunur
    assert set(d["y_rank"].unique()) <= {0, 1, 2, 3, 4}

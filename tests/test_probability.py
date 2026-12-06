"""
Pruebas de la capa de probabilidades (sin datos reales).
Ejecutar desde la raíz:  python -m pytest -q
"""
import numpy as np
import pandas as pd
from scipy import stats

from models.probability import PlattCalibrator, PropDistribution, probs_from_nb, nb_params, fit_alpha


def test_probabilities_sum_to_one_and_half_lines_have_no_ties():
    mu = np.array([8.0, 20.0, 27.5])
    for line in (7.5, 8.0, 19.0, 25.5, 30.0):
        over, under, exact = probs_from_nb(mu, 0.1, line)
        assert np.allclose(over + under + exact, 1.0)
        if line % 1 == 0.5:
            assert np.all(exact == 0)
        else:
            assert np.all(exact > 0)


def test_over_probability_decreases_with_the_line():
    mu = np.full(5, 22.0)
    lines = np.array([15.5, 18.5, 21.5, 24.5, 27.5])
    over, _, _ = probs_from_nb(mu, 0.08, lines)
    assert np.all(np.diff(over) < 0)


def test_alpha_is_recovered_from_simulated_data():
    rng = np.random.default_rng(1)
    mu = rng.uniform(3, 28, 60000)
    true_alpha = 0.12
    n, p = nb_params(mu, true_alpha)
    y = stats.nbinom.rvs(n, p, random_state=2)
    assert abs(fit_alpha(mu, y) - true_alpha) < 0.01


def test_copula_recovers_correlation_and_pra_variance():
    rng = np.random.default_rng(3)
    N = 40000
    mu = pd.DataFrame({"PTS": rng.uniform(8, 28, N), "REB": rng.uniform(2, 11, N), "AST": rng.uniform(1, 9, N)})
    z = rng.multivariate_normal(np.zeros(3), [[1, .3, .4], [.3, 1, .2], [.4, .2, 1]], size=N)
    u = stats.norm.cdf(z)
    y = pd.DataFrame({s: stats.nbinom.ppf(u[:, i], *nb_params(mu[s], 0.1 + 0.02 * i)) for i, s in enumerate(["PTS", "REB", "AST"])})
    dist = PropDistribution.fit(mu, y)
    assert dist.corr[0, 2] > 0.25 and dist.corr[0, 1] > 0.15            # correlaciones positivas recuperadas
    sims = dist.simulate([20.0], [7.0], [5.0], n_sims=40000, seed=0)
    assert abs(sims["PTS"].mean() - 20) < 0.3
    assert np.allclose(sims["PRA"], sims["PTS"] + sims["REB"] + sims["AST"])
    independent_var = sum(sims[s].var() for s in ("PTS", "REB", "AST"))
    assert sims["PRA"].var() > independent_var * 1.1                    # la cópula aumenta la varianza de PRA
    over, under, exact = dist.probs_from_samples(sims["PRA"], 32.0)
    assert abs(over + under + exact - 1.0) < 1e-9


def test_platt_calibrator_fixes_overconfidence():
    rng = np.random.default_rng(4)
    true_p = rng.uniform(0.2, 0.8, 20000)
    y = (rng.random(20000) < true_p).astype(int)
    overconfident = np.clip(0.5 + 1.8 * (true_p - 0.5), 0.01, 0.99)
    cal = PlattCalibrator().fit(overconfident, y).predict(overconfident)
    assert np.mean((cal - y) ** 2) < np.mean((overconfident - y) ** 2)

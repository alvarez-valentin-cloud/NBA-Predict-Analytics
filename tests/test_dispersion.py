"""
Pruebas de la dispersión dependiente del nivel (alpha por tramos de la media proyectada).
Datos simulados, sin datos reales. Ejecutar desde la raíz:  python -m pytest -q
"""
import numpy as np
import pandas as pd
from scipy import stats

from models.evaluation.metrics import evaluate_prop_calibration
from models.probability import (PIT_GRID, STATS, PropDistribution, alpha_from_curve, fit_alpha_curve,
                                fit_alpha_mle, nb_params)


def true_alpha(mu):
    """Dispersión que baja con el nivel, como en los datos reales (rotación más volátil que estrellas)."""
    return 0.8 / np.asarray(mu) + 0.05


def simulate(n=60000, seed=0):
    rng = np.random.default_rng(seed)
    mu = pd.DataFrame({"PTS": rng.uniform(3, 30, n), "REB": rng.uniform(1, 11, n), "AST": rng.uniform(0.5, 9, n)})
    y = pd.DataFrame({s: stats.nbinom.rvs(*nb_params(mu[s], true_alpha(mu[s])), random_state=seed + i + 1)
                      for i, s in enumerate(STATS)})
    return mu, y


def test_mle_alpha_recovers_constant_dispersion():
    rng = np.random.default_rng(1)
    mu = rng.uniform(3, 28, 40000)
    y = stats.nbinom.rvs(*nb_params(mu, 0.12), random_state=2)
    assert abs(fit_alpha_mle(mu, y) - 0.12) < 0.01


def test_curve_follows_level_dependent_dispersion():
    mu, y = simulate()
    curve = fit_alpha_curve(mu["PTS"], y["PTS"], n_bins=8, min_bin=500)
    assert curve is not None and len(curve["centers"]) == 8
    assert np.all(np.diff(curve["centers"]) > 0)
    assert curve["alphas"][0] > 2 * curve["alphas"][-1]                  # más dispersión en medias bajas
    est = alpha_from_curve(curve, curve["centers"])
    assert np.allclose(est, true_alpha(curve["centers"]), rtol=0.2)


def test_curve_is_constant_outside_fitted_range():
    curve = {"centers": [5.0, 10.0, 20.0], "alphas": [0.4, 0.2, 0.1]}
    a = alpha_from_curve(curve, [0.5, 5.0, 20.0, 60.0])
    assert np.allclose(a, [0.4, 0.4, 0.1, 0.1])


def test_too_few_rows_falls_back_to_global_alpha():
    mu, y = simulate(n=800)
    dist = PropDistribution.fit(mu, y, min_bin=500)
    assert dist.curves == {}
    assert np.allclose(dist.alpha("PTS", [5.0, 25.0]), dist.alphas["PTS"])


def test_level_alpha_fixes_coverage_by_level():
    mu, y = simulate()
    mu_te, y_te = simulate(n=30000, seed=10)
    by_level = evaluate_prop_calibration(PropDistribution.fit(mu, y), mu_te, y_te, pra_rows=1500, pra_sims=1000)
    global_ = evaluate_prop_calibration(PropDistribution.fit(mu, y, by_level=False), mu_te, y_te,
                                        pra_rows=1500, pra_sims=1000)
    for s in ("PTS", "REB", "AST", "PRA"):
        r = by_level[s]
        assert abs(r["coverage_80_pit"] - 0.80) < 0.02
        assert abs(r["coverage_80"] - r["coverage_80_nominal"]) < 0.03     # observada ≈ esperada del intervalo
        if s != "PRA":                    # PRA usa 1500 filas (300 por quintil): demasiado ruido para esto
            groups = [g["coverage_80_pit"] for g in r["coverage_80_pit_by_level"]]
            assert max(groups) - min(groups) < 0.06                          # pareja entre niveles
        assert r["brier"] <= global_[s]["brier"] + 1e-3
    g = [x["coverage_80_pit"] for x in global_["PTS"]["coverage_80_pit_by_level"]]
    assert g[0] < 0.77 and g[-1] - g[0] > 0.07                               # la alpha única falla por nivel


def test_discrete_interval_nominal_coverage_exceeds_80_for_small_means():
    dist = PropDistribution({"PTS": 0.1, "REB": 0.1, "AST": 0.1}, np.eye(3))
    mu = np.array([1.0, 2.0])
    n, p = dist._nb("AST", mu)
    lo, hi = dist.quantile("AST", mu, 0.1), dist.quantile("AST", mu, 0.9)
    nominal = stats.nbinom.cdf(hi, n, p) - stats.nbinom.cdf(lo - 1, n, p)
    assert np.all(nominal > 0.85)                     # por eso coverage_80 no debe compararse con 0.80


def test_old_pickles_without_curves_still_work():
    dist = PropDistribution({"PTS": 0.15, "REB": 0.08, "AST": 0.08}, np.eye(3))
    del dist.curves                                   # simula un objeto guardado antes del cambio
    over, under, exact = dist.probs("PTS", [20.0, 10.0], 15.5)
    assert np.allclose(over + under + exact, 1.0)
    sims = dist.simulate([20.0], [6.0], [4.0], n_sims=2000, seed=0)
    assert sims["PRA"].shape == (1, 2000)


def test_pit_map_is_near_identity_when_nb_is_correct():
    mu, y = simulate()
    dist = PropDistribution.fit(mu, y)
    for s in STATS:
        g = np.asarray(dist.pit_maps[s])
        assert np.all(np.diff(g) > 0) and g[0] == 0 and g[-1] == 1
        assert np.max(np.abs(g - PIT_GRID)) < 0.02


def test_pit_map_fixes_shape_misspecification():
    """Datos menos asimétricos que la NB (normal discretizada): la NB sola descalibra P(superar)."""
    rng = np.random.default_rng(7)
    n = 60000
    mu = pd.DataFrame({"PTS": rng.uniform(5, 30, n), "REB": rng.uniform(2, 10, n), "AST": rng.uniform(1, 8, n)})
    y = pd.DataFrame({s: np.clip(np.round(rng.normal(mu[s], 0.45 * mu[s])), 0, None) for s in STATS})
    mu_te = mu.sample(20000, random_state=1).reset_index(drop=True)
    y_te = pd.DataFrame({s: np.clip(np.round(rng.normal(mu_te[s], 0.45 * mu_te[s])), 0, None) for s in STATS})
    raw = evaluate_prop_calibration(PropDistribution.fit(mu, y, recalibrate=False), mu_te, y_te, pra_rows=500,
                                    pra_sims=500)
    cal = evaluate_prop_calibration(PropDistribution.fit(mu, y), mu_te, y_te, pra_rows=500, pra_sims=500)
    assert cal["PTS"]["ece"] < raw["PTS"]["ece"] / 2
    assert abs(cal["PTS"]["coverage_80_pit"] - 0.80) < 0.015


def test_recalibrated_probs_quantiles_and_simulation_agree():
    rng = np.random.default_rng(8)
    n = 40000
    mu = pd.DataFrame({"PTS": rng.uniform(5, 30, n), "REB": rng.uniform(2, 10, n), "AST": rng.uniform(1, 8, n)})
    y = pd.DataFrame({s: np.clip(np.round(rng.normal(mu[s], 0.45 * mu[s])), 0, None) for s in STATS})
    dist = PropDistribution.fit(mu, y)
    m = np.array([6.0, 15.0, 27.0])
    for line in (10.0, 14.5, 27.0):                                   # enteras (con empate) y X.5
        over, under, exact = dist.probs("PTS", m, line)
        assert np.allclose(over + under + exact, 1.0) and np.all(exact >= 0)
        assert (exact > 0).all() == float(line).is_integer()
    q50 = dist.quantile("PTS", m, 0.5)
    assert np.all(dist.cdf("PTS", m, q50) >= 0.5) and np.all(dist.cdf("PTS", m, q50 - 1) < 0.5)
    sims = dist.simulate(m, [3.0, 5.0, 8.0], [1.0, 3.0, 6.0], n_sims=30000, seed=2)
    over_mc, _, _ = dist.probs_from_samples(sims["PTS"], 14.5)
    assert np.allclose(over_mc, dist.probs("PTS", m, 14.5)[0], atol=0.015)


def test_probabilities_with_level_alpha_are_consistent():
    mu, y = simulate()
    dist = PropDistribution.fit(mu, y)
    m = np.array([4.0, 12.0, 28.0])
    for line in (9.5, 12.0, 25.5):
        over, under, exact = dist.probs("PTS", m, line)
        assert np.allclose(over + under + exact, 1.0)
    sims = dist.simulate(m, [3.0, 5.0, 8.0], [1.0, 3.0, 6.0], n_sims=20000, seed=1)
    over_mc, _, _ = dist.probs_from_samples(sims["PTS"], 12.5)
    over_exact, _, _ = dist.probs("PTS", m, 12.5)
    assert np.allclose(over_mc, over_exact, atol=0.015)

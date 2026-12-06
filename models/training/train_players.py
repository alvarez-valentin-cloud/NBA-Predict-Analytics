"""
models/training/train_players.py
Entrena y evalúa los modelos de JUGADORES: un regresor independiente para puntos, rebotes y
asistencias (PRA = suma) y la distribución predictiva que permite calcular probabilidades.

Protocolo (sin leakage temporal):
  1. Ajuste en TRAIN -> se elige el mejor algoritmo por RMSE en VAL (la media es lo que
     alimenta a la Binomial Negativa). Los residuos de VAL calibran la distribución.
  2. Se reajusta con TRAIN+VAL y se evalúa UNA vez en TEST (métricas oficiales).
  3. Modelo de producción: se reajusta con todos los datos con resultado conocido.

Uso:
    python -m models.training.train_players --quick     # prueba rápida (pocos minutos)
    python -m models.training.train_players             # entrenamiento completo
    python -m models.training.train_players --tune      # + búsqueda de hiperparámetros (más lento)
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone

from models.evaluation.metrics import evaluate_prop_calibration, regression_metrics
from models.probability import STATS, PropDistribution
from models.training import common as C

MIN_MU = 0.05


def naive_pred(df: pd.DataFrame, stat: str, kind: str, fallback: float) -> np.ndarray:
    """Baselines sin ML: promedio de los últimos 10 partidos o de la temporada."""
    primary, secondary = (f"{stat}_L10", f"{stat}_SEASON") if kind == "last10" else (f"{stat}_SEASON", f"{stat}_L10")
    return df[primary].fillna(df[secondary]).fillna(fallback).to_numpy()


def run(quick: bool, tune: bool, max_rows_slow: int, pra_rows: int, pra_sims: int) -> None:
    feats = C.load_catalog()["player_model"]["features"]
    sets = C.split_frames(C.prepare_players(C.load_features("player_features")))
    tr, va, te, live = sets["train"], sets["val"], sets["test"], sets["live"]
    if quick:
        tr, max_rows_slow = C.subsample(tr, 40000), min(max_rows_slow, 15000)
    trva = pd.concat([tr, va], ignore_index=True)
    allx = pd.concat([tr, va, te, live], ignore_index=True)
    print(f"Filas -> train {len(tr)}, val {len(va)}, test {len(te)}, live {len(live)}; variables: {len(feats)}")
    print(f"Modelos lentos (RF/GBR) usan hasta {max_rows_slow} filas; HistGB usa todas.\n")

    selection, naive_val, test_stats, naive_test = {}, {}, {}, {}
    val_mu, te_mu, selected, candidates = {}, {}, {}, {}

    for stat in STATS:
        target = f"Y_{stat}"
        hgb_params = None
        if tune:
            with C.timer(f"{stat}: búsqueda de hiperparámetros (CV temporal)"):
                hgb_params = C.tune_hgb(tr, feats, target, fast=quick)
        cands = C.regressor_candidates(hgb_params, fast=quick)
        candidates[stat] = cands

        sel, preds = {}, {}
        for name, est in cands.items():
            fit_df = C.subsample(tr, max_rows_slow) if name in C.SLOW_MODELS else tr
            with C.timer(f"{stat}: {name} ({len(fit_df)} filas)"):
                est.fit(fit_df[feats], fit_df[target])
                pred = np.clip(est.predict(va[feats]), MIN_MU, None)
            sel[name], preds[name] = regression_metrics(va[target], pred), pred
        fallback = float(tr[target].mean())
        naive_val[stat] = {k: regression_metrics(va[target], naive_pred(va, stat, k, fallback))
                           for k in ("last10", "season")}
        selection[stat] = sel
        selected[stat] = min(sel, key=lambda n: sel[n]["rmse"])
        val_mu[stat] = preds[selected[stat]]
        print(f"   mejor para {stat} (RMSE en val): {selected[stat]}")

        with C.timer(f"{stat}: reajuste TRAIN+VAL y evaluación en TEST"):
            fit_df = C.subsample(trva, max_rows_slow) if selected[stat] in C.SLOW_MODELS else trva
            est = clone(cands[selected[stat]]).fit(fit_df[feats], fit_df[target])
            te_mu[stat] = np.clip(est.predict(te[feats]), MIN_MU, None)
        test_stats[stat] = regression_metrics(te[target], te_mu[stat])
        naive_test[stat] = {k: regression_metrics(te[target], naive_pred(te, stat, k, fallback))
                            for k in ("last10", "season")}

    # PRA = suma de las tres proyecciones
    pra_te = sum(te_mu[s] for s in STATS)
    test_stats["PRA"] = regression_metrics(te["Y_PRA"], pra_te)
    naive_test["PRA"] = {k: regression_metrics(te["Y_PRA"], sum(naive_pred(te, s, k, float(tr[f"Y_{s}"].mean()))
                                                                for s in STATS)) for k in ("last10", "season")}

    # ---------------------------------------------------------------- distribución y calibración
    # oficial: alpha por nivel + recalibración G del PIT; referencia "antes": alpha global sin G.
    # Ambas se ajustan SOLO con VAL y se evalúan en TEST.
    y_val = va[[f"Y_{s}" for s in STATS]].rename(columns={f"Y_{s}": s for s in STATS})
    y_te = te[[f"Y_{s}" for s in STATS]].rename(columns={f"Y_{s}": s for s in STATS})
    dist_val = PropDistribution.fit(pd.DataFrame(val_mu), y_val, seed=C.SEED, by_level=True)
    dist_val_global = PropDistribution.fit(pd.DataFrame(val_mu), y_val, seed=C.SEED,
                                             by_level=False, recalibrate=False)
    with C.timer("Calibración de probabilidades en TEST (nueva y original)"):
        prop_cal = evaluate_prop_calibration(dist_val, pd.DataFrame(te_mu), y_te,
                                             pra_rows=pra_rows, pra_sims=pra_sims, seed=C.SEED)
        prop_cal_global = evaluate_prop_calibration(dist_val_global, pd.DataFrame(te_mu), y_te,
                                                    pra_rows=pra_rows, pra_sims=pra_sims, seed=C.SEED)

    # ---------------------------------------------------------------- 3. modelo de producción
    final_models = {}
    for stat in STATS:
        target = f"Y_{stat}"
        with C.timer(f"{stat}: modelo de producción (todos los datos con resultado)"):
            fit_df = C.subsample(allx, max_rows_slow) if selected[stat] in C.SLOW_MODELS else allx
            final_models[stat] = clone(candidates[stat][selected[stat]]).fit(fit_df[feats], fit_df[target])

    # reajusta alpha (por nivel) y correlación con residuos combinados de VAL y TEST (fuera de muestra)
    va_te = pd.concat([va, te], ignore_index=True)
    va_te_mu = {s: np.concatenate([val_mu[s], te_mu[s]]) for s in STATS}
    dist_final = PropDistribution.fit(
        pd.DataFrame(va_te_mu),
        va_te[[f"Y_{s}" for s in STATS]].rename(columns={f"Y_{s}": s for s in STATS}),
        seed=C.SEED,
    )

    C.SAVED_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "models": final_models,
        "dist": dist_final,
        "selected": selected,
        "features": feats,
        "filters": {"min_prior_games": C.MIN_PRIOR_GAMES, "rotation_min_l10": C.ROTATION_MIN_L10,
                    "season_type": "Regular Season"},
        "meta": {"trained_at": datetime.now(timezone.utc).isoformat(), "sklearn": sklearn.__version__,
                 "quick": quick, "tuned": tune, "seasons_trained": sorted(allx["SEASON"].unique())},
    }
    joblib.dump(bundle, C.SAVED_DIR / "player_models.joblib", compress=3)

    metrics = {
        "selection_validation": selection,
        "naive_validation": naive_val,
        "selected": selected,
        "test_regression": test_stats,
        "naive_test": naive_test,
        "test_probability_calibration": prop_cal,
        "test_probability_calibration_global_alpha": prop_cal_global,
        "dispersion_val": dist_val.summary(),
        "dispersion_final": dist_final.summary(),
        "alphas_final": dist_final.alphas,
        "corr_final": dist_final.corr.tolist(),
        "trained_at": bundle["meta"]["trained_at"],
        "sklearn": sklearn.__version__,
    }
    (C.SAVED_DIR / "metrics_players.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    pd.DataFrame({
        "GAME_ID": te["GAME_ID"], "GAME_DATE": te["GAME_DATE"], "PLAYER_ID": te["PLAYER_ID"],
        "PLAYER_NAME": te["PLAYER_NAME"], "TEAM_ID": te["TEAM_ID"], "OPP_TEAM_ID": te["OPP_TEAM_ID"],
        "PTS": te["Y_PTS"], "PTS_PRED": te_mu["PTS"],
        "REB": te["Y_REB"], "REB_PRED": te_mu["REB"],
        "AST": te["Y_AST"], "AST_PRED": te_mu["AST"],
        "PRA": te["Y_PRA"], "PRA_PRED": pra_te,
    }).to_parquet(C.SAVED_DIR / "test_predictions_players.parquet", index=False)
    # predicciones de VAL (modelo entrenado solo con TRAIN): permiten reajustar la dispersión sin reentrenar
    pd.DataFrame({"GAME_ID": va["GAME_ID"], "GAME_DATE": va["GAME_DATE"], "PLAYER_ID": va["PLAYER_ID"],
                  **{s: va[f"Y_{s}"] for s in STATS}, **{f"{s}_PRED": val_mu[s] for s in STATS}}
                 ).to_parquet(C.SAVED_DIR / "val_predictions_players.parquet", index=False)

    print("\n=== RESULTADOS EN TEST (regresión) ===")
    for k in (*STATS, "PRA"):
        m = test_stats[k]
        b10 = naive_test[k]["last10"]["rmse"]
        print(f"  {k:4s} -> MAE {m['mae']:.2f} | RMSE {m['rmse']:.2f} (L10 RMSE {b10:.2f}) | R2 {m['r2']:.3f}")
    print("\n=== DISPERSIÓN (alpha de la Binomial Negativa, modelo final) ===")
    for k in STATS:
        cv = dist_final.curves.get(k)
        tramos = (" | por nivel: " + ", ".join(f"mu {c:.1f}->{a:.3f}" for c, a in zip(cv["centers"], cv["alphas"]))
                  if cv else " | sin curva por nivel")
        print(f"  {k:4s} -> alpha global {dist_final.alphas[k]:.3f}{tramos}")
    print("\n=== CALIBRACIÓN DE PROBABILIDADES EN TEST (líneas X.5) ===")
    print("  cobertura 80%: observada vs esperada del intervalo discreto; PIT debe ser ~0.80")
    for label, pcs in (("alpha por nivel + recalibración G", prop_cal),
                         ("alpha global, sin G (antes)", prop_cal_global)):
        print(f"  [{label}]")
        for k in (*STATS, "PRA"):
            pc = pcs[k]
            by = " ".join(f"{g['coverage_80_pit']:.2f}" for g in pc["coverage_80_pit_by_level"])
            print(f"    {k:4s} -> Brier {pc['brier']:.4f} (clim {pc['brier_climatology']:.4f}) | "
                  f"ECE {pc['ece']:.4f} | cob {pc['coverage_80']:.3f} vs {pc['coverage_80_nominal']:.3f} | "
                  f"PIT {pc['coverage_80_pit']:.3f} (quintiles: {by})")
    print("\nGuardado en models/saved/: player_models.joblib, metrics_players.json, "
          "test_predictions_players.parquet, val_predictions_players.parquet")


def main() -> None:
    parser = argparse.ArgumentParser(description="Entrenamiento de modelos de jugadores")
    parser.add_argument("--quick", action="store_true", help="Muestra reducida para prueba rápida")
    parser.add_argument("--tune", action="store_true", help="Búsqueda de hiperparámetros HistGB")
    parser.add_argument("--max-rows-slow", type=int, default=50000, help="Máximo de filas para RF/GBR")
    parser.add_argument("--pra-rows", type=int, default=2000, help="Filas evaluadas en Monte Carlo PRA")
    parser.add_argument("--pra-sims", type=int, default=1500, help="Simulaciones Monte Carlo por fila")
    args = parser.parse_args()
    run(args.quick, args.tune, args.max_rows_slow, args.pra_rows, args.pra_sims)


if __name__ == "__main__":
    main()

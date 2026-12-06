"""
models/training/train_games.py
Entrena y evalúa los modelos de PARTIDOS: probabilidad de victoria local (calibrada),
margen de puntos y total de puntos (de ellos salen los marcadores de ambos equipos).

Protocolo (sin leakage temporal):
  1. Ajuste en TRAIN -> se elige el mejor algoritmo en VAL (por Brier / RMSE).
  2. Se reajusta con TRAIN+VAL y se evalúa UNA vez en TEST (métricas oficiales).
  3. Modelo de producción: se reajusta con todos los datos con resultado conocido.

Uso:   python -m models.training.train_games
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
from scipy import stats
from sklearn.base import clone

from models.evaluation.metrics import calibration_table, classification_metrics, regression_metrics
from models.probability import PlattCalibrator
from models.training import common as C


def margin_to_prob(margin_pred, sigma):
    return stats.norm.cdf(np.asarray(margin_pred) / sigma)


def run() -> None:
    feats = C.load_catalog()["game_model"]["features"]
    sets = C.split_frames(C.prepare_games(C.load_features("game_features")))
    tr, va, te, live = sets["train"], sets["val"], sets["test"], sets["live"]
    trva = pd.concat([tr, va], ignore_index=True)
    allx = pd.concat([tr, va, te, live], ignore_index=True)
    print(f"Filas -> train {len(tr)}, val {len(va)}, test {len(te)}, live {len(live)}; variables: {len(feats)}")

    # ---------------------------------------------------------------- 1. selección en validación
    reg_val, reg_pred_val, reg_best = {}, {}, {}
    for target in ("MARGIN", "TOTAL"):
        reg_val[target], reg_pred_val[target] = {}, {}
        for name, est in C.game_regressor_candidates().items():
            with C.timer(f"{target}: {name}"):
                est.fit(tr[feats], tr[target])
                pred = est.predict(va[feats])
            reg_val[target][name] = regression_metrics(va[target], pred)
            reg_pred_val[target][name] = pred
        reg_best[target] = min(reg_val[target], key=lambda n: reg_val[target][n]["rmse"])
        print(f"   mejor para {target}: {reg_best[target]}")

    sigma_val = float(np.std(va["MARGIN"].to_numpy() - reg_pred_val["MARGIN"][reg_best["MARGIN"]]))

    clf_val, clf_prob_val = {}, {}
    for name, est in C.classifier_candidates().items():
        with C.timer(f"victoria local: {name}"):
            est.fit(tr[feats], tr["HOME_WIN"])
            p = est.predict_proba(va[feats])[:, 1]
        clf_val[name], clf_prob_val[name] = classification_metrics(va["HOME_WIN"], p), p
    p_norm = margin_to_prob(reg_pred_val["MARGIN"][reg_best["MARGIN"]], sigma_val)
    clf_val["margin_normal"], clf_prob_val["margin_normal"] = classification_metrics(va["HOME_WIN"], p_norm), p_norm
    base_rate = float(tr["HOME_WIN"].mean())
    baseline_val = classification_metrics(va["HOME_WIN"], np.full(len(va), base_rate))

    best_clf = min(clf_val, key=lambda n: clf_val[n]["brier"])
    print(f"   mejor probabilidad de victoria (Brier en val): {best_clf}")

    calibrator = PlattCalibrator().fit(clf_prob_val[best_clf], va["HOME_WIN"])

    # ---------------------------------------------------------------- 2. evaluación honesta en test
    def fit_win_model(df):
        if best_clf == "margin_normal":
            return None
        return clone(C.classifier_candidates()[best_clf]).fit(df[feats], df["HOME_WIN"])

    def fit_reg(df, target):
        return clone(C.game_regressor_candidates()[reg_best[target]]).fit(df[feats], df[target])

    with C.timer("reajuste TRAIN+VAL y evaluación en TEST"):
        m_margin, m_total, m_win = fit_reg(trva, "MARGIN"), fit_reg(trva, "TOTAL"), fit_win_model(trva)
        margin_te, total_te = m_margin.predict(te[feats]), m_total.predict(te[feats])
        raw_te = margin_to_prob(margin_te, sigma_val) if m_win is None else m_win.predict_proba(te[feats])[:, 1]
        cal_te = calibrator.predict(raw_te)

    home_pts, away_pts = (total_te + margin_te) / 2, (total_te - margin_te) / 2
    test_metrics = {
        "win_calibrated": classification_metrics(te["HOME_WIN"], cal_te),
        "win_raw": classification_metrics(te["HOME_WIN"], raw_te),
        "baseline_always_home": classification_metrics(te["HOME_WIN"], np.full(len(te), base_rate)),
        "calibration_table": calibration_table(te["HOME_WIN"], cal_te),
        "margin": regression_metrics(te["MARGIN"], margin_te),
        "total": regression_metrics(te["TOTAL"], total_te),
        "home_pts": regression_metrics(te["HOME_PTS"], home_pts),
        "away_pts": regression_metrics(te["AWAY_PTS"], away_pts),
        "baseline_mean_margin": regression_metrics(te["MARGIN"], np.full(len(te), tr["MARGIN"].mean())),
        "baseline_mean_total": regression_metrics(te["TOTAL"], np.full(len(te), tr["TOTAL"].mean())),
        "n_games": int(len(te)),
    }

    # ---------------------------------------------------------------- 3. modelo de producción
    with C.timer("modelo de producción (todos los datos con resultado)"):
        final_margin, final_total, final_win = fit_reg(allx, "MARGIN"), fit_reg(allx, "TOTAL"), fit_win_model(allx)
        calibrator_final = PlattCalibrator().fit(np.concatenate([clf_prob_val[best_clf], raw_te]),
                                                 np.concatenate([va["HOME_WIN"], te["HOME_WIN"]]))
        resid = np.concatenate([va["MARGIN"].to_numpy() - reg_pred_val["MARGIN"][reg_best["MARGIN"]],
                                te["MARGIN"].to_numpy() - margin_te])
        sigma_final = float(np.std(resid))

    C.SAVED_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {"win_model": final_win, "win_source": best_clf, "calibrator": calibrator_final,
              "margin_model": final_margin, "total_model": final_total, "margin_sigma": sigma_final,
              "features": feats,
              "meta": {"trained_at": datetime.now(timezone.utc).isoformat(), "sklearn": sklearn.__version__,
                       "selected": {"win": best_clf, **reg_best}, "seasons_trained": sorted(allx["SEASON"].unique())}}
    joblib.dump(bundle, C.SAVED_DIR / "game_model.joblib", compress=3)

    metrics = {"selection_validation": {"win": clf_val, "baseline_always_home": baseline_val, **reg_val},
               "selected": bundle["meta"]["selected"], "test": test_metrics,
               "trained_at": bundle["meta"]["trained_at"], "sklearn": sklearn.__version__}
    (C.SAVED_DIR / "metrics_games.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    pd.DataFrame({"GAME_ID": te["GAME_ID"], "GAME_DATE": te["GAME_DATE"], "HOME_ABBR": te["HOME_ABBR"],
                  "AWAY_ABBR": te["AWAY_ABBR"], "HOME_WIN": te["HOME_WIN"], "P_HOME": cal_te,
                  "MARGIN": te["MARGIN"], "MARGIN_PRED": margin_te, "TOTAL": te["TOTAL"], "TOTAL_PRED": total_te,
                  "HOME_PTS": te["HOME_PTS"], "HOME_PTS_PRED": home_pts, "AWAY_PTS": te["AWAY_PTS"],
                  "AWAY_PTS_PRED": away_pts}).to_parquet(C.SAVED_DIR / "test_predictions_games.parquet", index=False)

    t = test_metrics
    print("\n=== RESULTADOS EN TEST (temporadas nunca vistas) ===")
    print(f"Victoria local  accuracy {t['win_calibrated']['accuracy']:.3f} | baseline 'siempre local' "
          f"{t['baseline_always_home']['accuracy']:.3f} | ROC-AUC {t['win_calibrated']['roc_auc']:.3f} | "
          f"Brier {t['win_calibrated']['brier']:.4f} (baseline {t['baseline_always_home']['brier']:.4f})")
    print(f"Margen  MAE {t['margin']['mae']:.2f} (baseline {t['baseline_mean_margin']['mae']:.2f}) | R2 {t['margin']['r2']:.3f}")
    print(f"Total   MAE {t['total']['mae']:.2f} (baseline {t['baseline_mean_total']['mae']:.2f}) | R2 {t['total']['r2']:.3f}")
    print(f"Puntos por equipo  MAE local {t['home_pts']['mae']:.2f} | visitante {t['away_pts']['mae']:.2f}")
    print("Guardado en models/saved/: game_model.joblib, metrics_games.json, test_predictions_games.parquet")


if __name__ == "__main__":
    argparse.ArgumentParser(description="Entrenamiento de modelos de partidos").parse_args()
    run()

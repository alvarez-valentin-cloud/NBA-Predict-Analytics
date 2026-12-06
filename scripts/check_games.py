"""
scripts/check_games.py
Revisión de sanidad de los modelos de PARTIDOS usando las predicciones de test ya guardadas.
No reentrena nada. Uso (desde la raíz del proyecto):  python -m scripts.check_games
"""
import numpy as np
import pandas as pd

PATH = "models/saved/test_predictions_games.parquet"


def season_label(date: pd.Timestamp) -> str:
    y = date.year if date.month >= 10 else date.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def main(df: pd.DataFrame | None = None) -> None:
    df = pd.read_parquet(PATH) if df is None else df.copy()
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    df["SEASON"] = df["GAME_DATE"].apply(season_label)
    df["pick_home"] = (df["P_HOME"] >= 0.5).astype(int)
    df["hit"] = (df["pick_home"] == df["HOME_WIN"]).astype(int)
    df["p_fav"] = np.maximum(df["P_HOME"], 1 - df["P_HOME"])        # probabilidad del favorito del modelo

    print("\n1) Estabilidad por temporada de test (no debe haber una mucho mejor que otra)")
    g = df.groupby("SEASON").agg(partidos=("hit", "size"), accuracy=("hit", "mean"),
                                 brier=("P_HOME", lambda p: np.nan),
                                 p_local_media=("P_HOME", "mean"), local_gana=("HOME_WIN", "mean"),
                                 mae_margen=("MARGIN_PRED", lambda s: np.nan))
    for s, part in df.groupby("SEASON"):
        g.loc[s, "brier"] = np.mean((part["P_HOME"] - part["HOME_WIN"]) ** 2)
        g.loc[s, "mae_margen"] = np.mean(np.abs(part["MARGIN"] - part["MARGIN_PRED"]))
    print(g.round(3).to_string())

    print("\n2) Exactitud según la confianza del modelo (base del 'nivel de confianza' del dashboard)")
    bins = [0.5, 0.55, 0.60, 0.70, 0.80, 1.0]
    labels = ["50-55%", "55-60%", "60-70%", "70-80%", "80%+"]
    df["banda"] = pd.cut(df["p_fav"], bins=bins, labels=labels, include_lowest=True)
    t = df.groupby("banda", observed=True).agg(partidos=("hit", "size"), prob_media=("p_fav", "mean"),
                                               acierto_real=("hit", "mean"))
    print(t.round(3).to_string())

    print("\n3) Coherencia interna")
    agree = ((df["MARGIN_PRED"] > 0).astype(int) == df["pick_home"]).mean()
    print(f"   El margen proyectado y la probabilidad coinciden en el favorito en {agree:.1%} de los partidos")
    print(f"   Probabilidad local media {df['P_HOME'].mean():.3f} | el local ganó {df['HOME_WIN'].mean():.3f}")


if __name__ == "__main__":
    main()

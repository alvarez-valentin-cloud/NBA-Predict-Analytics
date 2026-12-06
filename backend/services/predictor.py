"""
Predicción a pedido para la API: carga los modelos serializados (joblib) y los datos procesados una vez, y arma
las variables con las MISMAS funciones que models/inference.py (y estas con las de etl/features.py).

Reglas:
  - Solo partidos posteriores a los datos (data_as_of): nunca se "predice" algo cuyo resultado ya está en los datos.
  - Cada petición trata el partido como "el próximo" de cada equipo con la información de hoy; el descanso sale
    del calendario (partidos jugados o programados antes de esa fecha).
  - Jugadores fuera del dominio del modelo (menos de 5 partidos previos o menos de 10 min en los últimos 10) se
    rechazan con explicación, igual que en el entrenamiento.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from models import inference as I

log = logging.getLogger("api.predictor")

STATS = ["PTS", "REB", "AST"]
ALL_STATS = STATS + ["PRA"]
CONTEXT_SUFFIXES = ["L5", "L10", "SEASON", "VS_OPP", "SAME_VENUE"]
N_SIMS = 10000
SEED = 0


class PredictionError(ValueError):
    """Petición válida en forma pero imposible de predecir (se responde 422)."""


class NotFoundError(LookupError):
    """Equipo, jugador o partido inexistente (se responde 404)."""


@dataclass
class GameSpec:
    game_id: str | None = None
    home_team_id: int | None = None
    away_team_id: int | None = None
    game_date: date | None = None


class Predictor:
    def __init__(self, game_bundle: dict, player_bundle: dict, confidence: dict, team_df: pd.DataFrame,
                 player_df: pd.DataFrame, games_hist: pd.DataFrame, schedule: pd.DataFrame | None):
        self.game_bundle, self.player_bundle, self.confidence = game_bundle, player_bundle, confidence
        self.team_df, self.player_df, self.games_hist = team_df, player_df, games_hist
        self.schedule = schedule if schedule is not None else pd.DataFrame(
            columns=["GAME_ID", "GAME_DATE", "STATUS", "SEASON", "SEASON_TYPE", "HOME_TEAM_ID", "AWAY_TEAM_ID"])
        self.as_of: pd.Timestamp = team_df["GAME_DATE"].max()
        self.season: str = team_df.loc[team_df["GAME_DATE"] == self.as_of, "SEASON"].iloc[0]
        last = team_df.sort_values("GAME_DATE").drop_duplicates("TEAM_ID", keep="last")
        self.abbr = dict(zip(last["TEAM_ID"].astype(int), last["TEAM_ABBREVIATION"]))
        self._snapshots: dict[str, pd.DataFrame] = {}
        self.dist = player_bundle["dist"]

    # ------------------------------------------------------------------------------------------ carga
    @classmethod
    def from_disk(cls, processed: Path = Path("data/processed"), saved: Path = Path("models/saved"),
                  schedule_dir: Path = Path("data/raw/schedule")) -> "Predictor":
        needed = [saved / "game_model.joblib", saved / "player_models.joblib",
                  saved / "test_predictions_games.parquet", processed / "team_games.parquet",
                  processed / "player_games.parquet", processed / "games.parquet"]
        missing = [str(p) for p in needed if not p.exists()]
        if missing:
            raise FileNotFoundError("Faltan archivos: " + ", ".join(missing))
        files = sorted(schedule_dir.glob("schedule_*.parquet"))
        schedule = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True) if files else None
        if schedule is None:
            log.warning("Sin calendario en %s: solo se aceptan partidos por equipos y fecha", schedule_dir)
        return cls(
            joblib.load(saved / "game_model.joblib"), joblib.load(saved / "player_models.joblib"),
            I.historical_confidence(pd.read_parquet(saved / "test_predictions_games.parquet")),
            pd.read_parquet(processed / "team_games.parquet"), pd.read_parquet(processed / "player_games.parquet"),
            pd.read_parquet(processed / "games.parquet"), schedule)

    def info(self) -> dict:
        return {"data_as_of": self.as_of.date(), "season": self.season,
                "games_model_trained_at": self.game_bundle["meta"]["trained_at"],
                "players_model_trained_at": self.player_bundle["meta"]["trained_at"],
                "sklearn": self.player_bundle["meta"].get("sklearn")}

    def _snapshot(self, season: str) -> pd.DataFrame:
        if season not in self._snapshots:
            self._snapshots[season] = I.team_snapshot(self.team_df, season)
        return self._snapshots[season]

    # ------------------------------------------------------------------------------------------ partidos
    def resolve_game(self, spec: GameSpec) -> pd.DataFrame:
        """Una fila con el formato de select_upcoming (GAME_ID, fecha, temporada, equipos y abreviaturas)."""
        if spec.game_id:
            row = self.schedule[self.schedule["GAME_ID"] == spec.game_id]
            if row.empty:
                raise NotFoundError(f"No existe el partido {spec.game_id} en el calendario cargado.")
            row = row.iloc[0]
            if row["STATUS"] != "scheduled":
                raise PredictionError(f"El partido {spec.game_id} ya se jugó o está en curso ({row['STATUS']}).")
            home, away = int(row["HOME_TEAM_ID"]), int(row["AWAY_TEAM_ID"])
            gdate, season, gid = pd.Timestamp(row["GAME_DATE"]), row["SEASON"], spec.game_id
        else:
            home, away, gdate = spec.home_team_id, spec.away_team_id, pd.Timestamp(spec.game_date)
            if home == away:
                raise PredictionError("El equipo local y el visitante deben ser distintos.")
            season, gid = self.season, f"CUSTOM_{home}_{away}_{gdate:%Y%m%d}"
        if gdate <= self.as_of:
            raise PredictionError(f"La fecha del partido ({gdate.date()}) debe ser posterior a los datos "
                                  f"disponibles ({self.as_of.date()}).")
        snap_teams = set(self._snapshot(season)["TEAM_ID"].astype(int))
        for t in (home, away):
            if t not in self.abbr:
                raise NotFoundError(f"No existe el equipo {t}.")
            if t not in snap_teams:
                raise PredictionError(f"El equipo {self.abbr[t]} no tiene partidos en la temporada {season}.")
        return pd.DataFrame([{"GAME_ID": gid, "GAME_DATE": gdate, "SEASON": season,
                              "SEASON_TYPE": "Regular Season", "HOME_TEAM_ID": home, "AWAY_TEAM_ID": away,
                              "HOME_ABBR": self.abbr[home], "AWAY_ABBR": self.abbr[away]}])

    def _context(self, upcoming: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        gdate = upcoming["GAME_DATE"].iloc[0]
        teams = [int(upcoming["HOME_TEAM_ID"].iloc[0]), int(upcoming["AWAY_TEAM_ID"].iloc[0])]
        sc = self.schedule[(self.schedule["GAME_DATE"] < gdate) & (self.schedule["GAME_ID"] != upcoming["GAME_ID"].iloc[0])]
        known = pd.concat([
            self.team_df.loc[self.team_df["TEAM_ID"].isin(teams), ["TEAM_ID", "GAME_DATE"]],
            sc[["HOME_TEAM_ID", "GAME_DATE"]].rename(columns={"HOME_TEAM_ID": "TEAM_ID"}),
            sc[["AWAY_TEAM_ID", "GAME_DATE"]].rename(columns={"AWAY_TEAM_ID": "TEAM_ID"}),
        ])
        known = known[known["TEAM_ID"].isin(teams)]
        long = I.upcoming_long(upcoming, known)
        fteam = I.future_team_features(self._snapshot(upcoming["SEASON"].iloc[0]), long)
        return long, fteam

    def predict_game(self, spec: GameSpec) -> dict:
        upcoming = self.resolve_game(spec)
        _, fteam = self._context(upcoming)
        gf = I.future_game_features(self.games_hist, upcoming, fteam)
        row = I.predict_games(self.game_bundle, gf, self.confidence).iloc[0]
        return {
            "game_id": row["GAME_ID"] if not str(row["GAME_ID"]).startswith("CUSTOM_") else None,
            "game_date": pd.Timestamp(row["GAME_DATE"]).date(), "season": row["SEASON"],
            "home_team_id": int(row["HOME_TEAM_ID"]), "away_team_id": int(row["AWAY_TEAM_ID"]),
            "home_abbr": row["HOME_ABBR"], "away_abbr": row["AWAY_ABBR"],
            "p_home_win": float(row["P_HOME_WIN"]), "p_away_win": float(row["P_AWAY_WIN"]),
            "favorite": row["FAVORITE"], "confidence": row["CONFIDENCE"],
            "confidence_hist_accuracy": float(row["CONFIDENCE_HIST_ACCURACY"]),
            "margin_pred": float(row["MARGIN_PRED"]), "total_pred": float(row["TOTAL_PRED"]),
            "home_pts_pred": float(row["HOME_PTS_PRED"]), "away_pts_pred": float(row["AWAY_PTS_PRED"]),
            "home_days_rest": int(row["HOME_DAYS_REST"]), "away_days_rest": int(row["AWAY_DAYS_REST"]),
        }

    # ------------------------------------------------------------------------------------------ jugadores
    def _player_game(self, player_id: int, game_id: str | None, opponent_team_id: int | None,
                     is_home: bool | None, game_date: date | None) -> tuple[pd.DataFrame, pd.Series, list[str]]:
        hist = self.player_df[self.player_df["PLAYER_ID"] == player_id]
        if hist.empty:
            raise NotFoundError(f"No hay partidos del jugador {player_id} en los datos.")
        last = hist.sort_values(["GAME_DATE", "GAME_ID"]).iloc[-1]
        team = int(last["TEAM_ID"])
        if game_id:
            upcoming = self.resolve_game(GameSpec(game_id=game_id))
            if team not in (int(upcoming["HOME_TEAM_ID"].iloc[0]), int(upcoming["AWAY_TEAM_ID"].iloc[0])):
                raise PredictionError(f"{last['PLAYER_NAME']} juega en {self.abbr.get(team, team)} (su último "
                                      f"partido) y ese equipo no participa en {game_id}.")
        else:
            if opponent_team_id is None or is_home is None or game_date is None:
                raise PredictionError("Indica game_id o bien opponent_team_id, is_home y game_date.")
            home, away = (team, opponent_team_id) if is_home else (opponent_team_id, team)
            upcoming = self.resolve_game(GameSpec(home_team_id=home, away_team_id=away, game_date=game_date))

        warnings = []
        recent = (self.team_df[self.team_df["TEAM_ID"] == team].sort_values("GAME_DATE").tail(5)["GAME_ID"])
        if last["GAME_ID"] not in set(recent):
            warnings.append(f"{last['PLAYER_NAME']} no jugó ninguno de los últimos 5 partidos de su equipo "
                            f"(último: {pd.Timestamp(last['GAME_DATE']).date()}); puede estar lesionado o fuera "
                            "de la rotación. La proyección supone que juega.")
        warnings.append("No se modelan lesiones, descansos ni bajas de último minuto.")
        return upcoming, last, warnings

    def player_features(self, player_id: int, game_id: str | None = None, opponent_team_id: int | None = None,
                        is_home: bool | None = None, game_date: date | None = None):
        upcoming, last, warnings = self._player_game(player_id, game_id, opponent_team_id, is_home, game_date)
        long, fteam = self._context(upcoming)
        roster = pd.DataFrame([{"PLAYER_ID": player_id, "PLAYER_NAME": last["PLAYER_NAME"],
                                "TEAM_ID": int(last["TEAM_ID"]), "LAST_GAME_DATE": last["GAME_DATE"]}])
        pf = I.future_player_features(self.player_df, long, roster, fteam)
        filt = self.player_bundle["filters"]
        row = pf.iloc[0]
        if row["PRIOR_GAMES"] < filt["min_prior_games"] or row["MIN_L10"] < filt["rotation_min_l10"]:
            raise PredictionError(
                f"{last['PLAYER_NAME']} está fuera del dominio del modelo: necesita al menos "
                f"{filt['min_prior_games']} partidos previos y {filt['rotation_min_l10']:.0f} minutos de promedio en "
                f"los últimos 10 (tiene {int(row['PRIOR_GAMES'])} y {row['MIN_L10']:.1f}).")
        return upcoming, pf, warnings

    def _means(self, pf: pd.DataFrame) -> dict[str, float]:
        X = pf[self.player_bundle["features"]]
        return {s: float(np.clip(m.predict(X)[0], I.MIN_MU, None)) for s, m in self.player_bundle["models"].items()}

    def line_probabilities(self, stat: str, line: float, means: dict[str, float] | None = None,
                           mean: float | None = None, sims: dict | None = None) -> dict:
        """P(superar), P(por debajo) y P(igual) (solo con líneas enteras). PRA por simulación conjunta."""
        if stat == "PRA":
            if sims is None:
                sims = self.simulate(means)
            over, under, push = self.dist.probs_from_samples(sims["PRA"][0], line)
        else:
            mu = mean if mean is not None else means[stat]
            over, under, push = (float(np.asarray(v).ravel()[0]) for v in self.dist.probs(stat, mu, line))
        return {"line": float(line), "p_over": float(over), "p_under": float(under), "p_push": float(push)}

    def simulate(self, means: dict[str, float]) -> dict:
        return self.dist.simulate(means["PTS"], means["REB"], means["AST"], n_sims=N_SIMS, seed=SEED)

    def distribution(self, stat: str, means: dict[str, float] | None = None, mean: float | None = None,
                     sims: dict | None = None, coverage: float = 0.998) -> list[dict]:
        """Probabilidad de cada valor entero (para el histograma del dashboard)."""
        tail = (1 - coverage) / 2
        if stat == "PRA":
            sims = sims if sims is not None else self.simulate(means)
            s = sims["PRA"][0]
            lo, hi = np.quantile(s, [tail, 1 - tail])
            values, counts = np.unique(s[(s >= lo) & (s <= hi)], return_counts=True)
            return [{"value": int(v), "prob": float(c / len(s))} for v, c in zip(values, counts)]
        mu = mean if mean is not None else means[stat]
        lo = int(np.ravel(self.dist.quantile(stat, mu, tail))[0])
        hi = int(np.ravel(self.dist.quantile(stat, mu, 1 - tail))[0])
        k = np.arange(max(lo, 0), hi + 1)
        cdf = np.ravel(self.dist.cdf(stat, np.full(len(k), mu), k))
        prev = np.ravel(self.dist.cdf(stat, np.full(len(k), mu), k - 1))
        prev[k == 0] = 0.0
        return [{"value": int(v), "prob": float(p)} for v, p in zip(k, cdf - prev)]

    def predict_player(self, player_id: int, game_id: str | None = None, opponent_team_id: int | None = None,
                       is_home: bool | None = None, game_date: date | None = None,
                       lines: dict[str, float] | None = None) -> dict:
        upcoming, pf, warnings = self.player_features(player_id, game_id, opponent_team_id, is_home, game_date)
        means = self._means(pf)
        sims = self.simulate(means)
        # contexto para mostrar: *_SEASON = promedio simple de la temporada (no la variable mezclada del modelo)
        row = I.display_season_averages(self.player_df, pf).iloc[0]
        projections = {}
        for stat in ALL_STATS:
            if stat == "PRA":
                mu = sum(means[s] for s in STATS)
                q = {f"q{p}": float(np.quantile(sims["PRA"][0], p / 100)) for p in (10, 50, 90)}
            else:
                mu = means[stat]
                q = {f"q{p}": float(np.ravel(self.dist.quantile(stat, mu, p / 100))[0]) for p in (10, 50, 90)}
            line = (lines or {}).get(stat, float(np.floor(mu) + 0.5))
            projections[stat] = {
                "mean": mu, **q,
                **self.line_probabilities(stat, line, means=means, sims=sims),
                "context": {suf.lower(): _num(row.get(f"{stat}_{suf}")) for suf in CONTEXT_SUFFIXES},
            }
        g = upcoming.iloc[0]
        team = int(row["TEAM_ID"])
        return {
            "player_id": int(player_id), "player_name": row["PLAYER_NAME"], "team_id": team,
            "team_abbr": self.abbr.get(team), "opponent_abbr": self.abbr.get(int(row["OPP_TEAM_ID"])),
            "is_home": bool(row["IS_HOME"]), "game_id": None if g["GAME_ID"].startswith("CUSTOM_") else g["GAME_ID"],
            "game_date": g["GAME_DATE"].date(), "prior_games": int(row["PRIOR_GAMES"]),
            "minutes_context": {suf.lower(): _num(row.get(f"MIN_{suf}")) for suf in ["L5", "L10", "SEASON"]},
            "vs_opp_games": int(row.get("VS_OPP_GAMES", 0) or 0),
            "projections": projections, "warnings": warnings,
        }

    def probability(self, stat: str, line: float, player_id: int | None = None, mean: float | None = None,
                    include_distribution: bool = False, **game) -> dict:
        """Probabilidad de superar una línea: con la proyección del modelo para un jugador o con una media dada."""
        warnings, player = [], None
        if player_id is not None:
            upcoming, pf, warnings = self.player_features(player_id, **game)
            means = self._means(pf)
            player = {"player_id": int(player_id), "player_name": pf.iloc[0]["PLAYER_NAME"],
                      "game_date": upcoming["GAME_DATE"].iloc[0].date()}
            mu = sum(means.values()) if stat == "PRA" else means[stat]
        else:
            if stat == "PRA":
                raise PredictionError("Para PRA indica player_id: su distribución depende de PTS, REB y AST juntos.")
            means, mu = None, mean
        sims = self.simulate(means) if stat == "PRA" else None
        out = {"stat": stat, "mean": float(mu), "player": player, "warnings": warnings,
               **self.line_probabilities(stat, line, means=means, mean=mean if player_id is None else None,
                                         sims=sims)}
        if include_distribution:
            out["distribution"] = self.distribution(stat, means=means, mean=mean if player_id is None else None,
                                                    sims=sims)
        return out


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else f


# --------------------------------------------------------------------------------------------- recarga en caliente
def disk_fingerprint(processed: Path = Path("data/processed"), saved: Path = Path("models/saved"),
                     schedule_dir: Path = Path("data/raw/schedule")) -> tuple:
    """Fechas de modificación de lo que carga from_disk: si cambian (ETL o reentrenamiento), hay que recargar."""
    files = [saved / "game_model.joblib", saved / "player_models.joblib", saved / "test_predictions_games.parquet",
             processed / "team_games.parquet", processed / "player_games.parquet", processed / "games.parquet",
             *sorted(schedule_dir.glob("schedule_*.parquet"))]
    return tuple((str(f), f.stat().st_mtime_ns if f.exists() else None) for f in files)


class PredictorHolder:
    """
    Guarda el Predictor y lo recarga cuando cambian los archivos (revisa como máximo cada `check_every` segundos).
    Si la recarga falla, sigue sirviendo la versión anterior y deja el error visible en /health.
    """

    def __init__(self, load, fingerprint=None, check_every: float = 30.0):
        import threading
        self._load, self._fingerprint, self._every = load, fingerprint, check_every
        self._lock = threading.Lock()
        self.predictor: Predictor | None = None
        self.error: str | None = None
        self._fp = None
        self._last_check = 0.0
        self.loaded_at = None
        self._reload()

    def _reload(self) -> None:
        import time
        from datetime import datetime, timezone
        fp = self._fingerprint() if self._fingerprint else None
        try:
            self.predictor = self._load()
            self.error = None
            self.loaded_at = datetime.now(timezone.utc)
            log.info("Modelos cargados: %s", self.predictor.info())
        except Exception as exc:  # la API sigue con lo que tenía (o sin predicción) y lo informa
            self.error = str(exc)
            log.error("No se pudieron cargar los modelos: %s", exc)
        self._fp, self._last_check = fp, time.monotonic()

    def get(self) -> Predictor | None:
        import time
        if self._fingerprint and time.monotonic() - self._last_check >= self._every:
            with self._lock:
                if time.monotonic() - self._last_check >= self._every:
                    if self._fingerprint() != self._fp:
                        log.info("Cambiaron modelos o datos en disco: recargando")
                        self._reload()
                    else:
                        self._last_check = time.monotonic()
        return self.predictor

"""Fase 10: el generador de documentación describe todas las variables (con datos sintéticos, sin data/)."""
from etl.load import run_pipeline
from scripts.build_docs import describe_feature
from tests.test_no_leakage import TODAY, make_raw


def test_every_model_feature_has_a_description():
    catalog = run_pipeline(*make_raw(), today=TODAY)["catalog"]
    for key in ("game_model", "player_model"):
        for f in catalog[key]["features"]:
            d = describe_feature(f)
            assert d and d != f and not d.endswith(f), f"{f} sin descripción"

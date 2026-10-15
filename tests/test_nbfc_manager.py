from src.app.nbfc_manager import parse_recommended_config


def test_parse_recommended_config():
    assert parse_recommended_config("GPD Win Mini_s\nGPD Win Max 2\n") == "GPD Win Mini_s"
    assert parse_recommended_config("[Info] scanning\nGPD Win Mini_s\n") == "GPD Win Mini_s"
    assert parse_recommended_config("ERROR: No recommended config found\n") is None
    assert parse_recommended_config("") is None

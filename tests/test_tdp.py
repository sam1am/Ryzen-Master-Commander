import pytest

from src.app.tdp import TdpError, normalize_profile, ryzenadj_args


def test_stapm_defaults_to_slow_limit():
    p = normalize_profile({"fast-limit": 20, "slow-limit": 15})
    assert p["stapm-limit"] == 15


def test_power_limits_converted_to_milliwatts():
    p = normalize_profile({"fast-limit": 20, "slow-limit": 15, "stapm-limit": 12})
    assert ryzenadj_args(p) == [
        "--stapm-limit=12000",
        "--slow-limit=15000",
        "--fast-limit=20000",
    ]


def test_slow_time_passed_in_seconds_not_milliseconds():
    p = normalize_profile({"fast-limit": 20, "slow-limit": 15, "slow-time": 60})
    assert "--slow-time=60" in ryzenadj_args(p)


def test_temperatures_passed_through():
    p = normalize_profile(
        {"fast-limit": 20, "slow-limit": 15, "tctl-temp": 90, "apu-skin-temp": 45}
    )
    args = ryzenadj_args(p)
    assert "--tctl-temp=90" in args
    assert "--apu-skin-temp=45" in args


def test_zero_advanced_values_mean_unset():
    p = normalize_profile(
        {"fast-limit": 20, "slow-limit": 15, "slow-time": 0, "tctl-temp": 0}
    )
    assert "slow-time" not in p and "tctl-temp" not in p


@pytest.mark.parametrize(
    "profile",
    [
        {"fast-limit": 250, "slow-limit": 15},  # typo'd 25 W
        {"fast-limit": 20, "slow-limit": 1},
        {"fast-limit": 10, "slow-limit": 15},  # boost below sustained
        {"fast-limit": 20, "slow-limit": 15, "stapm-limit": 25},
        {"fast-limit": 20, "slow-limit": 15, "tctl-temp": 110},
        {"fast-limit": 20, "slow-limit": 15, "apu-skin-temp": 90},
        {"fast-limit": 20, "slow-limit": 15, "slow-time": 60000},
        {"fast-limit": "20", "slow-limit": 15},
        {"fast-limit": 20.5, "slow-limit": 15},
        {"fast-limit": True, "slow-limit": 15},
        {"slow-limit": 15},
        {"fast-limit": 20, "slow-limit": 15, "power-profile": "turbo"},
        {"fast-limit": 20, "slow-limit": 15, "max-performance": True, "power-saving": True},
    ],
)
def test_invalid_profiles_rejected(profile):
    with pytest.raises(TdpError):
        normalize_profile(profile)


def test_max_power_is_configurable_but_hard_capped():
    assert normalize_profile({"fast-limit": 54, "slow-limit": 45}, max_power_w=54)
    with pytest.raises(TdpError):
        normalize_profile({"fast-limit": 70, "slow-limit": 45}, max_power_w=100)


def test_smu_hints():
    p = normalize_profile({"fast-limit": 20, "slow-limit": 15, "max-performance": True})
    assert ryzenadj_args(p)[-1] == "--max-performance"
    p = normalize_profile({"fast-limit": 20, "slow-limit": 15, "power-saving": True})
    assert ryzenadj_args(p)[-1] == "--power-saving"


def test_unknown_keys_dropped_and_name_kept():
    p = normalize_profile({"name": "X", "fast-limit": 20, "slow-limit": 15, "junk": 1})
    assert p == {"name": "X", "fast-limit": 20, "slow-limit": 15, "stapm-limit": 15}

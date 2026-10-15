import os

from src.app import power_profiles
from tests.helpers import write


def test_current_state_and_description(tmp_path):
    base = tmp_path / "devices/system/cpu/cpu0/cpufreq"
    write(str(base / "energy_performance_preference"), "power\n")
    write(str(base / "scaling_governor"), "powersave\n")
    write(str(tmp_path / "firmware/acpi/platform_profile"), "low-power\n")
    state = power_profiles.current_state(str(tmp_path))
    assert state == {"epp": "power", "governor": "powersave", "platform_profile": "low-power"}
    assert power_profiles.describe_state(state) == "platform: low-power, EPP: power, governor: powersave"


def test_missing_sysfs():
    state = power_profiles.current_state("/nonexistent")
    assert state == {"epp": None, "governor": None, "platform_profile": None}
    assert power_profiles.describe_state(state) == "not available"


def test_without_ppd_uses_helper(monkeypatch):
    calls = []
    monkeypatch.setattr(power_profiles, "run_helper", lambda args, parent, cb: calls.append(args))
    power_profiles.apply_power_profile("power-saver", use_ppd=False)
    assert calls == [["power-profile", "power-saver"]]


def test_ppd_unavailable_without_binary(monkeypatch):
    monkeypatch.setattr(power_profiles.shutil, "which", lambda name: None)
    assert power_profiles.ppd_available() is False

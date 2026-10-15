import os
import subprocess
import sys

import pytest

from tests.helpers import ROOT, load_script, write

helper = load_script("ryzen-master-commander-helper")
HelperError = helper.HelperError


# ---- ryzenadj ----

def test_ryzenadj_args_rebuilt_from_validated_values():
    assert helper.parse_ryzenadj_args(
        ["--stapm-limit=15000", "--fast-limit=20000", "--slow-time=60", "--power-saving"]
    ) == ["--stapm-limit=15000", "--fast-limit=20000", "--slow-time=60", "--power-saving"]


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--fast-limit=999999"],  # 1 kW
        ["--fast-limit=500"],
        ["--slow-time=60000"],
        ["--tctl-temp=120"],
        ["--fast-limit=20000", "--fast-limit=25000"],
        ["--fast-limit=10000", "--slow-limit=20000"],
        ["--max-performance", "--power-saving"],
        ["--set-coall=0x100000"],  # unsupported option
        ["--fast-limit=20000;reboot"],
        ["--fast-limit", "20000"],
        ["-b", "20000"],
        ["--fast-limit=-1"],
    ],
)
def test_ryzenadj_rejects_unsafe_args(args):
    with pytest.raises(HelperError):
        helper.parse_ryzenadj_args(args)


# ---- nbfc ----

@pytest.fixture
def nbfc_configs(tmp_path, monkeypatch):
    d = tmp_path / "configs"
    write(str(d / "GPD Win Mini_s.json"), "{}")
    monkeypatch.setattr(helper, "NBFC_CONFIG_DIRS", (str(d),))
    return d


def test_nbfc_operations(nbfc_configs):
    assert helper.nbfc_command(["start"]) == ["start"]
    assert helper.nbfc_command(["set-auto"]) == ["set", "-a"]
    assert helper.nbfc_command(["set-speed", "55"]) == ["set", "-s", "55"]
    assert helper.nbfc_command(["config-set", "GPD Win Mini_s"]) == [
        "config", "-s", "GPD Win Mini_s"
    ]
    assert helper.nbfc_command(["config-apply", "GPD Win Mini_s"])[1] == "-a"


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["stop", "now"],
        ["set-speed", "101"],
        ["set-speed", "-5"],
        ["config-set", "Missing"],
        ["config-set", "../../etc/passwd"],
        ["config-set", ".hidden"],
        ["start", "--extra"],
        ["ec-probe", "write", "0x7a", "0xff"],
    ],
)
def test_nbfc_rejects(nbfc_configs, args):
    with pytest.raises(HelperError):
        helper.nbfc_command(args)


# ---- power profile ----

def make_sysfs(root, governor="performance", prefs="performance", choices="low-power balanced performance"):
    for cpu in ("cpu0", "cpu1"):
        base = os.path.join(root, f"devices/system/cpu/{cpu}/cpufreq")
        write(f"{base}/scaling_governor", governor)
        write(f"{base}/scaling_available_governors", "performance powersave")
        write(f"{base}/energy_performance_preference", "performance")
        write(f"{base}/energy_performance_available_preferences", prefs)
    if choices is not None:
        write(os.path.join(root, "firmware/acpi/platform_profile_choices"), choices)
        write(os.path.join(root, "firmware/acpi/platform_profile"), "performance")


def test_power_saver_switches_governor_then_epp(tmp_path, monkeypatch):
    # The state seen on the dev machine: governor locks EPP to performance.
    make_sysfs(str(tmp_path))
    monkeypatch.setattr(helper, "SYSFS", str(tmp_path))
    writes = [(os.path.relpath(p, tmp_path), v) for p, v in helper.power_profile_writes("power-saver")]
    assert writes == [
        ("devices/system/cpu/cpu0/cpufreq/scaling_governor", "powersave"),
        ("devices/system/cpu/cpu0/cpufreq/energy_performance_preference", "power"),
        ("devices/system/cpu/cpu1/cpufreq/scaling_governor", "powersave"),
        ("devices/system/cpu/cpu1/cpufreq/energy_performance_preference", "power"),
        ("firmware/acpi/platform_profile", "low-power"),
    ]


def test_balanced_with_unlocked_epp_and_vendor_choices(tmp_path, monkeypatch):
    make_sysfs(
        str(tmp_path),
        governor="powersave",
        prefs="default performance balance_performance balance_power power",
        choices="quiet balanced performance",
    )
    monkeypatch.setattr(helper, "SYSFS", str(tmp_path))
    values = [v for _, v in helper.power_profile_writes("balanced")]
    assert values == ["balance_performance", "balance_performance", "balanced"]
    values = [v for _, v in helper.power_profile_writes("power-saver")]
    assert values[-1] == "quiet"


def test_power_profile_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(helper, "SYSFS", str(tmp_path))
    with pytest.raises(HelperError):
        helper.power_profile_writes("turbo")
    with pytest.raises(HelperError):
        helper.power_profile_writes("balanced")  # no controls at all


def test_power_profile_main_writes_files(tmp_path, monkeypatch):
    make_sysfs(str(tmp_path))
    monkeypatch.setattr(helper, "SYSFS", str(tmp_path))
    assert helper.main(["power-profile", "power-saver"]) == 0
    base = tmp_path / "devices/system/cpu/cpu0/cpufreq"
    assert (base / "scaling_governor").read_text() == "powersave"
    assert (base / "energy_performance_preference").read_text() == "power"
    assert (tmp_path / "firmware/acpi/platform_profile").read_text() == "low-power"


# ---- CLI ----

def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-I", os.path.join(ROOT, "bin", "ryzen-master-commander-helper"), *args],
        capture_output=True,
        text=True,
    )


def test_cli_dry_run_prints_command(monkeypatch):
    result = run_cli("--dry-run", "ryzenadj", "--fast-limit=20000", "--slow-time=60")
    if "not found" in result.stderr:
        pytest.skip("ryzenadj not installed")
    assert result.returncode == 0
    assert result.stdout.strip().endswith("ryzenadj --fast-limit=20000 --slow-time=60")


def test_cli_rejects_with_exit_code_2():
    result = run_cli("--dry-run", "ryzenadj", "--fast-limit=999999")
    assert result.returncode == 2
    assert "outside allowed range" in result.stderr
    assert run_cli("rm", "-rf", "/").returncode == 2


def test_helper_declares_api_marker():
    from src.app.privileged import HELPER_API_MARKER
    with open(os.path.join(ROOT, "bin", "ryzen-master-commander-helper")) as f:
        assert HELPER_API_MARKER in f.read()


def test_cli_reexecs_isolated_without_dash_i(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(tmp_path))
    write(str(tmp_path / "re.py"), "raise SystemExit('shadowed stdlib imported')\n")
    result = subprocess.run(
        [sys.executable, os.path.join(ROOT, "bin", "ryzen-master-commander-helper"),
         "--dry-run", "ryzenadj", "--fast-limit=999999"],
        capture_output=True, text=True, env=env,
    )
    assert result.returncode == 2
    assert "outside allowed range" in result.stderr

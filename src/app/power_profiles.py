"""The OS power-profile layer: EPP hint, governor and ACPI platform profile.

ryzenadj limits only cap power. How eagerly cores ramp up within those caps
(the biggest factor for battery life at light load) is set by the
amd-pstate EPP hint, and the firmware's own tuning by the ACPI platform
profile. When power-profiles-daemon is running it owns both, so we ask it
to switch; otherwise the privileged helper writes sysfs directly.

Changing the platform profile often makes firmware reset the ryzenadj
limits, so callers should re-apply limits after this completes.
"""

import os
import shutil
import subprocess

from PyQt6.QtCore import QProcess

from src.app.privileged import run_helper

LABELS = {
    "power-saver": "Power Saver",
    "balanced": "Balanced",
    "performance": "Performance",
}


def ppd_available():
    """True if power-profiles-daemon is installed and answering."""
    if not shutil.which("powerprofilesctl"):
        return False
    try:
        result = subprocess.run(
            ["powerprofilesctl", "get"], capture_output=True, text=True, timeout=3
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def current_state(sysfs="/sys"):
    """Read the current EPP, governor and platform profile (None if absent)."""
    cpufreq = os.path.join(sysfs, "devices/system/cpu/cpu0/cpufreq")
    return {
        "epp": _read(os.path.join(cpufreq, "energy_performance_preference")),
        "governor": _read(os.path.join(cpufreq, "scaling_governor")),
        "platform_profile": _read(os.path.join(sysfs, "firmware/acpi/platform_profile")),
    }


def describe_state(state):
    parts = []
    if state.get("platform_profile"):
        parts.append(f"platform: {state['platform_profile']}")
    if state.get("epp"):
        parts.append(f"EPP: {state['epp']}")
    if state.get("governor"):
        parts.append(f"governor: {state['governor']}")
    return ", ".join(parts) or "not available"


def apply_power_profile(name, parent=None, callback=None, use_ppd=None):
    """Switch the OS power profile; callback(ok, message) when done."""
    if name not in LABELS:
        raise ValueError(f"unknown power profile {name!r}")
    if use_ppd is None:
        use_ppd = ppd_available()
    if not use_ppd:
        return run_helper(["power-profile", name], parent, callback)

    process = QProcess(parent)

    def on_finished(exit_code, exit_status):
        ok = exit_code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        message = process.readAllStandardError().data().decode("utf-8", "ignore").strip()
        if not ok:
            print(f"powerprofilesctl set {name} failed: {message}")
        if callback:
            callback(ok, message)
        process.deleteLater()

    process.finished.connect(on_finished)
    process.start("powerprofilesctl", ["set", name])
    return process

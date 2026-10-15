"""Read CPU temperature and APU power from hwmon, and parse nbfc status.

Reading sysfs directly is instant and works whether or not the nbfc
service is running; only the fan speed has to come from nbfc.
"""

import glob
import os
import re


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def find_hwmon(name, sysfs="/sys"):
    for hwmon in sorted(glob.glob(os.path.join(sysfs, "class/hwmon/hwmon*"))):
        if _read(os.path.join(hwmon, "name")) == name:
            return hwmon
    return None


def read_cpu_temp(sysfs="/sys"):
    """CPU Tctl in °C from k10temp, or None."""
    hwmon = find_hwmon("k10temp", sysfs)
    if not hwmon:
        return None
    inputs = sorted(glob.glob(os.path.join(hwmon, "temp*_input")))
    for path in inputs:
        if _read(path.replace("_input", "_label")) == "Tctl":
            break
    else:
        path = inputs[0] if inputs else None
    value = _read(path) if path else None
    return int(value) / 1000 if value and value.lstrip("-").isdigit() else None


def read_apu_power(sysfs="/sys"):
    """APU package power in W from amdgpu (what `sensors` shows as PPT), or None."""
    hwmon = find_hwmon("amdgpu", sysfs)
    if not hwmon:
        return None
    for name in ("power1_input", "power1_average"):
        value = _read(os.path.join(hwmon, name))
        if value and value.isdigit():
            return int(value) / 1_000_000
    return None


def parse_nbfc_status(output):
    """Return (temperature, fan_speed, config_name) from `nbfc status -a`.

    Missing values are None.
    """

    def find(pattern, cast=float):
        match = re.search(pattern, output, re.MULTILINE)
        return cast(match.group(1).strip()) if match else None

    return (
        find(r"Temperature\s*:\s*(\d+\.?\d*)"),
        find(r"Current Fan Speed\s*:\s*(\d+\.?\d*)"),
        find(r"Selected Config Name\s*:\s*(.*?)$", str),
    )

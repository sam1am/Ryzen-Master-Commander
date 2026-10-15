"""TDP profile model: validation and translation to helper arguments.

Pure Python (no Qt) so it can be unit tested.

ryzenadj limits and what they mean:
  stapm-limit  Sustained power (W). STAPM is a long-window, skin-temperature
               aware average; effective sustained power is roughly
               min(stapm-limit, slow-limit).
  slow-limit   PPT Slow (W): power averaged over the `slow-time` window.
  fast-limit   PPT Fast (W): short-term ceiling for boost bursts.
  slow-time    Averaging window for PPT Slow, in SECONDS.
  tctl-temp    CPU temperature (°C) at which the SMU starts throttling.
  apu-skin-temp  Skin-temperature-tracking (STT) limit (°C).
  max-performance / power-saving
               Undocumented SMU hints; effect is CPU/vendor specific.

Profiles store power in watts; ryzenadj takes milliwatts.
"""

POWER_KEYS = ("stapm-limit", "slow-limit", "fast-limit")

# Bounds the GUI enforces. Power maximum is user-configurable up to
# ABSOLUTE_MAX_POWER_W (the privileged helper enforces the same hard cap).
MIN_POWER_W = 3
DEFAULT_MAX_POWER_W = 30
ABSOLUTE_MAX_POWER_W = 65
SLOW_TIME_RANGE_S = (1, 300)
TCTL_TEMP_RANGE_C = (60, 100)
APU_SKIN_TEMP_RANGE_C = (35, 70)

POWER_PROFILES = ("power-saver", "balanced", "performance")


class TdpError(ValueError):
    """Raised when a profile fails validation."""


def _as_int(profile, key):
    value = profile[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TdpError(f"{key} must be a number (got {value!r})")
    if value != int(value):
        raise TdpError(f"{key} must be a whole number (got {value!r})")
    return int(value)


def _check_range(key, value, low, high, unit):
    if not low <= value <= high:
        raise TdpError(f"{key} must be between {low} and {high} {unit} (got {value})")


def normalize_profile(profile, max_power_w=DEFAULT_MAX_POWER_W):
    """Return a validated copy of `profile` containing only known settings.

    `stapm-limit` defaults to `slow-limit` when not given, so raising the
    average limit is not silently capped by the firmware's STAPM default.
    Raises TdpError on anything out of range or inconsistent.
    """
    max_power_w = min(int(max_power_w), ABSOLUTE_MAX_POWER_W)
    for key in ("fast-limit", "slow-limit"):
        if key not in profile:
            raise TdpError(f"Profile is missing {key}")

    result = {}
    for key in POWER_KEYS:
        if key in profile:
            result[key] = _as_int(profile, key)
            _check_range(key, result[key], MIN_POWER_W, max_power_w, "W")
    result.setdefault("stapm-limit", result["slow-limit"])

    if result["fast-limit"] < result["slow-limit"]:
        raise TdpError(
            f"Boost power ({result['fast-limit']} W) must not be less than "
            f"sustained power ({result['slow-limit']} W)"
        )
    if result["stapm-limit"] > result["fast-limit"]:
        raise TdpError(
            f"STAPM limit ({result['stapm-limit']} W) must not exceed "
            f"boost power ({result['fast-limit']} W)"
        )

    for key, (low, high), unit in (
        ("slow-time", SLOW_TIME_RANGE_S, "s"),
        ("tctl-temp", TCTL_TEMP_RANGE_C, "°C"),
        ("apu-skin-temp", APU_SKIN_TEMP_RANGE_C, "°C"),
    ):
        # Older profiles used 0 to mean "not set".
        if profile.get(key) not in (None, 0):
            result[key] = _as_int(profile, key)
            _check_range(key, result[key], low, high, unit)

    max_perf = bool(profile.get("max-performance"))
    power_saving = bool(profile.get("power-saving"))
    if max_perf and power_saving:
        raise TdpError("max-performance and power-saving are mutually exclusive")
    if max_perf:
        result["max-performance"] = True
    if power_saving:
        result["power-saving"] = True

    power_profile = profile.get("power-profile")
    if power_profile not in (None, ""):
        if power_profile not in POWER_PROFILES:
            raise TdpError(
                f"power-profile must be one of {', '.join(POWER_PROFILES)} "
                f"(got {power_profile!r})"
            )
        result["power-profile"] = power_profile

    if "name" in profile:
        result["name"] = str(profile["name"])
    return result


def ryzenadj_args(profile):
    """Translate a normalized profile into ryzenadj arguments."""
    args = [f"--{key}={profile[key] * 1000}" for key in POWER_KEYS if key in profile]
    for key in ("slow-time", "tctl-temp", "apu-skin-temp"):
        if key in profile:
            args.append(f"--{key}={profile[key]}")
    if profile.get("max-performance"):
        args.append("--max-performance")
    elif profile.get("power-saving"):
        args.append("--power-saving")
    return args

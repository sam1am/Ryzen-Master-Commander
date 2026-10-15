"""Load and save TDP profiles.

Shipped profiles are read from the system data directory (or the source
tree in development). User profiles are saved to
$XDG_DATA_HOME/ryzen-master-commander/tdp_profiles, which needs no root,
and override shipped profiles of the same name.
"""

import json
import os
import re
import tempfile

from src.app.tdp import ABSOLUTE_MAX_POWER_W, normalize_profile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Source tree first so a checkout doesn't pick up stale installed copies.
SYSTEM_DIRS = (
    os.path.join(REPO_ROOT, "share/ryzen-master-commander/tdp_profiles"),
    "/usr/share/ryzen-master-commander/tdp_profiles",
)
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.()+-]{0,63}$")


def user_dir():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "ryzen-master-commander", "tdp_profiles")


def validate_name(name):
    if not NAME_RE.fullmatch(name or ""):
        raise ValueError(
            "Profile names must start with a letter or digit and may contain "
            "letters, digits, spaces and _ . ( ) + - (max 64 characters)."
        )
    return name


def _load_dir(directory, source):
    profiles = {}
    if not os.path.isdir(directory):
        return profiles
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(directory, filename)
        try:
            with open(path) as f:
                raw = json.load(f)
            raw.setdefault("name", filename[:-5])
            profile = normalize_profile(raw, ABSOLUTE_MAX_POWER_W)
        except (OSError, ValueError, AttributeError) as e:
            print(f"Skipping invalid profile {path}: {e}")
            continue
        profile["source"] = source
        profiles[profile["name"]] = profile
    return profiles


def load_profiles(system_dirs=SYSTEM_DIRS, user_directory=None):
    """Return profiles sorted by name; user profiles override shipped ones.

    Only the first existing system directory is used, so an installed copy
    and a source checkout don't produce duplicates.
    """
    profiles = {}
    for directory in system_dirs:
        if os.path.isdir(directory):
            profiles.update(_load_dir(directory, "system"))
            break
    profiles.update(_load_dir(user_directory or user_dir(), "user"))
    return [profiles[name] for name in sorted(profiles, key=str.lower)]


def save_profile(profile, user_directory=None):
    """Validate and atomically write a profile; returns the file path."""
    name = validate_name(profile.get("name"))
    data = normalize_profile(profile, ABSOLUTE_MAX_POWER_W)
    data.pop("source", None)
    directory = user_directory or user_dir()
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        path = os.path.join(directory, name + ".json")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return path


def delete_profile(name, user_directory=None):
    validate_name(name)
    os.unlink(os.path.join(user_directory or user_dir(), name + ".json"))


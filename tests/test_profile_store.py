import json
import os

import pytest

from src.app import profile_store
from tests.helpers import ROOT, write


def test_shipped_profiles_are_valid_and_named_after_files():
    directory = os.path.join(ROOT, "share/ryzen-master-commander/tdp_profiles")
    profiles = profile_store.load_profiles([directory], "/nonexistent")
    assert len(profiles) == len(os.listdir(directory)) == 3
    for p in profiles:
        assert os.path.isfile(os.path.join(directory, p["name"] + ".json"))
        assert "power-profile" in p and "stapm-limit" in p


def test_user_profiles_override_system_and_invalid_are_skipped(tmp_path):
    system, user = tmp_path / "sys", tmp_path / "user"
    write(str(system / "A.json"), json.dumps({"name": "A", "fast-limit": 20, "slow-limit": 10}))
    write(str(system / "Bad.json"), json.dumps({"name": "Bad", "fast-limit": 500, "slow-limit": 10}))
    write(str(system / "Broken.json"), "{not json")
    write(str(user / "A.json"), json.dumps({"name": "A", "fast-limit": 25, "slow-limit": 12}))
    profiles = profile_store.load_profiles([str(system)], str(user))
    assert [(p["name"], p["fast-limit"], p["source"]) for p in profiles] == [("A", 25, "user")]


def test_only_first_existing_system_dir_used(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write(str(a / "X.json"), json.dumps({"fast-limit": 20, "slow-limit": 10}))
    write(str(b / "Y.json"), json.dumps({"fast-limit": 20, "slow-limit": 10}))
    names = [p["name"] for p in profile_store.load_profiles([str(tmp_path / "none"), str(a), str(b)], "/nonexistent")]
    assert names == ["X"]  # name defaults to filename


def test_save_and_delete_roundtrip(tmp_path):
    path = profile_store.save_profile(
        {"name": "My Profile", "fast-limit": 20, "slow-limit": 15, "source": "user"}, str(tmp_path)
    )
    assert path == str(tmp_path / "My Profile.json")
    assert json.loads(open(path).read()) == {
        "name": "My Profile", "fast-limit": 20, "slow-limit": 15, "stapm-limit": 15
    }
    profile_store.delete_profile("My Profile", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", ["../../etc/x", "a/b", ".hidden", "", "x" * 65, None])
def test_bad_names_rejected(tmp_path, name):
    with pytest.raises(ValueError):
        profile_store.save_profile({"name": name, "fast-limit": 20, "slow-limit": 15}, str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_invalid_profile_not_saved(tmp_path):
    with pytest.raises(ValueError):
        profile_store.save_profile({"name": "x", "fast-limit": 5, "slow-limit": 15}, str(tmp_path))


def test_user_dir_honours_xdg(monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", "/xdg")
    assert profile_store.user_dir() == "/xdg/ryzen-master-commander/tdp_profiles"

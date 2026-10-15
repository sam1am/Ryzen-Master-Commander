import json

import pytest

from tests.helpers import load_script

installer = load_script("ryzen-master-commander-fan-config-installer")

GOOD = {"NotebookModel": "X", "FanConfigurations": [{"ReadRegister": 122, "WriteRegister": 122}]}


def test_install_writes_atomically(tmp_path, monkeypatch):
    monkeypatch.setattr(installer, "CONFIG_DIR", str(tmp_path))
    config = installer.validate("My Curve", json.dumps(GOOD))
    target = installer.install("My Curve", config)
    assert json.loads(open(target).read()) == GOOD
    assert (tmp_path / "My Curve.json").stat().st_mode & 0o777 == 0o644
    assert [p.name for p in tmp_path.iterdir()] == ["My Curve.json"]


@pytest.mark.parametrize(
    "name,config",
    [
        ("../../etc/cron.d/x", GOOD),
        (".hidden", GOOD),
        ("a/b", GOOD),
        ("ok", {"FanConfigurations": GOOD["FanConfigurations"]}),
        ("ok", {"NotebookModel": "X", "FanConfigurations": []}),
        ("ok", {"NotebookModel": "X", "FanConfigurations": [{"ReadRegister": 300, "WriteRegister": 1}]}),
        ("ok", {"NotebookModel": "X", "FanConfigurations": [{"ReadRegister": "1", "WriteRegister": 1}]}),
        ("ok", ["not", "a", "dict"]),
    ],
)
def test_rejects_bad_input(name, config):
    with pytest.raises(installer.InstallError):
        installer.validate(name, json.dumps(config))


def test_rejects_non_json():
    with pytest.raises(installer.InstallError):
        installer.validate("ok", "root:x:0:0")

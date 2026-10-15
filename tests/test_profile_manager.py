import json

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QGroupBox, QVBoxLayout

from src.app.profile_manager import SETTINGS_ACTIVE_PROFILE, ProfileManager
from tests.helpers import write


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class Recorder:
    def __init__(self):
        self.tdp = []
        self.power = []

    def apply_tdp(self, profile, callback=None, parent=None, max_power_w=None):
        self.tdp.append(dict(profile))
        if callback:
            callback(True, "")

    def apply_power(self, name, parent, callback):
        self.power.append(name)
        callback(True, "")


@pytest.fixture
def make_pm(qapp, tmp_path):
    system = tmp_path / "sys"
    write(str(system / "Quiet.json"), json.dumps(
        {"name": "Quiet", "fast-limit": 10, "slow-limit": 8, "tctl-temp": 80,
         "power-saving": True, "power-profile": "power-saver"}))
    write(str(system / "Huge.json"), json.dumps({"name": "Huge", "fast-limit": 54, "slow-limit": 45}))

    def make(settings_values=None):
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        for k, v in (settings_values or {}).items():
            settings.setValue(k, v)
        rec = Recorder()
        pm = ProfileManager(settings, rec.apply_tdp, rec.apply_power, [str(system)], str(tmp_path / "user"))
        pm.power_settle_ms = 0
        group = QGroupBox()
        QVBoxLayout(group)
        pm.create_widgets(group)
        return pm, rec

    return make


def settle(qapp):
    for _ in range(5):
        qapp.processEvents()


def test_selecting_profile_applies_power_profile_then_limits(make_pm, qapp):
    pm, rec = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    assert rec.power == ["power-saver"]
    settle(qapp)
    assert rec.tdp[-1]["fast-limit"] == 10 and rec.tdp[-1]["stapm-limit"] == 8
    assert pm.sustained_spin.value() == 8 and pm.boost_spin.value() == 10
    assert pm.optional_spins["tctl-temp"].value() == 80
    assert pm.smu_hint_combo.currentData() == "power-saving"
    assert "Applied Quiet" in pm.status_label.text()


def test_full_profile_persisted_and_restored(make_pm, qapp):
    pm, _ = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    saved = json.loads(pm.settings.value(SETTINGS_ACTIVE_PROFILE))
    assert saved["tctl-temp"] == 80 and saved["power-profile"] == "power-saver"

    pm2, rec2 = make_pm()
    assert pm2.restore_tdp_settings()
    settle(qapp)
    assert rec2.tdp[-1]["tctl-temp"] == 80
    assert pm2.profile_dropdown.currentData() == "Quiet"


def test_legacy_settings_migrated(make_pm):
    pm, rec = make_pm({"tdp/fast_limit": 20, "tdp/slow_limit": 12})
    assert pm.restore_tdp_settings()
    assert rec.tdp[-1] == {"fast-limit": 20, "slow-limit": 12, "stapm-limit": 12}


def test_basic_edit_keeps_advanced_values_and_sets_stapm(make_pm, qapp):
    pm, rec = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    settle(qapp)
    pm.sustained_spin.setValue(9)
    pm.apply_basic_settings()
    last = rec.tdp[-1]
    assert (last["slow-limit"], last["stapm-limit"], last["tctl-temp"]) == (9, 9, 80)
    assert "name" not in pm.active_profile
    assert pm.profile_dropdown.currentIndex() == 0  # custom now


def test_sustained_above_boost_carries_boost(make_pm):
    pm, _ = make_pm()
    pm.boost_spin.setValue(15)
    pm.sustained_spin.setValue(20)
    assert pm.boost_spin.value() == 20


def test_advanced_default_removes_key(make_pm, qapp):
    pm, rec = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    settle(qapp)
    spin = pm.optional_spins["tctl-temp"]
    spin.setValue(spin.minimum())
    pm.smu_hint_combo.setCurrentIndex(0)
    pm.apply_advanced_settings()
    assert "tctl-temp" not in rec.tdp[-1] and "power-saving" not in rec.tdp[-1]


def test_profile_over_max_power_rejected_with_hint(make_pm):
    pm, rec = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Huge"))
    assert rec.tdp == []
    assert "Settings" in pm.status_label.text()
    pm.set_max_power(54)
    pm.profile_dropdown.setCurrentIndex(0)
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Huge"))
    assert rec.tdp[-1]["fast-limit"] == 54
    assert pm.boost_spin.value() == 54


def test_reapply_only_limits(make_pm, qapp):
    pm, rec = make_pm()
    pm.reapply_limits("nothing active")
    assert rec.tdp == []
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    settle(qapp)
    rec.tdp.clear(); rec.power.clear()
    pm.reapply_limits("resume")
    assert len(rec.tdp) == 1 and rec.power == []


def test_save_profile_to_user_dir(make_pm, qapp, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QInputDialog
    pm, _ = make_pm()
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Mine", True))
    pm.sustained_spin.setValue(12)
    pm.boost_spin.setValue(18)
    pm.save_profile()
    saved = json.loads((tmp_path / "user" / "Mine.json").read_text())
    assert saved["slow-limit"] == 12 and saved["fast-limit"] == 18
    assert pm.profile_dropdown.currentData() == "Mine"
    assert pm.delete_profile_btn.isEnabled()


def test_power_profile_only_switched_on_change(make_pm, qapp):
    pm, rec = make_pm()
    pm.profile_dropdown.setCurrentIndex(pm.profile_dropdown.findData("Quiet"))
    settle(qapp)
    pm.sustained_spin.setValue(9)
    pm.apply_basic_settings()
    assert rec.power == ["power-saver"]
    pm.power_profile_combo.setCurrentIndex(pm.power_profile_combo.findData("performance"))
    pm.apply_basic_settings()
    assert rec.power == ["power-saver", "performance"]

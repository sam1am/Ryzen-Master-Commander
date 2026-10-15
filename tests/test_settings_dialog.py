from PyQt6.QtWidgets import QApplication

from src.app.settings_dialog import SettingsDialog
from src.app.tdp import ABSOLUTE_MAX_POWER_W


def test_settings_roundtrip():
    app = QApplication.instance() or QApplication([])
    d = SettingsDialog(None, 7, True, 45, 10)
    assert (d.get_refresh_interval(), d.get_start_minimized(), d.get_max_power(), d.get_reapply_minutes()) == (7, True, 45, 10)
    d.max_power_spin.setValue(500)
    assert d.get_max_power() == ABSOLUTE_MAX_POWER_W
    assert d.reapply_spin.specialValueText() == "Off"

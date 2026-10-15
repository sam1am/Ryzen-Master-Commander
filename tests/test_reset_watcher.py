import pytest
from PyQt6.QtWidgets import QApplication

from src.app import reset_watcher
from src.app.reset_watcher import ResetDetector, ResetWatcher, read_snapshot
from tests.helpers import write


def make_sysfs(root, ac="1", profile="balanced"):
    write(f"{root}/class/power_supply/ACAD/type", "Mains")
    write(f"{root}/class/power_supply/ACAD/online", ac)
    write(f"{root}/class/power_supply/BAT0/type", "Battery")
    write(f"{root}/class/power_supply/BAT0/online", "x")  # ignored
    write(f"{root}/firmware/acpi/platform_profile", profile)


def test_snapshot_reads_mains_only(tmp_path):
    make_sysfs(tmp_path)
    snap = read_snapshot(str(tmp_path), offset=0.0)
    assert snap == {"ac": (("ACAD", "1"),), "platform_profile": "balanced", "sleep_offset": 0.0}


def test_detects_each_event(tmp_path):
    make_sysfs(tmp_path)
    det = ResetDetector(read_snapshot(str(tmp_path), offset=10.0))
    assert det.update(read_snapshot(str(tmp_path), offset=10.5)) == []  # jitter
    assert det.update(read_snapshot(str(tmp_path), offset=400.0)) == ["resumed from suspend"]
    make_sysfs(tmp_path, ac="0")
    assert det.update(read_snapshot(str(tmp_path), offset=400.0)) == ["AC power changed"]
    make_sysfs(tmp_path, ac="0", profile="low-power")
    assert det.update(read_snapshot(str(tmp_path), offset=400.0)) == [
        "platform profile changed to low-power"
    ]


def test_sleep_offset_is_non_negative():
    assert reset_watcher.sleep_offset() >= -0.01


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_watcher_debounces_events_into_one_reapply(qapp, tmp_path, monkeypatch):
    make_sysfs(tmp_path)
    calls = []
    watcher = ResetWatcher(None, calls.append, sysfs=str(tmp_path))
    monkeypatch.setattr(watcher, "SETTLE_MS", 0)
    make_sysfs(tmp_path, ac="0", profile="low-power")
    watcher.poll()
    watcher.poll()  # no further change
    watcher._settle_timer.timeout.emit()
    assert calls == ["AC power changed, platform profile changed to low-power"]


def test_periodic_toggle(qapp, tmp_path):
    watcher = ResetWatcher(None, lambda r: None, sysfs=str(tmp_path))
    watcher.set_periodic_minutes(5)
    assert watcher._periodic_timer.isActive() and watcher._periodic_timer.interval() == 300000
    watcher.set_periodic_minutes(0)
    assert not watcher._periodic_timer.isActive()

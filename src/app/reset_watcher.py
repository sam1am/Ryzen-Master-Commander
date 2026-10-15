"""Detect events after which firmware commonly resets ryzenadj limits.

Firmware/EC code often restores its own power limits on resume from
suspend, when AC is plugged or unplugged, and when the ACPI platform
profile changes. ryzenadj cannot always read the limits back (it needs the
ryzen_smu module or /dev/mem access), so instead we watch for those events
and re-apply. An optional periodic re-apply covers devices that reset the
limits silently.
"""

import glob
import os
import time

from PyQt6.QtCore import QObject, QTimer


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def sleep_offset():
    """Seconds spent suspended since boot (BOOTTIME counts suspend, MONOTONIC doesn't)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()


def read_snapshot(sysfs="/sys", offset=None):
    ac = []
    for supply in sorted(glob.glob(os.path.join(sysfs, "class/power_supply/*"))):
        if _read(os.path.join(supply, "type")) == "Mains":
            ac.append((os.path.basename(supply), _read(os.path.join(supply, "online"))))
    return {
        "ac": tuple(ac),
        "platform_profile": _read(os.path.join(sysfs, "firmware/acpi/platform_profile")),
        "sleep_offset": sleep_offset() if offset is None else offset,
    }


class ResetDetector:
    """Compare successive snapshots and report why limits may have been reset."""

    def __init__(self, snapshot, suspend_threshold_s=2.0):
        self.last = snapshot
        self.suspend_threshold_s = suspend_threshold_s

    def update(self, snapshot):
        reasons = []
        if snapshot["sleep_offset"] - self.last["sleep_offset"] > self.suspend_threshold_s:
            reasons.append("resumed from suspend")
        if snapshot["ac"] != self.last["ac"]:
            reasons.append("AC power changed")
        if snapshot["platform_profile"] != self.last["platform_profile"]:
            reasons.append(f"platform profile changed to {snapshot['platform_profile']}")
        self.last = snapshot
        return reasons


class ResetWatcher(QObject):
    """Poll for reset events and call `reapply(reason)` after they settle."""

    POLL_MS = 2000
    # Give firmware time to finish applying its own limits first.
    SETTLE_MS = 3000

    def __init__(self, parent, reapply, sysfs="/sys"):
        super().__init__(parent)
        self._reapply = reapply
        self._sysfs = sysfs
        self._detector = ResetDetector(read_snapshot(sysfs))
        self._pending = []

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.poll)
        self._poll_timer.start(self.POLL_MS)

        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._fire)

        self._periodic_timer = QTimer(self)
        self._periodic_timer.timeout.connect(lambda: self._reapply("periodic re-apply"))

    def poll(self):
        reasons = self._detector.update(read_snapshot(self._sysfs))
        if reasons:
            self._pending.extend(reasons)
            self._settle_timer.start(self.SETTLE_MS)

    def _fire(self):
        reason = ", ".join(dict.fromkeys(self._pending))
        self._pending = []
        self._reapply(reason)

    def set_periodic_minutes(self, minutes):
        if minutes > 0:
            self._periodic_timer.start(int(minutes * 60 * 1000))
        else:
            self._periodic_timer.stop()

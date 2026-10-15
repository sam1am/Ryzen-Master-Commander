import json

from PyQt6.QtCore import QSettings, Qt, QTimer
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.app import profile_store
from src.app.power_profiles import LABELS as POWER_PROFILE_LABELS
from src.app.power_profiles import apply_power_profile
from src.app.system_utils import apply_tdp_settings
from src.app.tdp import (
    APU_SKIN_TEMP_RANGE_C,
    DEFAULT_MAX_POWER_W,
    MIN_POWER_W,
    SLOW_TIME_RANGE_S,
    TCTL_TEMP_RANGE_C,
    TdpError,
    normalize_profile,
)

SETTINGS_ACTIVE_PROFILE = "tdp/active_profile"
SETTINGS_MAX_POWER = "tdp/max_power_w"

SMU_HINTS = (
    ("None", None),
    ("Max performance", "max-performance"),
    ("Power saving", "power-saving"),
)
OPTIONAL_FIELDS = {
    # key: (range, suffix, label, tooltip)
    "slow-time": (
        SLOW_TIME_RANGE_S,
        " s",
        "Avg power window:",
        "Window over which 'Sustained' power (PPT Slow) is averaged. Within "
        "this window the CPU may run above the sustained limit, up to Boost.",
    ),
    "tctl-temp": (
        TCTL_TEMP_RANGE_C,
        " °C",
        "CPU temp limit:",
        "CPU (Tctl) temperature at which the SMU starts throttling.",
    ),
    "apu-skin-temp": (
        APU_SKIN_TEMP_RANGE_C,
        " °C",
        "APU skin temp limit:",
        "Skin-temperature-tracking (STT) limit used to keep the chassis "
        "comfortable to hold.",
    ),
}


class ProfileManager:
    """TDP controls: applies, persists and re-applies the active profile.

    `active_profile` (a normalized dict) is the single source of truth. It is
    stored in full in QSettings and re-applied on startup and whenever
    firmware may have reset the limits (see reapply_limits).
    """

    def __init__(
        self,
        settings=None,
        apply_tdp=apply_tdp_settings,
        apply_power=apply_power_profile,
        system_dirs=profile_store.SYSTEM_DIRS,
        user_directory=None,
    ):
        self.settings = settings or QSettings("MerryThieves", "RyzenMasterCommander")
        self._apply_tdp = apply_tdp
        self._apply_power = apply_power
        self._system_dirs = system_dirs
        self._user_directory = user_directory
        # Firmware reacts to platform profile changes by resetting limits;
        # wait for that before applying ours.
        self.power_settle_ms = 1500
        self.max_power_w = self.settings.value(
            SETTINGS_MAX_POWER, DEFAULT_MAX_POWER_W, type=int
        )
        self.active_profile = None
        self.parent = None
        self.profiles = self._load_profiles()

    # ---- UI ----

    def create_widgets(self, parent):
        self.parent = parent
        layout = parent.layout()

        power_row = QHBoxLayout()
        self.sustained_spin = self._power_spinbox()
        self.sustained_spin.setToolTip(
            "Long-term power limit (sets both STAPM and PPT Slow)."
        )
        self.boost_spin = self._power_spinbox()
        self.boost_spin.setToolTip("Short-term power ceiling (PPT Fast).")
        for title, spin in (("Sustained", self.sustained_spin), ("Boost", self.boost_spin)):
            group = QGroupBox(title)
            QVBoxLayout(group).addWidget(spin)
            power_row.addWidget(group)
        layout.addLayout(power_row)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("OS power profile:"))
        self.power_profile_combo = QComboBox()
        self.power_profile_combo.addItem("Don't change", None)
        for key, label in POWER_PROFILE_LABELS.items():
            self.power_profile_combo.addItem(label, key)
        self.power_profile_combo.setToolTip(
            "Sets the CPU energy-performance preference and the firmware "
            "platform profile (via power-profiles-daemon when running). This "
            "controls how eagerly the CPU boosts within the power limits and "
            "matters most for battery life at light load."
        )
        mode_row.addWidget(self.power_profile_combo, 1)
        layout.addLayout(mode_row)

        # Debounce so dragging a spinbox doesn't spawn a process per step.
        self._basic_timer = QTimer(parent)
        self._basic_timer.setSingleShot(True)
        self._basic_timer.setInterval(800)
        self._basic_timer.timeout.connect(self.apply_basic_settings)
        self.sustained_spin.valueChanged.connect(self._on_sustained_changed)
        self.boost_spin.valueChanged.connect(self._on_boost_changed)
        self.power_profile_combo.currentIndexChanged.connect(
            lambda _i: self._basic_timer.start()
        )

        self.advanced_toggle_btn, self.advanced_content = self._collapsible(
            layout, "Advanced Settings"
        )
        advanced_form = QFormLayout(self.advanced_content)
        self.optional_spins = {}
        for key, ((low, high), suffix, label, tooltip) in OPTIONAL_FIELDS.items():
            spin = QSpinBox()
            # The value just below the valid range means "firmware default".
            spin.setRange(low - 1, high)
            spin.setSpecialValueText("Default")
            spin.setSuffix(suffix)
            spin.setToolTip(tooltip)
            self.optional_spins[key] = spin
            advanced_form.addRow(label, spin)
        self.smu_hint_combo = QComboBox()
        for label, key in SMU_HINTS:
            self.smu_hint_combo.addItem(label, key)
        self.smu_hint_combo.setToolTip(
            "Undocumented ryzenadj --max-performance / --power-saving hints. "
            "Their effect depends on CPU generation and vendor firmware; on "
            "many devices they do nothing noticeable."
        )
        advanced_form.addRow("SMU hint (vendor-specific):", self.smu_hint_combo)
        apply_btn = QPushButton("Apply Advanced Settings")
        apply_btn.clicked.connect(self.apply_advanced_settings)
        advanced_form.addRow(apply_btn)

        self.profile_toggle_btn, self.profile_content = self._collapsible(
            layout, "Profile Management"
        )
        profile_layout = QVBoxLayout(self.profile_content)
        profile_layout.setContentsMargins(0, 0, 0, 0)
        select_row = QHBoxLayout()
        select_row.addWidget(QLabel("Load:"))
        self.profile_dropdown = QComboBox()
        self.profile_dropdown.currentIndexChanged.connect(self.on_profile_select)
        select_row.addWidget(self.profile_dropdown, 1)
        self.delete_profile_btn = QPushButton("Delete")
        self.delete_profile_btn.clicked.connect(self.delete_selected_profile)
        select_row.addWidget(self.delete_profile_btn)
        profile_layout.addLayout(select_row)
        save_btn = QPushButton("Save Current Settings as Profile")
        save_btn.clicked.connect(self.save_profile)
        profile_layout.addWidget(save_btn)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch()

        self.update_profile_dropdown()
        QTimer.singleShot(500, self.restore_tdp_settings)

    def _power_spinbox(self):
        spin = QSpinBox()
        spin.setRange(MIN_POWER_W, self.max_power_w)
        spin.setSuffix(" W")
        spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        spin.setStyleSheet("font-size: 18px; font-weight: bold; padding: 8px;")
        return spin

    def _collapsible(self, layout, title):
        button = QPushButton(f"▶ {title}")
        button.setFlat(True)
        button.setStyleSheet("text-align: left; padding-left: 5px;")
        content = QWidget()
        content.hide()

        def toggle():
            content.setVisible(not content.isVisible())
            button.setText(f"{'▼' if content.isVisible() else '▶'} {title}")

        button.clicked.connect(toggle)
        layout.addWidget(button)
        layout.addWidget(content)
        return button, content

    def _on_sustained_changed(self, value):
        # Boost can't be below sustained; carry it along rather than erroring.
        if self.boost_spin.value() < value:
            self.boost_spin.setValue(value)
        self._basic_timer.start()

    def _on_boost_changed(self, value):
        if self.sustained_spin.value() > value:
            self.sustained_spin.setValue(value)
        self._basic_timer.start()

    def set_status(self, text, error=False):
        print(text)
        if hasattr(self, "status_label"):
            self.status_label.setStyleSheet("color: #d9534f;" if error else "")
            self.status_label.setText(text)

    def set_max_power(self, watts):
        self.max_power_w = int(watts)
        self.settings.setValue(SETTINGS_MAX_POWER, self.max_power_w)
        if hasattr(self, "sustained_spin"):
            for spin in (self.sustained_spin, self.boost_spin):
                spin.blockSignals(True)
                spin.setMaximum(self.max_power_w)
                spin.blockSignals(False)
            self._show_profile(self.active_profile)

    # ---- model <-> widgets ----

    def _show_profile(self, profile):
        """Reflect `profile` in the widgets without triggering an apply."""
        if not profile:
            return
        widgets = [
            self.sustained_spin,
            self.boost_spin,
            self.power_profile_combo,
            self.smu_hint_combo,
            *self.optional_spins.values(),
        ]
        for w in widgets:
            w.blockSignals(True)
        self.sustained_spin.setValue(profile["slow-limit"])
        self.boost_spin.setValue(profile["fast-limit"])
        self.power_profile_combo.setCurrentIndex(
            max(0, self.power_profile_combo.findData(profile.get("power-profile")))
        )
        for key, spin in self.optional_spins.items():
            spin.setValue(profile.get(key, spin.minimum()))
        hint = next((k for _l, k in SMU_HINTS if k and profile.get(k)), None)
        self.smu_hint_combo.setCurrentIndex(self.smu_hint_combo.findData(hint))
        for w in widgets:
            w.blockSignals(False)
        self._select_in_dropdown(profile.get("name"))

    def profile_from_widgets(self, include_advanced):
        """Build a profile from the current widgets on top of the active one."""
        profile = dict(self.active_profile or {})
        profile.pop("name", None)  # edited, so no longer the named profile
        sustained = self.sustained_spin.value()
        profile.update(
            {
                "slow-limit": sustained,
                "stapm-limit": sustained,
                "fast-limit": self.boost_spin.value(),
            }
        )
        power_profile = self.power_profile_combo.currentData()
        if power_profile:
            profile["power-profile"] = power_profile
        else:
            profile.pop("power-profile", None)
        if include_advanced:
            for key, spin in self.optional_spins.items():
                if spin.value() == spin.minimum():
                    profile.pop(key, None)
                else:
                    profile[key] = spin.value()
            hint = self.smu_hint_combo.currentData()
            profile.pop("max-performance", None)
            profile.pop("power-saving", None)
            if hint:
                profile[hint] = True
        return profile

    # ---- applying ----

    def apply_basic_settings(self):
        self.apply_profile(self.profile_from_widgets(include_advanced=False))

    def apply_advanced_settings(self):
        self.apply_profile(self.profile_from_widgets(include_advanced=True))

    def apply_profile(self, profile, force_power_profile=False):
        """Validate, persist and apply a profile. Returns False if invalid.

        The OS power profile is only switched when it changes (or when
        forced, for an explicit profile selection or startup restore).
        """
        try:
            normalized = normalize_profile(profile, self.max_power_w)
        except TdpError as e:
            hint = " (the maximum can be raised in Settings)" if "between" in str(e) else ""
            self.set_status(f"Not applied: {e}{hint}", error=True)
            return False
        previous = self.active_profile or {}
        self.active_profile = normalized
        self.save_tdp_settings(normalized)
        if hasattr(self, "sustained_spin"):
            self._show_profile(normalized)

        power_profile = normalized.get("power-profile")
        if power_profile and (
            force_power_profile or power_profile != previous.get("power-profile")
        ):
            self.set_status(f"Switching OS power profile to {power_profile}…")

            def after_power(ok, message):
                if not ok:
                    self.set_status(f"Power profile not changed: {message}", error=True)
                QTimer.singleShot(self.power_settle_ms, self._apply_limits)

            self._apply_power(power_profile, self.parent, after_power)
        else:
            self._apply_limits()
        return True

    def _apply_limits(self):
        if self.active_profile:
            self._apply_tdp(
                self.active_profile,
                callback=self._on_limits_applied,
                parent=self.parent,
                max_power_w=self.max_power_w,
            )

    def _on_limits_applied(self, ok, message):
        p = self.active_profile or {}
        if ok:
            name = p.get("name") or "Custom"
            self.set_status(
                f"Applied {name}: {p.get('slow-limit')} W sustained, "
                f"{p.get('fast-limit')} W boost"
            )
        else:
            self.set_status(f"Failed to apply limits: {message}", error=True)

    def reapply_limits(self, reason):
        """Re-apply the active limits after firmware may have reset them.

        Only the ryzenadj limits are re-applied, not the OS power profile, so
        a profile the user picked elsewhere (e.g. the desktop's battery
        applet) is not fought over.
        """
        if self.active_profile:
            print(f"Re-applying TDP limits ({reason})")
            self._apply_limits()

    # ---- persistence ----

    def save_tdp_settings(self, profile):
        self.settings.setValue(SETTINGS_ACTIVE_PROFILE, json.dumps(profile))
        self.settings.sync()

    def load_saved_profile(self):
        """Return the persisted active profile, migrating the old format."""
        raw = self.settings.value(SETTINGS_ACTIVE_PROFILE)
        if raw:
            try:
                return json.loads(raw)
            except ValueError:
                print("Ignoring corrupt saved TDP profile")
                return None
        fast = self.settings.value("tdp/fast_limit", type=int)
        slow = self.settings.value("tdp/slow_limit", type=int)
        if fast and slow:
            return {"fast-limit": fast, "slow-limit": slow}
        return None

    def restore_tdp_settings(self):
        """Restore and apply the saved profile on startup."""
        profile = self.load_saved_profile()
        if not profile:
            print("No saved TDP settings found")
            return False
        return self.apply_profile(profile, force_power_profile=True)

    # ---- named profiles ----

    def _load_profiles(self):
        return profile_store.load_profiles(self._system_dirs, self._user_directory)

    def update_profile_dropdown(self):
        self.profile_dropdown.blockSignals(True)
        self.profile_dropdown.clear()
        self.profile_dropdown.addItem("— Select a profile —", None)
        for profile in self.profiles:
            suffix = "" if profile["source"] == "system" else " (yours)"
            self.profile_dropdown.addItem(profile["name"] + suffix, profile["name"])
        self.profile_dropdown.blockSignals(False)
        self._select_in_dropdown((self.active_profile or {}).get("name"))

    def _select_in_dropdown(self, name):
        if not hasattr(self, "profile_dropdown"):
            return
        self.profile_dropdown.blockSignals(True)
        self.profile_dropdown.setCurrentIndex(max(0, self.profile_dropdown.findData(name)))
        self.profile_dropdown.blockSignals(False)
        selected = self._profile_named(name)
        self.delete_profile_btn.setEnabled(bool(selected and selected["source"] == "user"))

    def _profile_named(self, name):
        return next((p for p in self.profiles if p["name"] == name), None) if name else None

    def on_profile_select(self, index):
        profile = self._profile_named(self.profile_dropdown.itemData(index))
        if profile:
            self.apply_profile(
                {k: v for k, v in profile.items() if k != "source"},
                force_power_profile=True,
            )

    def save_profile(self):
        name, ok = QInputDialog.getText(self.parent, "Save Profile", "Profile name:")
        if not ok or not name.strip():
            return
        name = name.strip()
        try:
            profile_store.validate_name(name)
        except ValueError as e:
            QMessageBox.warning(self.parent, "Invalid Name", str(e))
            return
        existing = self._profile_named(name)
        if existing and existing["source"] == "user":
            answer = QMessageBox.question(
                self.parent, "Overwrite Profile", f"Replace your profile '{name}'?"
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        profile = self.profile_from_widgets(include_advanced=True)
        profile["name"] = name
        try:
            normalize_profile(profile, self.max_power_w)
            path = profile_store.save_profile(profile, self._user_directory)
        except (ValueError, OSError) as e:
            QMessageBox.critical(self.parent, "Error Saving Profile", str(e))
            return
        self.profiles = self._load_profiles()
        self.update_profile_dropdown()
        self.apply_profile(profile)
        self.set_status(f"Saved profile to {path}")

    def delete_selected_profile(self):
        name = self.profile_dropdown.currentData()
        profile = self._profile_named(name)
        if not profile or profile["source"] != "user":
            return
        answer = QMessageBox.question(
            self.parent, "Delete Profile", f"Delete your profile '{name}'?"
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            profile_store.delete_profile(name, self._user_directory)
        except OSError as e:
            QMessageBox.critical(self.parent, "Error Deleting Profile", str(e))
            return
        self.profiles = self._load_profiles()
        self.update_profile_dropdown()

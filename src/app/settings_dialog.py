from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QGroupBox,
    QLabel,
    QSlider,
    QPushButton,
    QCheckBox,
    QSpinBox,
    QFormLayout,
)
from PyQt6.QtCore import Qt

from src.app.tdp import ABSOLUTE_MAX_POWER_W, DEFAULT_MAX_POWER_W


class SettingsDialog(QDialog):
    def __init__(
        self,
        parent=None,
        current_refresh_interval=5,
        start_minimized=False,
        max_power_w=DEFAULT_MAX_POWER_W,
        reapply_minutes=0,
    ):
        super().__init__(parent)

        self.setWindowTitle("Settings")
        self.resize(400, 300)

        # Main layout
        layout = QVBoxLayout(self)

        # Refresh interval group
        refresh_group = QGroupBox("System Monitoring")
        refresh_layout = QVBoxLayout(refresh_group)

        refresh_label = QLabel("Refresh Interval (seconds):")
        refresh_layout.addWidget(refresh_label)

        self.refresh_slider = QSlider(Qt.Orientation.Horizontal)
        self.refresh_slider.setRange(1, 30)
        self.refresh_slider.setValue(current_refresh_interval)
        self.refresh_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.refresh_slider.setTickInterval(5)
        refresh_layout.addWidget(self.refresh_slider)

        # Value labels below slider
        slider_labels = QHBoxLayout()
        slider_labels.addWidget(QLabel("1"))
        slider_labels.addStretch()
        self.slider_value_label = QLabel(f"{current_refresh_interval}")
        slider_labels.addWidget(self.slider_value_label)
        slider_labels.addStretch()
        slider_labels.addWidget(QLabel("30"))
        refresh_layout.addLayout(slider_labels)

        # Update label when slider moves
        self.refresh_slider.valueChanged.connect(
            lambda value: self.slider_value_label.setText(str(value))
        )

        layout.addWidget(refresh_group)

        # Startup group
        startup_group = QGroupBox("Startup")
        startup_layout = QVBoxLayout(startup_group)
        self.minimize_to_tray_checkbox = QCheckBox("Start minimized to tray")
        self.minimize_to_tray_checkbox.setChecked(start_minimized)
        startup_layout.addWidget(self.minimize_to_tray_checkbox)
        layout.addWidget(startup_group)

        # Power limits group
        limits_group = QGroupBox("Power Limits")
        limits_layout = QFormLayout(limits_group)
        self.max_power_spin = QSpinBox()
        self.max_power_spin.setRange(10, ABSOLUTE_MAX_POWER_W)
        self.max_power_spin.setSuffix(" W")
        self.max_power_spin.setValue(max_power_w)
        self.max_power_spin.setToolTip(
            "Upper bound for the Sustained and Boost fields. Check your CPU's "
            "configurable TDP range and your device's cooling before raising it."
        )
        limits_layout.addRow("Maximum allowed power:", self.max_power_spin)
        self.reapply_spin = QSpinBox()
        self.reapply_spin.setRange(0, 60)
        self.reapply_spin.setSpecialValueText("Off")
        self.reapply_spin.setSuffix(" min")
        self.reapply_spin.setValue(reapply_minutes)
        self.reapply_spin.setToolTip(
            "Limits are always re-applied after resume, AC changes and platform "
            "profile changes. Enable this if your device also resets them "
            "silently at other times."
        )
        limits_layout.addRow("Also re-apply every:", self.reapply_spin)
        layout.addWidget(limits_group)

        # Buttons
        button_layout = QHBoxLayout()
        save_button = QPushButton("Save")
        save_button.clicked.connect(self.accept)
        button_layout.addWidget(save_button)

        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(cancel_button)

        layout.addLayout(button_layout)

    def get_refresh_interval(self):
        return self.refresh_slider.value()

    def get_start_minimized(self):
        return self.minimize_to_tray_checkbox.isChecked()

    def get_max_power(self):
        return self.max_power_spin.value()

    def get_reapply_minutes(self):
        return self.reapply_spin.value()

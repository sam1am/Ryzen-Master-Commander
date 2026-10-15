import os
from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QSlider,
    QGroupBox,
    QPushButton,
    QRadioButton,
    QStatusBar,
    QFrame,
    QSplitter,
    QApplication,
    QSystemTrayIcon,
    QMenu,
    QMessageBox,
)
from PyQt6.QtCore import Qt, QTimer, QSettings, QProcess
from PyQt6.QtGui import QIcon, QAction

from src.app.graphs import CombinedGraph
from src.app.power_profiles import current_state, describe_state
from src.app.sensors import parse_nbfc_status, read_apu_power, read_cpu_temp
from src.app.profile_manager import ProfileManager
from src.app.fan_profile_editor import FanProfileEditor
from src.app.nbfc_manager import NBFCManager
from src.app.privileged import run_helper
from src.app.reset_watcher import ResetWatcher
from src.app.settings_dialog import SettingsDialog
from src.app.gauge_widget import CircularGauge
from src.version import __version__


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        # Initialize instance variables
        self.profile_manager = ProfileManager()
        self._nbfc_status_process = None
        QApplication.instance().aboutToQuit.connect(self._stop_nbfc_query)

        self._settings = QSettings("MerryThieves", "RyzenMasterCommander")

        # Default refresh interval is 5 seconds
        self.refresh_interval = 5
        self.start_minimized = self._settings.value(
            "startup/minimize_to_tray", False, type=bool
        )

        NBFCManager.setup_nbfc(self)

        # Set up the UI
        self.init_ui()

        # Re-apply TDP limits after events where firmware tends to reset them
        self.reapply_minutes = self._settings.value(
            "tdp/reapply_interval_min", 0, type=int
        )
        self.reset_watcher = ResetWatcher(self, self.profile_manager.reapply_limits)
        self.reset_watcher.set_periodic_minutes(self.reapply_minutes)

        # Set up system tray
        self.setup_system_tray()

        # Set auto control by default
        self.radio_auto_control.setChecked(True)
        self.update_fan_control_visibility()

        # Start reading system values
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.update_readings)
        self.refresh_timer.start(self.refresh_interval * 1000)  # Initial refresh every 5 seconds

        # Schedule first reading
        QTimer.singleShot(1000, self.update_readings)

    def setup_system_tray(self):
        """Set up the system tray icon and menu"""
        # Create the tray icon
        self.tray_icon = QSystemTrayIcon(self)

        # Get the application icon
        app_icon = QApplication.windowIcon()
        if not app_icon.isNull():
            self.tray_icon.setIcon(app_icon)
        else:
            # Try to find icon in standard locations
            for path in [
                "/usr/share/icons/hicolor/128x128/apps/ryzen-master-commander.png",
                "./share/icons/hicolor/128x128/apps/ryzen-master-commander.png",
                "./img/icon.png",
            ]:
                if os.path.exists(path):
                    self.tray_icon.setIcon(QIcon(path))
                    break

        # Create the tray menu
        tray_menu = QMenu()

        # Add actions to the tray menu
        show_action = QAction("Show", self)
        show_action.triggered.connect(self.show_from_tray)
        tray_menu.addAction(show_action)

        toggle_auto_action = QAction("Auto Fan Control", self)
        toggle_auto_action.setCheckable(True)
        toggle_auto_action.setChecked(self.radio_auto_control.isChecked())
        toggle_auto_action.triggered.connect(
            self.toggle_auto_control_from_tray
        )
        tray_menu.addAction(toggle_auto_action)
        self.toggle_auto_action = toggle_auto_action

        tray_menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_application)
        tray_menu.addAction(quit_action)

        # Set the context menu for the tray icon
        self.tray_icon.setContextMenu(tray_menu)

        # Connect signals
        self.tray_icon.activated.connect(self.tray_icon_activated)

        # Show the tray icon
        self.tray_icon.show()

        # Update tooltip with temperature and fan speed
        self.update_tray_tooltip()

    def update_tray_tooltip(self):
        """Update tray icon tooltip with current system information"""
        temp_text = self.temp_label.text().replace("Temperature: ", "")
        fan_text = self.fan_speed_label.text().replace("Fan Speed: ", "")
        profile_text = self.current_profile_label.text().replace(
            "Current Profile: ", ""
        )
        power_text = self.power_label.text().replace("Power: ", "")

        tooltip = f"Ryzen Master Commander\n{temp_text} | {fan_text} | {power_text}\nProfile: {profile_text}"
        self.tray_icon.setToolTip(tooltip)

    def tray_icon_activated(self, reason):
        """Handle tray icon activation"""
        if reason == QSystemTrayIcon.ActivationReason.Trigger:  # Left click
            if self.isVisible():
                self.hide()
            else:
                self.show_from_tray()

    def show_from_tray(self):
        """Show the main window from tray"""
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def toggle_auto_control_from_tray(self, checked):
        """Toggle auto control from tray menu"""
        if checked:
            self.radio_auto_control.setChecked(True)
        else:
            self.radio_manual_control.setChecked(True)
        self.update_fan_control_visibility()

    def quit_application(self):
        """Quit the application"""
        QApplication.quit()

    def closeEvent(self, event):
        """Override close event to minimize to tray instead of closing"""
        if self.tray_icon.isVisible():
            self.hide()
            event.ignore()
        else:
            event.accept()

    def init_ui(self):
        # Set window properties
        self.setWindowTitle("Ryzen Master Commander")
        self.resize(900, 700)

        # Create central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout
        main_layout = QVBoxLayout(central_widget)

        # Create splitter for graphs and controls
        splitter = QSplitter(Qt.Orientation.Vertical)
        main_layout.addWidget(splitter, 1)

        # Create graph widget
        self.graph_widget = QWidget()
        graph_layout = QVBoxLayout(self.graph_widget)

        # Add combined graph
        graph_group = QGroupBox("System Monitoring")
        graph_inner_layout = QVBoxLayout(graph_group)
        self.combined_graph = CombinedGraph(self)
        graph_inner_layout.addWidget(self.combined_graph)
        graph_layout.addWidget(graph_group)

        splitter.addWidget(self.graph_widget)

        # Controls container
        controls_container = QWidget()
        controls_layout = QHBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        splitter.addWidget(controls_container)

        # Set initial sizes for splitter
        splitter.setSizes([380, 320])

        # Create TDP Controls group box (set stretch factor to 1)
        tdp_group = QGroupBox("TDP Controls")
        tdp_layout = QVBoxLayout(tdp_group)
        
        # Add power gauge at the top of TDP controls
        self.power_gauge = CircularGauge(title="Watts")
        self.power_gauge.set_max_value(30)  # Default, will update with profile
        tdp_layout.addWidget(self.power_gauge, alignment=Qt.AlignmentFlag.AlignCenter)
        
        # Add TDP profile controls
        self.profile_manager.create_widgets(tdp_group)
        controls_layout.addWidget(tdp_group, 1)  # Set stretch factor to 1

        # Create Fan Controls group box (set stretch factor to 1)
        fan_group = QGroupBox("Fan Controls")
        fan_layout = QVBoxLayout(fan_group)
        
        # Add fan speed gauge and temperature gauge side by side at the top
        gauges_layout = QHBoxLayout()
        self.fan_gauge = CircularGauge(title="Fan %")
        gauges_layout.addWidget(self.fan_gauge)
        self.temp_gauge = CircularGauge(title="°C", max_value=100)
        gauges_layout.addWidget(self.temp_gauge)
        fan_layout.addLayout(gauges_layout)

        # Fan profile editor button
        fan_profile_editor_btn = QPushButton("Fan Profile Editor")
        fan_profile_editor_btn.clicked.connect(self.open_fan_profile_editor)
        fan_layout.addWidget(fan_profile_editor_btn)

        # Fan control mode
        control_mode_group = QGroupBox("Fan Control Mode")
        control_mode_layout = QHBoxLayout(control_mode_group)

        self.radio_auto_control = QRadioButton("Auto Control")
        self.radio_auto_control.toggled.connect(self.set_auto_control)
        control_mode_layout.addWidget(self.radio_auto_control)

        self.radio_manual_control = QRadioButton("Manual Control")
        self.radio_manual_control.toggled.connect(self.set_manual_control)
        control_mode_layout.addWidget(self.radio_manual_control)

        fan_layout.addWidget(control_mode_group)

        # Manual fan speed controls - in a separate widget to show/hide
        self.manual_controls_widget = QWidget()
        manual_controls_layout = QVBoxLayout(self.manual_controls_widget)
        manual_controls_layout.setContentsMargins(0, 0, 0, 0)
        
        # Manual fan speed slider
        manual_control_label = QLabel("Manual Fan Speed (%):")
        manual_controls_layout.addWidget(manual_control_label)

        self.fan_speed_control_slider = QSlider(Qt.Orientation.Horizontal)
        self.fan_speed_control_slider.setRange(0, 100)
        self.fan_speed_control_slider.setValue(50)
        self.fan_speed_control_slider.setTickPosition(
            QSlider.TickPosition.TicksBelow
        )
        self.fan_speed_control_slider.setTickInterval(10)
        self.fan_speed_control_slider.valueChanged.connect(
            self.delayed_fan_setting
        )
        manual_controls_layout.addWidget(self.fan_speed_control_slider)

        fan_speed_value_layout = QHBoxLayout()
        fan_speed_value_layout.addWidget(QLabel("0%"))
        fan_speed_value_layout.addStretch()
        self.manual_control_value_label = QLabel("50%")
        fan_speed_value_layout.addWidget(self.manual_control_value_label)
        fan_speed_value_layout.addStretch()
        fan_speed_value_layout.addWidget(QLabel("100%"))
        manual_controls_layout.addLayout(fan_speed_value_layout)
        
        fan_layout.addWidget(self.manual_controls_widget)
        
        fan_layout.addStretch()
        controls_layout.addWidget(fan_group, 1)  # Set stretch factor to 1

        # Create status bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        
        # Settings gear on left side of status bar
        self.settings_btn = QPushButton("⚙️")
        self.settings_btn.setToolTip("Settings")
        self.settings_btn.setFlat(True)
        self.settings_btn.setMaximumWidth(30)
        self.settings_btn.clicked.connect(self.open_settings)
        self.status_bar.addWidget(self.settings_btn)

        # Status bar widgets on right side
        self.temp_label = QLabel("Temperature: --°C")
        self.fan_speed_label = QLabel("Fan Speed: --%")
        self.power_label = QLabel("Power: -- W")
        self.current_profile_label = QLabel("Current Profile: --")
        self.app_version_label = QLabel(f"v{__version__}")

        # Add separators between status items (as permanent widgets on right)
        self.status_bar.addPermanentWidget(self.temp_label)
        self.status_bar.addPermanentWidget(
            QFrame(frameShape=QFrame.Shape.VLine)
        )
        self.status_bar.addPermanentWidget(self.fan_speed_label)
        self.status_bar.addPermanentWidget(
            QFrame(frameShape=QFrame.Shape.VLine)
        )
        self.status_bar.addPermanentWidget(self.power_label)
        self.status_bar.addPermanentWidget(
            QFrame(frameShape=QFrame.Shape.VLine)
        )
        self.status_bar.addPermanentWidget(self.current_profile_label)
        self.status_bar.addPermanentWidget(
            QFrame(frameShape=QFrame.Shape.VLine)
        )
        self.os_profile_label = QLabel("OS: --")
        self.os_profile_label.setToolTip(
            "ACPI platform profile, CPU energy-performance preference and governor"
        )
        self.status_bar.addPermanentWidget(self.os_profile_label)

    def update_readings(self):
        """Read sensors; fan data comes from nbfc asynchronously."""
        if self._nbfc_status_process is not None:
            return  # previous nbfc query still running
        process = QProcess(self)
        self._nbfc_status_process = process

        def done(output):
            self._nbfc_status_process = None
            process.deleteLater()
            self.show_readings(parse_nbfc_status(output) if output else (None, None, None))

        process.finished.connect(
            lambda *_: done(process.readAllStandardOutput().data().decode("utf-8", "ignore"))
        )
        process.errorOccurred.connect(
            lambda err: done("") if err == QProcess.ProcessError.FailedToStart else None
        )
        process.start("nbfc", ["status", "-a"])

    def _stop_nbfc_query(self):
        process = self._nbfc_status_process
        if process is not None:
            self._nbfc_status_process = None
            process.disconnect()
            process.kill()
            process.waitForFinished(1000)

    def show_readings(self, nbfc_status):
        nbfc_temp, fan_speed, fan_config = nbfc_status
        temperature = read_cpu_temp()
        if temperature is None:
            temperature = nbfc_temp
        power = read_apu_power()

        def fmt(value, digits=1):
            return "n/a" if value is None else f"{value:.{digits}f}"

        self.temp_label.setText(f"Temperature: {fmt(temperature)}°C")
        self.fan_speed_label.setText(f"Fan Speed: {fmt(fan_speed, 0)}%")
        self.power_label.setText(f"Power: {fmt(power)} W")
        self.current_profile_label.setText(f"Current Profile: {fan_config or 'n/a'}")
        self.os_profile_label.setText(f"OS: {describe_state(current_state())}")

        if fan_speed is not None:
            self.fan_gauge.set_value(fan_speed)
        if temperature is not None:
            self.temp_gauge.set_value(temperature)
        if power is not None:
            self.power_gauge.set_value(power)

        # Scale the power gauge to the active boost limit plus headroom
        active = self.profile_manager.active_profile
        if active:
            self.power_gauge.set_max_value(active["fast-limit"] + 5)

        self.combined_graph.update_data(fmt(temperature), fmt(fan_speed))

        # Update tray tooltip
        self.update_tray_tooltip()

        # Update tray menu auto control checkbox state
        if hasattr(self, "toggle_auto_action"):
            self.toggle_auto_action.setChecked(
                self.radio_auto_control.isChecked()
            )
            

    def open_settings(self):
        """Open the settings dialog"""
        dialog = SettingsDialog(
            self,
            self.refresh_interval,
            self.start_minimized,
            self.profile_manager.max_power_w,
            self.reapply_minutes,
        )
        if dialog.exec():
            self.refresh_interval = dialog.get_refresh_interval()
            self.refresh_timer.setInterval(self.refresh_interval * 1000)
            self.start_minimized = dialog.get_start_minimized()
            self._settings.setValue("startup/minimize_to_tray", self.start_minimized)
            self._settings.sync()
            self.profile_manager.set_max_power(dialog.get_max_power())
            self.reapply_minutes = dialog.get_reapply_minutes()
            self._settings.setValue("tdp/reapply_interval_min", self.reapply_minutes)
            self.reset_watcher.set_periodic_minutes(self.reapply_minutes)

    def delayed_fan_setting(self):
        # Cancel previous timer if it exists
        if hasattr(self, "delay_timer") and self.delay_timer.isActive():
            self.delay_timer.stop()

        # Create a new timer to apply the setting after a delay
        self.delay_timer = QTimer(self)
        self.delay_timer.timeout.connect(self.apply_fan_speed)
        self.delay_timer.setSingleShot(True)
        self.delay_timer.start(1000)  # 1 second delay

        # Update the displayed value immediately
        slider_value = self.fan_speed_control_slider.value()
        self.manual_control_value_label.setText(f"{slider_value}%")
        
        # Update gauge immediately for responsive feel
        self.fan_gauge.set_value(slider_value)

    def apply_fan_speed(self):
        run_helper(
            ["nbfc", "set-speed", str(self.fan_speed_control_slider.value())], self
        )

    def set_auto_control(self):
        if self.radio_auto_control.isChecked():
            run_helper(["nbfc", "set-auto"], self)
            self.update_fan_control_visibility()

    def set_manual_control(self):
        if self.radio_manual_control.isChecked():
            self.update_fan_control_visibility()

    def update_fan_control_visibility(self):
        """Show or hide manual fan controls based on selected mode"""
        if self.radio_manual_control.isChecked():
            self.manual_controls_widget.show()
        else:
            self.manual_controls_widget.hide()

    def open_fan_profile_editor(self):
        active_nbfc_profile = None
        current_profile_text = (
            self.current_profile_label.text()
        )  # e.g. "Current Profile: SomeProfileName"

        prefix = "Current Profile: "
        if current_profile_text.startswith(prefix):
            profile_name_part = current_profile_text[len(prefix) :].strip()
            if (
                profile_name_part
                and profile_name_part != "--"
                and profile_name_part != "n/a"
            ):
                active_nbfc_profile = profile_name_part

        self.fan_editor = FanProfileEditor(
            current_nbfc_profile_name=active_nbfc_profile
        )
        self.fan_editor.show()
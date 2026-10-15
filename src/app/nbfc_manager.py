import os
import shutil
import subprocess
from PyQt6.QtWidgets import (
    QMessageBox,
    QDialog,
    QVBoxLayout,
    QListWidget,
    QPushButton,
    QLabel,
)
from PyQt6.QtCore import QSettings

from src.app.privileged import run_helper


def parse_recommended_config(stdout):
    """Return the first config name from `nbfc config -r` output, or None."""
    for line in stdout.splitlines():
        line = line.strip()
        lower = line.lower()
        if (
            line
            and "error" not in lower
            and "found" not in lower
            and "recommend" not in lower
            and not line.startswith(("-", "["))
        ):
            return line
    return None


class NBFCManager:
    """Manage NBFC (Notebook Fan Control) setup and configuration."""

    @staticmethod
    def is_nbfc_installed():
        return shutil.which("nbfc") is not None

    @staticmethod
    def is_nbfc_running():
        try:
            result = subprocess.run(
                ["nbfc", "status"], capture_output=True, text=True, timeout=5
            )
            return result.returncode == 0 and "ERROR" not in result.stderr
        except (OSError, subprocess.TimeoutExpired):
            return False

    @staticmethod
    def get_recommended_config():
        """Ask nbfc for a config matching this machine (no root needed)."""
        try:
            result = subprocess.run(
                ["nbfc", "config", "-r"], capture_output=True, text=True, timeout=10
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"Error while getting recommended config: {e}")
            return None
        name = parse_recommended_config(result.stdout)
        print(f"Recommended nbfc config: {name}")
        return name

    @staticmethod
    def get_available_configs():
        """Get list of all available NBFC configs"""
        configs = set()
        for directory in ("/usr/share/nbfc/configs", "/etc/nbfc/configs"):
            if os.path.isdir(directory):
                configs.update(
                    f[:-5] for f in os.listdir(directory) if f.endswith(".json")
                )
        return sorted(configs)

    @staticmethod
    def _save_config_choice(config_name):
        """Persist the chosen NBFC config name for next startup."""
        settings = QSettings("MerryThieves", "RyzenMasterCommander")
        settings.setValue("nbfc/last_config", config_name)
        settings.sync()

    @staticmethod
    def setup_nbfc(parent=None):
        """Make sure the NBFC service is configured and running.

        Picks a config (saved choice, then nbfc's recommendation, then
        after refreshing the config list, then by asking the user), sets it,
        and starts the service. The privileged steps run asynchronously and
        strictly in sequence.
        """
        if not NBFCManager.is_nbfc_installed():
            QMessageBox.critical(
                parent,
                "NBFC Not Installed",
                "Notebook Fan Control (NBFC) is not installed on this system.\n"
                "Please install it using your package manager.",
            )
            return False
        if NBFCManager.is_nbfc_running():
            return True
        print("NBFC is not running, attempting to configure and start it...")

        def start_service():
            run_helper(["nbfc", "start"], parent)

        def use_config(name):
            NBFCManager._save_config_choice(name)
            run_helper(
                ["nbfc", "config-set", name],
                parent,
                lambda ok, _msg: start_service() if ok else None,
            )

        def ask_user():
            dialog = ConfigSelectionDialog(parent)
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_config:
                use_config(dialog.selected_config)

        def after_update(_ok, _msg):
            recommended = NBFCManager.get_recommended_config()
            if recommended:
                use_config(recommended)
            else:
                ask_user()

        settings = QSettings("MerryThieves", "RyzenMasterCommander")
        last_config = settings.value("nbfc/last_config")
        if last_config:
            use_config(last_config)
            return True
        recommended = NBFCManager.get_recommended_config()
        if recommended:
            use_config(recommended)
        else:
            run_helper(["nbfc", "update"], parent, after_update)
        return True


class ConfigSelectionDialog(QDialog):
    """Dialog for selecting an NBFC configuration"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Select NBFC Configuration")
        self.setMinimumWidth(500)
        self.setMinimumHeight(400)

        self.selected_config = None

        layout = QVBoxLayout(self)

        # Instructions with more detailed guidance
        instructions = QLabel(
            "Select your model or the nearest match you can find.\n\n"
            "If your model is not supported, check the nbfc-linux project at\n"
            "https://github.com/nbfc-linux/ for assistance."
        )
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        # Config list
        self.config_list = QListWidget()
        layout.addWidget(self.config_list)

        # Populate list
        configs = NBFCManager.get_available_configs()
        for config in configs:
            self.config_list.addItem(config)

        # Buttons
        button_layout = QVBoxLayout()
        select_button = QPushButton("Select")
        select_button.clicked.connect(self.accept_selection)
        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.reject)

        button_layout.addWidget(select_button)
        button_layout.addWidget(cancel_button)
        layout.addLayout(button_layout)

    def accept_selection(self):
        """Accept the selected configuration"""
        current_item = self.config_list.currentItem()
        if current_item:
            self.selected_config = current_item.text()
            self.accept()
        else:
            QMessageBox.warning(
                self,
                "Selection Required",
                "Please select a configuration from the list.",
            )

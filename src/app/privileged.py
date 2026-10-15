"""Run privileged operations through the validated helper via pkexec.

All root access goes through bin/ryzen-master-commander-helper (passwordless
for the active user, validated operations only) or
bin/ryzen-master-commander-fan-config-installer (admin authentication).
"""

import os

from PyQt6.QtCore import QProcess

HELPER_NAME = "ryzen-master-commander-helper"
FAN_CONFIG_INSTALLER_NAME = "ryzen-master-commander-fan-config-installer"
HELPER_API_MARKER = "RMC_HELPER_API = 2"
INSTALL_DIRS = ("/usr/bin", "/usr/local/bin")
REPO_BIN = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "bin"
)

_warned = set()


def _supports_api(path):
    try:
        with open(path) as f:
            return HELPER_API_MARKER in f.read()
    except OSError:
        return False


def tool_path(name, install_dirs=INSTALL_DIRS, repo_bin=REPO_BIN):
    """Locate an installed helper, falling back to the repo copy in dev.

    The repo copy is not covered by the polkit policy, so pkexec asks for an
    admin password on every call. Run `make install-helper` to fix that.
    """
    for directory in install_dirs:
        path = os.path.join(directory, name)
        if os.access(path, os.X_OK) and _supports_api(path):
            return path
    fallback = os.path.join(repo_bin, name)
    if name not in _warned:
        _warned.add(name)
        print(
            f"warning: {name} is not installed (or outdated); using {fallback}. "
            "pkexec will ask for a password each time. Run `make install-helper`."
        )
    return fallback


def _start(program_args, parent, callback, stdin_data=None, description=""):
    process = QProcess(parent)

    def on_finished(exit_code, exit_status):
        ok = exit_code == 0 and exit_status == QProcess.ExitStatus.NormalExit
        stdout = process.readAllStandardOutput().data().decode("utf-8", "ignore")
        stderr = process.readAllStandardError().data().decode("utf-8", "ignore")
        message = (stdout if ok else stderr or stdout).strip()
        if not ok:
            print(f"{description} failed (exit {exit_code}): {message}")
        if callback:
            callback(ok, message)
        process.deleteLater()

    process.finished.connect(on_finished)
    process.start("pkexec", program_args)
    if stdin_data is not None:
        process.write(stdin_data.encode("utf-8"))
        process.closeWriteChannel()
    return process


def run_helper(args, parent=None, callback=None):
    """Run `helper <args>` as root. callback(ok, message) on completion."""
    print(f"helper: {' '.join(args)}")
    return _start(
        [tool_path(HELPER_NAME)] + list(args), parent, callback, description=args[0]
    )


def install_fan_config(name, config_json, parent=None, callback=None):
    """Install an nbfc config (admin password required)."""
    return _start(
        [tool_path(FAN_CONFIG_INSTALLER_NAME), name],
        parent,
        callback,
        stdin_data=config_json,
        description="fan config install",
    )

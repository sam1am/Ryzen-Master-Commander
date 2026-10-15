import sys
import os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPalette
from src.app.main_window import MainWindow


def is_dark_mode(app):
    """Detect a dark desktop theme via Qt's color scheme or the palette."""
    scheme = app.styleHints().colorScheme()
    if scheme != Qt.ColorScheme.Unknown:
        return scheme == Qt.ColorScheme.Dark
    palette = app.palette()
    window = palette.color(QPalette.ColorRole.Window).lightness()
    text = palette.color(QPalette.ColorRole.WindowText).lightness()
    return text > window


def main():
    # Create Qt application
    # For Wayland/X11 icon and .desktop file association:
    # Set the desktop file name (without .desktop extension)
    QApplication.setDesktopFileName("ryzen-master-commander")
    app = QApplication(sys.argv)
    app.setApplicationName(
        "ryzen-master-commander"
    )  # Match StartupWMClass and Icon name

    # Set application icon
    icon_paths = [
        "/usr/share/icons/hicolor/128x128/apps/ryzen-master-commander.png",
        "./share/icons/hicolor/128x128/apps/ryzen-master-commander.png",
        "./img/icon.png",
    ]

    for path in icon_paths:
        if os.path.exists(path):
            app.setWindowIcon(QIcon(path))
            break

    app.setQuitOnLastWindowClosed(False)

    # Configure PyQtGraph for dark/light mode
    try:
        import pyqtgraph as pg

        dark = is_dark_mode(app)
        print(f"Dark mode detected: {dark}")
        pg.setConfigOption("background", "k" if dark else "w")
        pg.setConfigOption("foreground", "w" if dark else "k")
    except ImportError:
        print("PyQtGraph not available")

    # Create and show the main window
    main_window = MainWindow()
    if not main_window.start_minimized:
        main_window.show()

    # Start the application
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

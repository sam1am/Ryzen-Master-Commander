# Ryzen Master & Commander 🚀

Ryzen Master & Commander is a Linux GUI application for monitoring and controlling Ryzen-based systems. It provides features such as temperature and fan speed monitoring, fan control, a fancy fan curve editor, and TDP control.

![Main UI](img/main_ui.png)
*The main user interface of Ryzen Master Commander*

## Features ✨

- Real-time temperature and fan speed monitoring with graphs 📈
- Manual and automatic fan speed control 🌬️
- Fan profile editor for creating custom fan curves for NBFC ✏️
- TDP settings management with customizable profiles ⚙️
- User-friendly GUI built with PyQt5 🎨

![Fan Curve Editor](img/fan_curve.png)
*The Fan Curve Editor*

## Quick Start 🚀

To get started with Ryzen Master Commander quickly, follow these steps:

### Installation

#### Arch Linux (and derivatives like Manjaro)

Ryzen Master Commander is available on the AUR (Arch User Repository). You can install it using an AUR helper like `yay` or `paru`:

```bash
yay -S ryzen-master-commander
```
or
```bash
paru -S ryzen-master-commander
```

This will also install `nbfc` (from community or AUR) and `ryzenadj` (from community or AUR) if they are listed as dependencies in the PKGBUILD and are not already installed.

#### Debian (Ubuntu, Mint, etc.)

A .deb is available in the latest build. It has not yet been tested and is considered experimental. Report any issues you run into. 

### Running the Application

Launch Ryzen Master Commander by running it from your desktop environment or running the following command in your terminal:

```bash
ryzen-master-commander
```

Privileged changes go through a small validating helper (`ryzen-master-commander-helper`). Its polkit policy lets the user at the active local session run it without a password, but it only accepts a fixed set of operations with bounded values. Installing a custom nbfc fan config asks for an admin password.

### Running from a source checkout

```bash
python -m venv venv && venv/bin/pip install -r requirements.txt pytest
make install-helper   # installs the helper + polkit policy (sudo); removes the old policy
venv/bin/python -m src.main
venv/bin/pytest       # run the test suite
```

Without `make install-helper`, the app falls back to the helper in `bin/` and pkexec asks for a password on every change.

## What the controls actually adjust

Balancing performance against efficiency on a modern AMD laptop involves three separate layers. The app manages all three.

1. **Power limits** (via `ryzenadj`). These cap how much power the APU may draw:
   - **Sustained**: the long-term limit. It sets both STAPM (a long-window, skin-temperature-aware average) and PPT Slow.
   - **Boost**: PPT Fast, the short-term ceiling for bursts.
   - Advanced: the PPT Slow averaging window (seconds), the CPU temperature limit (Tctl), the APU skin temperature limit (STT), and the undocumented SMU hints `--max-performance` / `--power-saving`, whose effect depends on the CPU and vendor.
   Values are bounded. The maximum power defaults to 30 W and can be changed in Settings.
2. **OS power profile**. This sets the CPU's energy-performance preference (EPP), which controls how eagerly cores boost within those limits and is the main lever for battery life at light load. It also sets the ACPI platform profile, which is the firmware's own tuning. When power-profiles-daemon is running, the app asks it to switch. Otherwise it writes sysfs directly. On `amd-pstate-epp` the governor has to be `powersave` for EPP to be changeable.
3. **Re-applying limits**. Firmware often resets the ryzenadj limits on resume, on AC plug/unplug and on platform profile changes. The app watches for these events and re-applies the active limits. It can also re-apply them periodically (see Settings).

The active profile is saved in full and restored at startup. Your own profiles are saved to `~/.local/share/ryzen-master-commander/tdp_profiles`.

## Usage

The top of the window shows a graph with a recent history of fan speed and temperature. Drag the handle in the middle to resize or hide either panel.

Bottom left: the TDP controls. Changes to Sustained, Boost and the OS power profile apply right away. Advanced settings apply with their button. Profile Management loads, saves and deletes profiles. The result of each change is shown below the controls.

Bottom right: fan controls, including the fan curve editor, auto/manual mode and a manual speed slider.

The status bar shows the CPU temperature (k10temp Tctl), fan speed, APU power, the nbfc config and the current OS power state.

![Graph Only View](img/graph.png)
*Drag to view graph only.*

## Contributing 🤝

Contributions to Ryzen Master Commander are welcome! If you find a bug, have a feature request, or want to contribute code, please open an issue or submit a pull request on the [GitHub repository](https://github.com/sam1am/Ryzen-Master-Commander). 😊

## License 📜

This project is licensed under the [APACHE-2.0](LICENSE).

## Acknowledgements 🙏

Ryzen Master Commander was developed on Arch Linux for the GPD Win Mini, but it should work on other Ryzen-based devices where `nbfc-linux` and `ryzenadj` are supported. Special thanks to the developers of the `nbfc`, `nbfc-linux`, and `ryzenadj` tools, which make this application possible. 👏

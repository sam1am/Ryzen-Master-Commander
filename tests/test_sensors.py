from src.app.sensors import find_hwmon, parse_nbfc_status, read_apu_power, read_cpu_temp
from tests.helpers import write


def make_hwmon(root):
    write(f"{root}/class/hwmon/hwmon4/name", "amdgpu")
    write(f"{root}/class/hwmon/hwmon4/power1_input", "13620000")
    write(f"{root}/class/hwmon/hwmon4/power1_average", "5530000")
    write(f"{root}/class/hwmon/hwmon5/name", "k10temp")
    write(f"{root}/class/hwmon/hwmon5/temp1_input", "56125")
    write(f"{root}/class/hwmon/hwmon5/temp1_label", "Tctl")
    write(f"{root}/class/hwmon/hwmon5/temp3_input", "40000")
    write(f"{root}/class/hwmon/hwmon5/temp3_label", "Tccd1")


def test_reads_tctl_and_power(tmp_path):
    make_hwmon(tmp_path)
    assert find_hwmon("k10temp", str(tmp_path)).endswith("hwmon5")
    assert read_cpu_temp(str(tmp_path)) == 56.125
    assert read_apu_power(str(tmp_path)) == 13.62


def test_power_falls_back_to_average(tmp_path):
    make_hwmon(tmp_path)
    (tmp_path / "class/hwmon/hwmon4/power1_input").unlink()
    assert read_apu_power(str(tmp_path)) == 5.53


def test_missing_sensors_return_none(tmp_path):
    assert read_cpu_temp(str(tmp_path)) is None
    assert read_apu_power(str(tmp_path)) is None


def test_real_system_sensors_are_sane():
    temp = read_cpu_temp()
    if temp is not None:
        assert 0 < temp < 110


def test_parse_nbfc_status():
    output = (
        "Read-only                 : false\n"
        "Selected Config Name      : GPD Win Mini_s\n"
        "Temperature               : 55.00\n"
        "\n"
        "Fan Display Name          : Fan\n"
        "Current Fan Speed         : 30.59\n"
    )
    assert parse_nbfc_status(output) == (55.0, 30.59, "GPD Win Mini_s")
    assert parse_nbfc_status("ERROR: connect()") == (None, None, None)

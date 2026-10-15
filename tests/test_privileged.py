import os

from src.app import privileged


def test_prefers_installed_helper_with_current_api(tmp_path):
    installed = tmp_path / "usr-bin"
    installed.mkdir()
    helper = installed / privileged.HELPER_NAME
    helper.write_text(f"#!/bin/sh\n# {privileged.HELPER_API_MARKER}\n")
    helper.chmod(0o755)
    assert privileged.tool_path(privileged.HELPER_NAME, (str(installed),), "/repo/bin") == str(helper)


def test_falls_back_to_repo_for_old_or_missing_helper(tmp_path):
    installed = tmp_path / "usr-bin"
    installed.mkdir()
    old = installed / privileged.HELPER_NAME
    old.write_text("#!/bin/bash\npkexec /usr/bin/ryzenadj \"$@\"\n")  # v1 helper
    old.chmod(0o755)
    path = privileged.tool_path(privileged.HELPER_NAME, (str(installed),), "/repo/bin")
    assert path == os.path.join("/repo/bin", privileged.HELPER_NAME)


def test_repo_bin_points_at_scripts():
    assert os.path.isfile(os.path.join(privileged.REPO_BIN, privileged.HELPER_NAME))

from src.app.privileged import run_helper
from src.app.tdp import DEFAULT_MAX_POWER_W, TdpError, normalize_profile, ryzenadj_args


def apply_tdp_settings(
    current_profile, callback=None, parent=None, max_power_w=DEFAULT_MAX_POWER_W
):
    """Validate a TDP profile and apply it via the privileged helper.

    Non-blocking; callback(success, message) is called when done.
    """
    if not current_profile:
        if callback:
            callback(False, "No profile selected")
        return False, "No profile selected"
    try:
        profile = normalize_profile(current_profile, max_power_w)
    except TdpError as e:
        print(f"Refusing to apply invalid TDP settings: {e}")
        if callback:
            callback(False, str(e))
        return False, str(e)
    run_helper(["ryzenadj"] + ryzenadj_args(profile), parent, callback)
    return None

"""CI-only adapter for the disposable fixture. Never target attached devices."""

import os
from pathlib import Path
import re
import subprocess
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import case_lab
import mirror_mcp
import regression


def adb(*args, timeout=10):
    return subprocess.run(
        ["adb", "-s", "emulator-5554", *args], capture_output=True, check=True, timeout=timeout
    )


def shell(cmd):
    return adb("shell", cmd).stdout.decode().strip()


def verify(w, h):
    profile = SimpleNamespace(package="io.github.soloong.mirrorstory", read=shell)
    session = SimpleNamespace(
        adb=adb, screenshots=SimpleNamespace(read=lambda *a, **kw: {"width": w, "height": h})
    )
    profile.app = SimpleNamespace(session=session)
    shell("am start -S -W -n io.github.soloong.mirrorstory/.Demo")
    regression.focused(profile)
    # Wait for the entrance animation, then swipe above both buttons.
    time.sleep(0.6)
    gesture = case_lab.swipe({"relative": [0.35, 0.45, 0.35, 0.2]}, w, h)
    shell("input swipe {x} {y} {end_x} {end_y} 200".format(**gesture))
    run = {"state": "completed", "verdict": "passed"}
    for i, expected in enumerate(("Swiped up", "Passed", "Ready"), 1):
        nodes = mirror_mcp.read_ui_state(session, "", "uiautomator", deadline=time.monotonic() + 8)
        hit = any(n["package"] == profile.package and n["text"] == expected for n in nodes)
        case_lab.mark(run, 1, i, hit, 0)
        assert hit, expected
        if i < 3:
            step = dict(target={"role": "android.widget.Button", "text": "Run test"}, wait_ms=14000)
            pos = case_lab.resolve(
                step,
                lambda t, end: regression.locate(profile, t, end),
                lambda: regression.focused(profile),
            )
            shell("input tap {x} {y}".format(**pos))
    assert case_lab.evidence([run])["passed"]
    shell("input keyevent HOME")
    time.sleep(0.6)
    try:
        regression.focused(profile)
    except ValueError:
        return
    raise AssertionError("Foreground escape was accepted")


if __name__ == "__main__":
    if os.getenv("GITHUB_ACTIONS") != "true" or shell("getprop ro.kernel.qemu") != "1":
        sys.exit("Requires the disposable CI emulator")
    if shell("getprop ro.boot.qemu.avd_name") != "mirror-fixture":
        sys.exit("Wrong AVD")
    font = shell("settings get system font_scale")
    if font != "null" and not re.fullmatch(r"[0-9.]+", font):
        sys.exit("Unexpected font scale")
    try:
        for width, height, scale in [(720, 1280, 1), (1080, 1920, 1.15)]:
            shell(f"wm size {width}x{height}")
            shell(f"settings put system font_scale {scale}")
            time.sleep(2)
            verify(width, height)
    finally:
        shell("wm size reset")
        shell(
            "settings delete system font_scale"
            if font == "null"
            else f"settings put system font_scale {font}"
        )

"""Open the owl's window once, in this process, and report what the red button
said. Driven by tests/test_gui.py, one process per scenario: Tk on Windows is
only dependable with a single Tcl interpreter per process (a second one fails
now and then with "couldn't read file .../init.tcl" or "invalid command name
tcl_findLibrary"), so every launch the tests want to look at gets its own.

    python gui_scenario.py '<json>'

The JSON: {"settings": {...}, "probe": "present" | "absent" | "slow",
"press_folder": "<dir>" | null}. "slow" holds the starstack probe's answer
back until the driver has pressed the button, to exercise the gap.

Prints one JSON object: labels (the button's label at first paint and after
every change), probed, saved (the settings file afterwards), said (what the
owl said to a press), proc (whether a press started anything). Exit 3 means
Tk has no display here (Linux CI), and the test skips.

Nothing here touches the network, a scope, the archive, or the real settings.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

STARSTACK = ("0.3.0", "C:/somewhere/starstack.exe")
NO_STARSTACK = (None, None)


def main(spec: dict) -> dict:
    import tkinter as tk

    from scopepull import gui

    tmp = Path(tempfile.mkdtemp(prefix="owl-test-"))
    settings_file = tmp / "owl.json"
    base = {"pull": False, "pull_seestar": False, "quick_look": False, "starstack_seen": ""}
    settings_file.write_text(json.dumps({**base, **spec.get("settings", {})}), encoding="utf-8")
    gui.SETTINGS_FILE = str(settings_file)
    gui.OLD_SETTINGS_FILE = str(tmp / "nothing-here.json")
    # every other probe would hit the CLI, the archive, or PyPI: not here
    gui.App._probe_self = lambda self: None  # type: ignore[method-assign]
    gui.App._check_version = lambda self: None  # type: ignore[method-assign]
    gui.App._probe_seestar = lambda self: None  # type: ignore[method-assign]
    gui.App.refresh_archive = lambda self, select_new=False: None  # type: ignore[method-assign]
    gui.find_stackingwizard = lambda configured="": ""

    answer = threading.Event()
    probe = spec.get("probe", "absent")

    def fake_probe():
        if probe == "slow":
            answer.wait(10)
        return NO_STARSTACK if probe == "absent" else STARSTACK

    gui.probe_starstack = fake_probe

    try:
        app = gui.App()
    except tk.TclError as e:
        if "display" in str(e):  # "no display name and no $DISPLAY", "couldn't connect..."
            print(f"no display: {e}", file=sys.stderr)
            sys.exit(3)
        raise
    app.withdraw()  # no need to flash a window at whoever runs the tests
    labels = [app.button.label]  # the first paint
    said: list[str] = []
    app.say = lambda text, tag=None: said.append(text)  # type: ignore[method-assign]

    def settle(seconds: float, until_probed: bool) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            app.update()
            if app.button.label != labels[-1]:
                labels.append(app.button.label)
            if until_probed and app._starstack_probed:
                return
            time.sleep(0.01)

    if probe == "slow":
        settle(0.3, until_probed=False)
        if spec.get("press_folder"):
            app.folder.set(spec["press_folder"])  # a folder to stack, no scope ticked
            app.press()
        answer.set()
    settle(5.0, until_probed=True)
    out = {
        "labels": labels,
        "probed": app._starstack_probed,
        "saved": json.loads(settings_file.read_text(encoding="utf-8")),
        "said": said,
        "proc": repr(app.proc) if app.proc is not None else None,
    }
    app.destroy()
    return out


if __name__ == "__main__":
    print(json.dumps(main(json.loads(sys.argv[1]))))

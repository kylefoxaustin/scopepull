"""The owl's window, driven headlessly: what the red button says, and when.

The button's label (PULL, STACK, PULL+STACK) depends on whether starstack is
installed, which a background probe answers a second or two after launch. For
one release the first paint went by "don't know yet" and the probe repainted
it: the button changed its mind at every launch. These tests pin the fix: the
first paint goes by what the last launch found, and the probe relabels only
when starstack has actually come or gone since.

Each scenario launches the window in its own process (tests/gui_scenario.py
says why) and we read back what the button did. Needs a display: Windows and
macOS have one, Linux CI has none, and the tests skip there.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("tkinter")

DRIVER = Path(__file__).with_name("gui_scenario.py")


def launch(settings: dict, probe: str, press_folder: Path | None = None) -> dict:
    spec = {"settings": settings, "probe": probe, "press_folder": str(press_folder or "") or None}
    run = subprocess.run(
        [sys.executable, "-I", str(DRIVER), json.dumps(spec)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if run.returncode == 3:
        pytest.skip(run.stderr.strip())
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout.strip().splitlines()[-1])


# ---- the first paint is the right one, and stays -----------------------------


def test_remembered_starstack_still_there_never_relabels():
    got = launch({"starstack_seen": "0.3.0"}, "present")
    assert got["probed"]
    assert got["labels"] == ["STACK"]


def test_remembered_absence_still_absent_never_relabels():
    got = launch({}, "absent")
    assert got["probed"]
    assert got["labels"] == ["PULL"]


def test_scope_ticked_with_quick_look_paints_pull_stack_once():
    got = launch({"pull": True, "quick_look": True, "starstack_seen": "0.3.0"}, "present")
    assert got["labels"] == ["PULL+STACK"]


# ---- the probe relabels only when starstack has come or gone -----------------


def test_starstack_gone_since_last_launch_relabels_and_forgets():
    got = launch({"starstack_seen": "0.3.0", "quick_look": True}, "absent")
    assert got["labels"] == ["STACK", "PULL"]
    assert got["saved"]["starstack_seen"] == ""
    assert got["saved"]["quick_look"] is False  # can't quick-look without it


def test_starstack_newly_installed_relabels_and_remembers():
    got = launch({}, "present")
    assert got["labels"] == ["PULL", "STACK"]
    assert got["saved"]["starstack_seen"] == "0.3.0"


# ---- the gap before the probe answers ----------------------------------------


def test_press_before_probe_answers_waits_instead_of_crashing(tmp_path):
    got = launch({"starstack_seen": "0.3.0"}, "slow", press_folder=tmp_path)
    assert got["proc"] is None, "it tried to run a stack with no starstack path"
    assert any("still checking" in s for s in got["said"])
    assert got["probed"]
    assert got["labels"] == ["STACK"]

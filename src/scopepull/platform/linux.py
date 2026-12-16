"""Linux platform helpers: nmcli, and the owl's place in the app menu.
Phase 4 adds systemd timer install."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

DESKTOP_ENTRY = """\
[Desktop Entry]
Type=Application
Name=scopepull
GenericName=Smart telescope puller
Comment=Gets the night off your smart scope
Exec={exec_path} %f
Icon={icon}
Terminal=false
Categories=Science;Astronomy;Graphics;
Keywords=telescope;astronomy;seestar;odyssey;fits;
StartupWMClass=scopepull
"""


def install_desktop_entry(
    exec_path: str | Path, icon_png: str | Path, home: Path | None = None
) -> Path:
    """Put the owl in the app menu: a .desktop file under ~/.local/share/applications
    and the icon under ~/.local/share/icons, where every freedesktop launcher
    (GNOME, KDE, XFCE, ...) looks. Returns the .desktop path. Per-user, no root,
    and removing the two files is the whole uninstall.

    `exec_path` is what the launcher runs: the frozen binary, or `scopepull-gui`
    from a Python install. It is written absolute so the entry works from a
    launcher that never saw the user's PATH."""
    home = home or Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    apps = home / "applications"
    icons = home / "icons" / "hicolor" / "256x256" / "apps"
    apps.mkdir(parents=True, exist_ok=True)
    icons.mkdir(parents=True, exist_ok=True)
    icon_dst = icons / "scopepull.png"
    shutil.copyfile(icon_png, icon_dst)
    exec_abs = str(Path(exec_path).resolve())
    if " " in exec_abs:  # the Exec key quotes paths with spaces
        exec_abs = '"' + exec_abs + '"'
    entry = apps / "scopepull.desktop"
    entry.write_text(DESKTOP_ENTRY.format(exec_path=exec_abs, icon="scopepull"), encoding="utf-8")
    entry.chmod(0o755)
    # tell the menu, if the tool is there; the files alone are enough on next login
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(apps)], capture_output=True, timeout=30)
    return entry


def current_ssids() -> list[str]:
    """SSIDs of currently-active Wi-Fi connections, via nmcli. [] on any failure."""
    if not shutil.which("nmcli"):
        return []
    try:
        out = subprocess.run(
            ["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    return parse_nmcli_wifi(out)


def parse_nmcli_wifi(out: str) -> list[str]:
    """Parse `nmcli -t -f ACTIVE,SSID dev wifi` output. Separated for testing."""
    ssids = []
    for line in out.splitlines():
        # terse format: yes:MySSID — SSID may contain escaped colons (\:)
        active, sep, ssid = line.partition(":")
        if sep and active == "yes":
            ssid = ssid.replace("\\:", ":").strip()
            if ssid:
                ssids.append(ssid)
    return ssids

"""Parsers only — never shell out in CI (spec §8)."""

from scopepull.platform.linux import install_desktop_entry, parse_nmcli_wifi
from scopepull.platform.windows import parse_netsh_interfaces

NMCLI_OUT = """\
yes:UNI-2E4F
no:NeighborNet
no:--
yes:Home\\:5G
"""

NETSH_OUT = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6E AX211
    GUID                   : deadbeef-0000-0000-0000-000000000000
    Physical address       : aa:bb:cc:dd:ee:ff
    State                  : connected
    SSID                   : UNI-2E4F
    BSSID                  : 11:22:33:44:55:66
    Network type           : Infrastructure
    Radio type             : 802.11n
    Authentication         : WPA2-Personal
"""


def test_parse_nmcli():
    assert parse_nmcli_wifi(NMCLI_OUT) == ["UNI-2E4F", "Home:5G"]


def test_parse_nmcli_empty():
    assert parse_nmcli_wifi("") == []


def test_parse_netsh():
    assert parse_netsh_interfaces(NETSH_OUT) == ["UNI-2E4F"]


def test_parse_netsh_excludes_bssid():
    out = "    BSSID : 11:22:33:44:55:66\n    AP BSSID : 11:22:33:44:55:66\n"
    assert parse_netsh_interfaces(out) == []


def test_desktop_entry_lands_where_launchers_look(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)  # no update-desktop-database here
    icon = tmp_path / "icon_256.png"
    icon.write_bytes(b"\x89PNG not really")
    exe = tmp_path / "some dir" / "scopepull"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    data = tmp_path / "share"

    entry = install_desktop_entry(exe, icon, home=data)

    assert entry == data / "applications" / "scopepull.desktop"
    text = entry.read_text(encoding="utf-8")
    assert text.startswith("[Desktop Entry]\n")
    assert f'Exec="{exe.resolve()}" %f' in text  # quoted: the path has a space
    assert "Icon=scopepull\n" in text
    assert (data / "icons" / "hicolor" / "256x256" / "apps" / "scopepull.png").read_bytes() == (
        icon.read_bytes()
    )

"""The Seestar pull: a folder sync, dated by filename, read-only on the scope.

Ported from starstack's test_seestar_pull_syncs_subs_by_night (v0.3.0) — same
synthetic MyWorks, same assertions, no hardware.
"""

from __future__ import annotations

from pathlib import Path

from scopepull.config import Config
from scopepull.log import Log, quiet
from scopepull.scopes import EXIT_NOTHING_NEW, EXIT_OK, EXIT_UNREACHABLE
from scopepull.scopes.seestar import (
    SeestarScope,
    find_seestar,
    myworks,
    night_of,
    pull_seestar,
)


def _myworks(tmp_path: Path) -> Path:
    """A Seestar's eMMC as it really looks: <target>_sub/ of subs with JPEG and
    thumbnail twins, and <target>/ holding the scope's own stack."""
    mw = tmp_path / "EMMC Images" / "MyWorks"

    def sub(target: str, stamps: list[str]) -> None:
        d = mw / f"{target}_sub"
        d.mkdir(parents=True)
        for st in stamps:
            stem = f"Light_{target}_10.0s_LP_{st}"
            (d / f"{stem}.fit").write_bytes(b"SIMPLE" + b"\0" * 100)
            (d / f"{stem}.jpg").write_bytes(b"jpg")
            (d / f"{stem}_thn.jpg").write_bytes(b"thn")
        r = mw / target
        r.mkdir()
        (r / f"Stacked_{len(stamps)}_{target}_10.0s_LP_{stamps[-1]}.fit").write_bytes(b"STACK")

    sub("NGC 7000", ["20260922-203537", "20260922-203551"])
    sub("M 31", ["20260919-235900", "20260920-001200"])  # straddles midnight: one night
    sub("M 31_mosaic", ["20260919-230000"])
    sub("Lunar_photo", ["20260922-201600"])
    return mw


def test_night_splits_at_noon_not_midnight():
    assert night_of("Light_M 31_10.0s_LP_20260922-203537.fit") == "2026-09-22"
    assert night_of("Light_M 31_10.0s_LP_20260920-001200.fit") == "2026-09-19"
    assert night_of("no stamp here.fit") is None
    assert night_of("Light_x_20261345-250000.fit") is None  # not a date


def test_myworks_found_from_drive_root_share_or_itself(tmp_path):
    mw = _myworks(tmp_path)
    assert myworks(tmp_path) == mw  # drive root -> EMMC Images -> MyWorks
    assert myworks(tmp_path / "EMMC Images") == mw
    assert myworks(mw) == mw
    assert myworks(tmp_path / "nothing") is None


def test_pull_syncs_subs_by_night(tmp_path):
    mw = _myworks(tmp_path)
    root = tmp_path / "archive"
    res = pull_seestar(mw, root, quiet())

    assert (res.copied, res.skipped) == (5, 0)
    assert res.nights == {"2026-09-22", "2026-09-19"} and res.code == EXIT_OK
    assert sorted(p.name for p in (root / "2026-09-22" / "NGC 7000").iterdir()) == [
        "Light_NGC 7000_10.0s_LP_20260922-203537.fit",
        "Light_NGC 7000_10.0s_LP_20260922-203551.fit",
    ]
    assert len(list((root / "2026-09-19" / "M 31").iterdir())) == 2  # one night, not two
    assert (root / "2026-09-19" / "M 31_mosaic").exists()  # mosaics come too
    assert not any("Lunar" in p.name for p in root.rglob("*"))
    assert not list(root.rglob("*.jpg")) and not list(root.rglob("Stacked_*"))
    assert not list(root.rglob("*.part"))

    # Second pull: the archive already has everything, and says so with exit 2.
    again = pull_seestar(mw, root, quiet())
    assert (again.copied, again.skipped) == (0, 5) and again.code == EXIT_NOTHING_NEW


def test_pull_target_filter(tmp_path):
    mw = _myworks(tmp_path)
    root = tmp_path / "archive"
    res = pull_seestar(mw, root, quiet(), target="ngc")
    assert res.copied == 2 and res.nights == {"2026-09-22"}
    assert not (root / "2026-09-19").exists()


def test_pull_leaves_the_scope_alone(tmp_path):
    mw = _myworks(tmp_path)
    before = sorted(str(p.relative_to(mw)) for p in mw.rglob("*"))
    pull_seestar(mw, tmp_path / "archive", quiet())
    assert sorted(str(p.relative_to(mw)) for p in mw.rglob("*")) == before


def test_find_takes_a_path_and_says_so(tmp_path):
    mw = _myworks(tmp_path)
    found = find_seestar(str(mw), quiet())
    assert found and found.handle == mw and str(mw) in found.how

    missing = find_seestar(str(tmp_path / "elsewhere"), quiet())
    assert not missing and missing.code == EXIT_UNREACHABLE
    assert "no MyWorks folder" in missing.how


def test_scope_object_narrates_and_keeps_its_own_root(tmp_path):
    mw = _myworks(tmp_path)
    cfg = Config(archive_roots={"seestar": tmp_path / "seestar"})
    sc = SeestarScope(cfg)
    assert sc.archive_root() == tmp_path / "seestar"

    lines: list[str] = []
    res = sc.pull(mw, sc.archive_root(), Log(lines.append))
    assert res.code == EXIT_OK
    assert any("5 new subs" in line or "pulled 5 new subs" in line for line in lines)
    assert any("skipped (not a deep-sky stack)" in line for line in lines)


def test_a_scope_that_vanishes_is_unreachable_not_a_traceback(tmp_path):
    """USB unplugged or Wi-Fi dropped between find and pull: MyWorks can't be
    listed any more. That is exit 3, which the window and starstack understand
    -- not an OSError escaping as exit 1 ("no explanation the owl recognises")."""
    lines: list[str] = []
    res = pull_seestar(tmp_path / "gone" / "MyWorks", tmp_path / "archive", Log(lines.append))
    assert res.code == EXIT_UNREACHABLE and res.copied == 0
    assert any("stopped answering" in line for line in lines)


# ---- where the scope is, off Windows ----------------------------------------
# Linux has no drive letters and no `\\seestar`: a USB Seestar is a volume under
# /media, and the Wi-Fi share is a folder gvfs mounts on request. These drive
# find_seestar through fakes of the three OS seams (resolver, mounts, gio).

import sys  # noqa: E402

import pytest  # noqa: E402

from scopepull.scopes import seestar as mod  # noqa: E402

not_windows = pytest.mark.skipif(sys.platform == "win32", reason="Linux/macOS share handling")


def _share_in_gvfs(gvfs: Path, host: str) -> Path:
    """What gvfs makes of `smb://<host>/EMMC Images`: the share root, holding
    MyWorks directly (no `EMMC Images` level; that's the share's own name)."""
    share = gvfs / f"smb-share:server={host},share=emmc%20images"
    sub = share / "MyWorks" / "M 31_sub"
    sub.mkdir(parents=True)
    (sub / "Light_M 31_10.0s_LP_20260919-235900.fit").write_bytes(b"SIMPLE" + b"\0" * 100)
    return share


def _off_the_network(monkeypatch, tmp_path: Path, ip: str = "10.0.0.5") -> Path:
    """No USB, both hostnames resolve to `ip`, nothing mounted yet."""
    gvfs = tmp_path / "gvfs"
    gvfs.mkdir()
    monkeypatch.setattr(mod, "_gvfs_dir", lambda: gvfs)
    monkeypatch.setattr(mod, "_resolve", lambda h: ip)
    monkeypatch.setattr(mod, "_cifs_mount", lambda h: None)
    monkeypatch.setattr(mod, "usb_mounts", lambda: [])
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return gvfs


def test_unc_host_reads_both_slashes():
    assert mod._unc_host(r"\\seestar\EMMC Images") == "seestar"
    assert mod._unc_host("//192.168.1.50/EMMC Images") == "192.168.1.50"
    assert mod._unc_host("/media/kyle/EMMC Images") is None
    assert mod._unc_host("seestar") is None


@not_windows
def test_find_mounts_the_share_once_for_both_names(tmp_path, monkeypatch):
    gvfs = _off_the_network(monkeypatch, tmp_path)
    mounted: list[str] = []

    def gio(host, log=None):
        mounted.append(host)
        _share_in_gvfs(gvfs, host)
        return True

    monkeypatch.setattr(mod, "_gio_mount", gio)
    found = find_seestar(None, quiet())
    assert found and found.handle.name == "MyWorks"
    assert found.how == "on Wi-Fi at seestar / seestar.local (10.0.0.5)"
    assert mounted == ["10.0.0.5"]  # one address, one knock, one line


@not_windows
def test_find_uses_a_share_already_mounted_without_asking_gio(tmp_path, monkeypatch):
    gvfs = _off_the_network(monkeypatch, tmp_path)
    _share_in_gvfs(gvfs, "10.0.0.5")
    monkeypatch.setattr(mod, "_gio_mount", lambda h, log=None: pytest.fail("gio was asked"))
    found = find_seestar("10.0.0.5", quiet())
    assert found and found.how == "on Wi-Fi at 10.0.0.5"


@not_windows
def test_a_unc_path_names_a_host_not_a_folder(tmp_path, monkeypatch):
    gvfs = _off_the_network(monkeypatch, tmp_path)
    monkeypatch.setattr(mod, "_gio_mount", lambda h, log=None: bool(_share_in_gvfs(gvfs, h)))
    found = find_seestar(r"\\seestar\EMMC Images", quiet())
    assert found and found.how == "on Wi-Fi at seestar (10.0.0.5)"


@not_windows
def test_no_share_says_so_once_and_names_the_missing_tool(tmp_path, monkeypatch):
    _off_the_network(monkeypatch, tmp_path)
    monkeypatch.setattr(mod, "_gio_mount", lambda h, log=None: False)
    monkeypatch.setattr(mod.shutil, "which", lambda name: None)
    found = find_seestar(None, quiet())
    assert not found and found.code == EXIT_UNREACHABLE
    assert found.how.count("answers, but no share") == 1
    assert "gio" in found.how


@not_windows
def test_find_looks_under_media_for_a_usb_seestar(tmp_path, monkeypatch):
    mw = _myworks(tmp_path / "EMMC Images")  # /media/<user>/<label>/EMMC Images/MyWorks
    vol = tmp_path / "EMMC Images"
    monkeypatch.setattr(mod, "usb_mounts", lambda: [vol])
    monkeypatch.setattr(mod, "_resolve", lambda h: pytest.fail("went to the network"))
    found = find_seestar(None, quiet())
    assert found and found.handle == mw and found.how == f"on USB at {vol}"


@not_windows
def test_a_cifs_mount_by_hand_is_found_in_proc_mounts(tmp_path, monkeypatch):
    mnt = tmp_path / "mnt" / "seestar"
    _myworks(mnt)
    mounts = tmp_path / "mounts"
    mounts.write_text(
        f"/dev/sda1 / ext4 rw 0 0\n//seestar/EMMC\\040Images {mnt} cifs rw,guest 0 0\n",
        encoding="utf-8",
    )
    real_read = Path.read_text

    def read_text(self, *a, **k):
        if str(self) == "/proc/mounts":
            return real_read(mounts, *a, **k)
        return real_read(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert mod._cifs_mount("seestar") == mnt
    assert mod._cifs_mount("other") is None

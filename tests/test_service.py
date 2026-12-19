"""Helo as a background service on a Mac. Written into a temporary folder and never loaded."""

import plistlib
import sys

from helo.app import service


def test_helo_comes_back_after_a_crash_and_backs_up_at_night(tmp_path):
    written = service.install(tmp_path / "data", network=True, backup_to=tmp_path / "backups", hour=3, minute=30,
                              folder=tmp_path / "agents", load=False)
    serve, backup = (plistlib.loads(p.read_bytes()) for p in sorted(written, key=lambda p: "serve" not in p.name))
    assert serve["ProgramArguments"] == [sys.executable, "-m", "helo.app.cli", "serve", "--network"]  # no shell in between
    assert serve["RunAtLoad"] and serve["KeepAlive"] == {"SuccessfulExit": False}
    assert backup["ProgramArguments"][-4:] == ["backup", "--to", str(tmp_path / "backups"), "--keychain"]
    assert backup["StartCalendarInterval"] == {"Hour": 3, "Minute": 30}
    assert not any("passphrase" in str(v).lower() for v in backup.values())  # it stays in the Keychain
    assert (tmp_path / "data" / "logs").is_dir()


def test_without_a_backup_folder_only_helo_runs_and_remove_takes_all(tmp_path):
    written = service.install(tmp_path / "data", network=False, backup_to=None, folder=tmp_path / "agents", load=False)
    assert [p.name for p in written] == ["de.helo.serve.plist"]
    assert "--network" not in plistlib.loads(written[0].read_bytes())["ProgramArguments"]
    assert service.remove(tmp_path / "agents", load=False) == written and not written[0].exists()

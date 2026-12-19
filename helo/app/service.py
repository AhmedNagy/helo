"""Helo as a background service on a Mac (launchd): it starts with the user's session, comes back after a crash, and
makes the encrypted backup every night (R29). Nothing here runs by itself: the owner installs it with `helo service install`.

The backup passphrase is kept in the macOS Keychain, never in a file.
"""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL_SERVE, LABEL_BACKUP = "de.helo.serve", "de.helo.backup"
KEYCHAIN_SERVICE = "Helo backup"
REPOSITORY = Path(__file__).resolve().parents[2]


def agents() -> Path:
    return Path("~/Library/LaunchAgents").expanduser()


def plists(data: Path, *, network: bool, backup_to: Path | None, hour: int, minute: int) -> dict[str, dict]:
    """What launchd is given. The program is this Python with Helo's command, so no shell takes part."""
    logs = data / "logs"
    command = [sys.executable, "-m", "helo.app.cli"]
    out = {LABEL_SERVE: {
        "Label": LABEL_SERVE, "ProgramArguments": [*command, "serve", *(["--network"] if network else [])],
        "WorkingDirectory": str(REPOSITORY), "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},  # back after a crash, not after a deliberate stop
        "ThrottleInterval": 30, "StandardOutPath": str(logs / "serve.log"), "StandardErrorPath": str(logs / "serve.log"),
        "ProcessType": "Interactive"}}
    if backup_to:
        out[LABEL_BACKUP] = {
            "Label": LABEL_BACKUP, "ProgramArguments": [*command, "backup", "--to", str(backup_to), "--keychain"],
            "WorkingDirectory": str(REPOSITORY), "StartCalendarInterval": {"Hour": hour, "Minute": minute},
            "StandardOutPath": str(logs / "backup.log"), "StandardErrorPath": str(logs / "backup.log"), "ProcessType": "Background"}
    return out


def install(data: Path, *, network: bool, backup_to: Path | None, hour: int = 3, minute: int = 0, folder: Path | None = None,
            load: bool = True) -> list[Path]:
    folder = folder or agents()
    folder.mkdir(parents=True, exist_ok=True)
    (data / "logs").mkdir(parents=True, exist_ok=True, mode=0o700)
    written = []
    for label, content in plists(data, network=network, backup_to=backup_to, hour=hour, minute=minute).items():
        path = folder / f"{label}.plist"
        if load:
            _launchctl("bootout", path)  # an older version of it, if one runs
        path.write_bytes(plistlib.dumps(content))
        path.chmod(0o644)
        if load:
            _launchctl("bootstrap", path, check=True)
        written.append(path)
    return written


def remove(folder: Path | None = None, load: bool = True) -> list[Path]:
    folder, removed = folder or agents(), []
    for label in (LABEL_SERVE, LABEL_BACKUP):
        path = folder / f"{label}.plist"
        if path.exists():
            if load:
                _launchctl("bootout", path)
            path.unlink()
            removed.append(path)
    return removed


def _launchctl(action: str, path: Path, check: bool = False) -> None:
    done = subprocess.run(["launchctl", action, f"gui/{os.getuid()}", str(path)], capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"launchctl {action} failed: {done.stderr.strip()[-200:]}")


def store_passphrase() -> None:
    """In the login Keychain. `security` asks for it itself, so it never passes through Helo or a list of processes."""
    print("Choose the backup passphrase. The Keychain asks for it twice. Keep a copy somewhere safe: without it no backup can be read.")
    done = subprocess.run(["security", "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", os.environ.get("USER", "helo"), "-w"])
    if done.returncode:
        raise RuntimeError("The passphrase could not be stored in the Keychain.")


def keychain_passphrase() -> str:
    done = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, text=True)
    if done.returncode or not done.stdout.strip():
        raise RuntimeError("No backup passphrase in the Keychain. Run helo service install with --backup-to once.")
    return done.stdout.rstrip("\n")

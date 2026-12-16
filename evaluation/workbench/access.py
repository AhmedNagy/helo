"""Who may use the workbench. This computer always, other devices only with the access code.

Other devices can connect only after `--network`. The code is new at every start, and so is
every sign-in. The connection itself is not encrypted, so this is for a trusted home network.
"""

from __future__ import annotations

import hmac
import ipaddress
import secrets
import socket
import subprocess
import sys
import time

LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # without characters that look alike
OPEN = {"/sign-in", "/sign-in.js", "/ui.js", "/style.css", "/icon.svg", "/api/sign-in"}  # nothing in these is secret
TRIES, WAIT = 5, 60


def is_home_address(address: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def network_address() -> str | None:
    """This computer's address in the home network."""
    found = []
    if sys.platform == "darwin":  # asks Wi-Fi and cable first, because a VPN would answer the question below
        for i in range(10):
            try:
                found.append(subprocess.run(["ipconfig", "getifaddr", f"en{i}"], capture_output=True, text=True, timeout=5).stdout.strip())
            except (OSError, subprocess.TimeoutExpired):
                break
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # an address for documentation. Only chooses a route, sends nothing
            found.append(s.getsockname()[0])
        except OSError:
            pass
    return next((a for a in found if is_home_address(a)), None)


class Access:
    def __init__(self, address: str, port: int):
        self.address, self.url = address, f"http://{address}:{port}"
        self.code = "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(2))
        self.cookie = f"helo-{port}"
        self._session = secrets.token_urlsafe(32)
        self._wrong: list[float] = []

    def signed_in(self, cookies: dict[str, str]) -> bool:
        return hmac.compare_digest(cookies.get(self.cookie, "").encode(), self._session.encode())

    def sign_in(self, typed: str) -> str | None:
        """The value for the cookie, or None if the code is wrong. Raises PermissionError after too many tries."""
        self._wrong = [t for t in self._wrong if time.monotonic() - t < WAIT]
        if len(self._wrong) >= TRIES:
            raise PermissionError
        plain = "".join(c for c in typed.lower() if c.isalnum())
        if hmac.compare_digest(plain.encode(), self.code.replace("-", "").encode()):
            return self._session
        self._wrong.append(time.monotonic())
        return None

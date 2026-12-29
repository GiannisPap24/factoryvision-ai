"""Short-lived in-memory access for one synthetic loopback listener."""

import re
import secrets
from dataclasses import dataclass, field
from hashlib import sha256
from threading import Event
from time import monotonic

# Five client polling windows of 15 seconds plus time for local setup and cleanup.
LIFETIME_SECONDS = 120


@dataclass(frozen=True, slots=True)
class Endpoint:
    """The trusted local client keeps these secrets out of journal and UI state."""

    port: int
    token: str = field(repr=False)
    submit_token: str | None = field(default=None, repr=False)
    cancel_token: str | None = field(default=None, repr=False)

    def read_only(self):
        """Return just the status credential from an owner endpoint."""
        return Endpoint(self.port, self.token)


class ListenerAccess:
    """Retain only verifiers. Permissions come from the supervisor at launch."""

    def __init__(self, endpoint):
        self.port = endpoint.port
        self._closed = Event()
        self._until = monotonic() + LIFETIME_SECONDS
        self._grants = {}
        for role, token in (
            ("read", endpoint.token),
            ("submit", endpoint.submit_token),
            ("cancel", endpoint.cancel_token),
        ):
            if token is None and role != "read":
                continue
            if type(token) is not str or not re.fullmatch(r"[a-f0-9]{64}", token):
                raise ValueError("Invalid local grant.")
            digest = sha256(b"Bearer " + token.encode("ascii")).digest()
            if digest in self._grants:
                raise ValueError("Duplicate local grant.")
            self._grants[digest] = role

    def active(self):
        return not self._closed.is_set() and monotonic() < self._until

    def revoke(self):
        self._closed.set()

    def authenticate(self, headers):
        if len(headers) != 1 or not self.active():
            return None
        supplied = sha256(headers[0].encode("latin1")).digest()
        match = None
        for expected, role in self._grants.items():
            if secrets.compare_digest(expected, supplied):
                match = role
        return match


def issue(port, *, actions):
    """Issue fresh, independent credentials after checking the effective scope."""
    endpoint = Endpoint(
        port,
        secrets.token_hex(32),
        secrets.token_hex(32) if actions else None,
        secrets.token_hex(32) if actions else None,
    )
    return endpoint, ListenerAccess(endpoint)

"""Bind a synthetic listener to its Windows process and primary access token."""

import ctypes as c
import os
import socket
import struct
from ctypes import wintypes as w

_SYSTEM32 = 0x800  # LOAD_LIBRARY_SEARCH_SYSTEM32
_LOOPBACK = "127.0.0.1"
_ADDRESS = int.from_bytes(socket.inet_aton(_LOOPBACK), "little")
_ESTABLISHED = 5
_MORE_SPACE = 122  # ERROR_INSUFFICIENT_BUFFER
_MAX_TABLE = 2 * 1024 * 1024
_ROW = struct.Struct("<7I")  # MIB_TCPROW2, seven DWORDs on Windows AMD64
_COUNT = struct.Struct("<I")
_TOKEN_QUERY = 8
_TOKEN_STATISTICS = 10
_TOKEN_SESSION_ID = 12


def _function(dll, name, result, *args):
    fn = getattr(dll, name)
    fn.restype = result
    fn.argtypes = args
    return fn


def _tcp_table(query):
    """Bound allocation and retries even if the table grows during lookup."""
    size = w.DWORD()
    buffer = None
    for _ in range(3):
        status = query(buffer, c.byref(size), False)
        if status == 0 and buffer is not None and _COUNT.size <= size.value <= len(buffer):
            count = _COUNT.unpack_from(buffer)[0]
            end = _COUNT.size + count * _ROW.size
            if end > size.value:
                raise OSError
            return _ROW.iter_unpack(memoryview(buffer)[_COUNT.size : end])
        if status != _MORE_SPACE or not _COUNT.size <= size.value <= _MAX_TABLE:
            raise OSError
        buffer = c.create_string_buffer(size.value)
    raise OSError


def _owns_connection(rows, pid, peer, port):
    # The accepted socket has the reverse direction. Never match just a port
    # or the listener-side row, which would always name this process.
    source = socket.htons(peer)
    target = socket.htons(port)
    found = False
    for state, local, sender, remote, receiver, owner, _offload in rows:
        if (
            local == remote == _ADDRESS
            and sender & 0xFFFF == source
            and receiver & 0xFFFF == target
        ):
            if found or state != _ESTABLISHED or owner != pid:
                return False
            found = True
    return found


class WindowsCaller:
    """A listener accepts only its own process. No caller-supplied identity."""

    def __init__(self):
        kernel = c.WinDLL("kernel32.dll", winmode=_SYSTEM32)
        security = c.WinDLL("advapi32.dll", winmode=_SYSTEM32)
        ip = c.WinDLL("iphlpapi.dll", winmode=_SYSTEM32)
        self._query = _function(ip, "GetTcpTable2", w.DWORD, w.LPVOID, w.LPDWORD, w.BOOL)
        self._current = _function(kernel, "GetCurrentProcess", w.HANDLE)
        self._open = _function(security, "OpenProcessToken", w.BOOL, w.HANDLE, w.DWORD, w.PHANDLE)
        self._info = _function(
            security, "GetTokenInformation", w.BOOL, w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPDWORD
        )
        self._close = _function(kernel, "CloseHandle", w.BOOL, w.HANDLE)
        self._pid = os.getpid()
        self._identity = self._primary_token()
        _tcp_table(self._query)  # Fail before journal recovery if the API is unavailable.

    def _primary_token(self):
        # The token instance ID uniquely identifies this primary token. Compare
        # its logon LUID and Windows session too, without collecting account names.
        token = w.HANDLE()
        if not self._open(self._current(), _TOKEN_QUERY, c.byref(token)):
            raise OSError
        try:
            stats = c.create_string_buffer(56)  # TOKEN_STATISTICS on Windows AMD64
            session = w.DWORD()
            length = w.DWORD()
            for kind, field in ((_TOKEN_STATISTICS, stats), (_TOKEN_SESSION_ID, session)):
                if not self._info(
                    token, kind, c.byref(field), c.sizeof(field), c.byref(length)
                ) or length.value != c.sizeof(field):
                    raise OSError
            # First two fields are TokenId and AuthenticationId, each an 8-byte LUID.
            return stats.raw[:16], session.value
        finally:
            if not self._close(token):
                raise OSError

    def allows(self, connection, port):
        try:
            address, peer = connection.getpeername()
            if (
                address != _LOOPBACK
                or connection.getsockname() != (_LOOPBACK, port)
                or not 1 <= peer <= 65535
                or peer == port
                or os.getpid() != self._pid
            ):
                return False
            return (
                _owns_connection(_tcp_table(self._query), self._pid, peer, port)
                and self._primary_token() == self._identity
            )
        except (OSError, ValueError, c.ArgumentError):
            return False

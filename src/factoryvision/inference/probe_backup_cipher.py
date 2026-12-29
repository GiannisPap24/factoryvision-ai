"""Portable backup envelopes using the Windows CNG AES-GCM provider."""

import ctypes as c
import os
import secrets

MAGIC = b"FVBACK01"
MAX_FILE = 8 * 1024 * 1024
_NONCE = 12
_TAG = 16
_OVERHEAD = len(MAGIC) + _NONCE + _TAG


class InvalidBackup(Exception):
    """Report one fixed failure regardless of the native error or invalid input."""


def require(ok):
    if not ok:
        raise InvalidBackup()


class _AuthInfo(c.Structure):
    # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO, version 1, single call.
    _fields_ = [
        ("size", c.c_uint32),
        ("version", c.c_uint32),
        ("nonce", c.c_void_p),
        ("nonce_size", c.c_uint32),
        ("aad", c.c_void_p),
        ("aad_size", c.c_uint32),
        ("tag", c.c_void_p),
        ("tag_size", c.c_uint32),
        ("mac", c.c_void_p),
        ("mac_size", c.c_uint32),
        ("aad_total", c.c_uint32),
        ("data_total", c.c_uint64),
        ("flags", c.c_uint32),
    ]


def _crypt(key, nonce, body, *, expected=None):
    require(os.name == "nt" and type(key) is bytes and len(key) == 32)
    require(0 < len(body) <= MAX_FILE - _OVERHEAD)
    lib = c.WinDLL("bcrypt", use_last_error=True)
    pointer, size = c.c_void_p, c.c_uint32
    algorithm, handle = pointer(), pointer()
    opening = lib.BCryptOpenAlgorithmProvider
    opening.argtypes = [c.POINTER(pointer), c.c_wchar_p, c.c_wchar_p, size]
    require(opening(c.byref(algorithm), "AES", None, 0) == 0)
    try:
        mode = c.create_unicode_buffer("ChainingModeGCM")
        setting = lib.BCryptSetProperty
        setting.argtypes = [pointer, c.c_wchar_p, pointer, size, size]
        require(setting(algorithm, "ChainingMode", mode, c.sizeof(mode), 0) == 0)
        generate = lib.BCryptGenerateSymmetricKey
        generate.argtypes = [pointer, c.POINTER(pointer), pointer, size, pointer, size, size]
        require(generate(algorithm, c.byref(handle), None, 0, key, len(key), 0) == 0)
        iv = c.create_string_buffer(nonce, _NONCE)
        aad = c.create_string_buffer(MAGIC)
        tag = c.create_string_buffer(expected if expected is not None else bytes(_TAG), _TAG)
        info = _AuthInfo(
            c.sizeof(_AuthInfo),
            1,
            c.addressof(iv),
            _NONCE,
            c.addressof(aad),
            len(MAGIC),
            c.addressof(tag),
            _TAG,
        )
        out = c.create_string_buffer(len(body))
        written = size()
        call = lib.BCryptDecrypt if expected is not None else lib.BCryptEncrypt
        call.argtypes = [
            pointer,
            pointer,
            size,
            pointer,
            pointer,
            size,
            pointer,
            size,
            c.POINTER(size),
            size,
        ]
        require(
            call(
                handle, body, len(body), c.byref(info), None, 0, out, len(body), c.byref(written), 0
            )
            == 0
        )
        require(written.value == len(body))
        return out.raw, tag.raw
    finally:
        if handle.value:
            lib.BCryptDestroyKey(handle)
        lib.BCryptCloseAlgorithmProvider(algorithm, 0)


def seal(key, payload):
    nonce = secrets.token_bytes(_NONCE)
    body, tag = _crypt(key, nonce, payload)
    return MAGIC + nonce + tag + body


def unseal(key, raw):
    require(_OVERHEAD < len(raw) <= MAX_FILE and raw.startswith(MAGIC))
    nonce = raw[len(MAGIC) : _OVERHEAD - _TAG]
    body, _ = _crypt(key, nonce, raw[_OVERHEAD:], expected=raw[_OVERHEAD - _TAG : _OVERHEAD])
    return body

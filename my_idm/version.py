"""Version utilities for My-IDM.

Provides runtime access to the application version, which is embedded in the
executable at build time via PyInstaller's --version-file option.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _get_version_from_executable() -> str | None:
    """Read FileVersion from the executable's version info (Windows only)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return None

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    GetFileVersionInfoSizeW = kernel32.GetFileVersionInfoSizeW
    GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    GetFileVersionInfoSizeW.restype = wintypes.DWORD

    GetFileVersionInfoW = kernel32.GetFileVersionInfoW
    GetFileVersionInfoW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
    ]
    GetFileVersionInfoW.restype = wintypes.BOOL

    VerQueryValueW = kernel32.VerQueryValueW
    VerQueryValueW.argtypes = [
        wintypes.LPVOID,
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.UINT),
    ]
    VerQueryValueW.restype = wintypes.BOOL

    exe_path = Path(sys.executable).resolve()
    size = GetFileVersionInfoSizeW(str(exe_path), None)
    if not size:
        return None

    buffer = ctypes.create_string_buffer(size)
    if not GetFileVersionInfoW(str(exe_path), 0, size, buffer):
        return None

    root = r"\StringFileInfo\040904B0\FileVersion"
    val_ptr = ctypes.c_void_p()
    val_len = wintypes.UINT()
    if not VerQueryValueW(buffer, root, ctypes.byref(val_ptr), ctypes.byref(val_len)):
        return None

    if val_len and val_ptr:
        version_str = ctypes.wstring_at(val_ptr, val_len.value - 1)
        return version_str

    return None


def get_app_version() -> str:
    """Return the application version string.

    Priority:
    1. Version from executable's embedded version info (Windows, frozen builds)
    2. Version from my_idm.__version__ (source runs, non-Windows frozen)
    """
    if getattr(sys, "frozen", False):
        version = _get_version_from_executable()
        if version:
            return version

    from my_idm import __version__
    return __version__


def get_app_version_tuple() -> tuple[int, ...]:
    """Return the application version as a tuple of integers."""
    version = get_app_version()
    parts = []
    for part in version.split("."):
        try:
            parts.append(int(part))
        except ValueError:
            parts.append(0)
    return tuple(parts)


__all__ = ["get_app_version", "get_app_version_tuple"]

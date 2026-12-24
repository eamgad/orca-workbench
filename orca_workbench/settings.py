"""Where ORCA lives, and the small set of preferences the window remembers.

The search order starts with the install on this machine (C:\\ORCA_7.0), then
PATH, then the usual install folders for the platform. A path picked in the
window is remembered and wins over the search.
"""
from __future__ import annotations

import glob
import os
import shutil
import sys

from PySide6.QtCore import QPoint, QSettings, QSize

ORG_NAME = "ORCA Workbench"
APP_NAME = "orca-workbench"

KEY_ORCA_PATH = "orca/executable"
KEY_LAST_DIR = "files/last_directory"
KEY_RECENT_OUTPUTS = "files/recent_outputs"
KEY_METHOD = "job/method"
KEY_BASIS = "job/basis"
KEY_EXTRA = "job/extra_keywords"
KEY_CHARGE = "job/charge"
KEY_MULTIPLICITY = "job/multiplicity"
KEY_AVOGADRO_PATH = "avogadro/executable"
KEY_AVOGADRO_SOCKET = "avogadro/socket_name"
KEY_STRUCTURE_BACKGROUND = "structure/background"
KEY_WINDOW_SIZE = "window/size"
KEY_WINDOW_POSITION = "window/position"
KEY_CORES = "job/cores"

# ORCA's %maxcore is megabytes per process. The window never asks for more than
# this per process, however much memory the machine has: past it ORCA's own
# allocations are the limit, not the box.
MAXCORE_CEILING_MB = 6000
MAXCORE_FLOOR_MB = 500
# What the window uses when it cannot read the machine's memory at all.
MAXCORE_FALLBACK_MB = 2000

# The 3D structure view's background: a dark slate that keeps every element
# readable, including the grey carbon and the white hydrogen.
DEFAULT_STRUCTURE_BACKGROUND = "#1b1f27"

# Avogadro listens on this name for this window, so it never disturbs an
# Avogadro session the user already has open.
DEFAULT_AVOGADRO_SOCKET = "orca-workbench"

# The install on the user's own machine comes first.
KNOWN_INSTALLS = (r"C:\ORCA_7.0\orca.exe",)


def cpu_count() -> int:
    """How many cores this machine has, at least one."""
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except AttributeError:
        return max(1, os.cpu_count() or 1)
    except OSError:
        return max(1, os.cpu_count() or 1)


def default_cores() -> int:
    """A sane starting number: every core up to eight, never just one."""
    return max(1, min(8, cpu_count()))


def total_memory_mb() -> int | None:
    """This machine's RAM in megabytes, or None when it cannot be read."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            class _MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MemoryStatus()
            status.dwLength = ctypes.sizeof(_MemoryStatus)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return int(status.ullTotalPhys // (1024 * 1024))
        return int(
            os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // (1024 * 1024)
        )
    except (AttributeError, ValueError, OSError):
        return None


def maxcore_for(cores: int, total_mb: int | None = None) -> int:
    """Megabytes per process for this many cores on this machine.

    Four fifths of the RAM split across the processes, kept between the floor
    and the ceiling, so ORCA is never handed a number that would have it swap.
    """
    if cores < 1:
        return MAXCORE_FALLBACK_MB
    total = total_mb if total_mb is not None else total_memory_mb()
    if not total:
        return MAXCORE_FALLBACK_MB
    share = int(0.8 * total / cores)
    return max(MAXCORE_FLOOR_MB, min(MAXCORE_CEILING_MB, share))


def _glob(pattern: str) -> list[str]:
    return sorted(glob.glob(os.path.expanduser(pattern)), reverse=True)


def candidate_paths() -> list[str]:
    """Every place we look for the ORCA executable, in the order we look."""
    found: list[str] = list(KNOWN_INSTALLS)

    on_path = shutil.which("orca") or shutil.which("orca.exe")
    if on_path:
        found.append(on_path)

    if sys.platform.startswith("win"):
        patterns = (
            r"C:\ORCA*\orca.exe",
            r"C:\Program Files\ORCA*\orca.exe",
            r"C:\Program Files (x86)\ORCA*\orca.exe",
            r"C:\Users\*\ORCA*\orca.exe",
            r"C:\orca*\orca.exe",
        )
    elif sys.platform == "darwin":
        patterns = (
            "/Applications/orca*/orca",
            "/opt/orca*/orca",
            os.path.join("~", "Library", "orca*", "orca"),
            os.path.join("~", "orca*", "orca"),
            "/usr/local/bin/orca",
            "/opt/homebrew/bin/orca",
        )
    else:
        patterns = (
            "/opt/orca*/orca",
            "/usr/local/orca*/orca",
            os.path.join("~", "orca*", "orca"),
            "/usr/local/bin/orca",
            "/usr/bin/orca",
        )
    for pattern in patterns:
        for path in _glob(pattern):
            found.append(path)

    seen: set[str] = set()
    ordered: list[str] = []
    for path in found:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        ordered.append(path)
    return ordered


def avogadro_candidates() -> list[str]:
    """Every place we look for the Avogadro 2 executable, in order.

    The Windows path is the one the Avogadro project documents for its
    installer (``%ProgramFiles%\\Avogadro2\\bin\\avogadro2.exe``).
    """
    found: list[str] = []
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

    if sys.platform.startswith("win"):
        found.extend(
            [
                os.path.join(program_files, "Avogadro2", "bin", "avogadro2.exe"),
                os.path.join(program_files, "Avogadro2", "avogadro2.exe"),
                os.path.join(program_files_x86, "Avogadro2", "bin", "avogadro2.exe"),
                r"C:\Avogadro2\bin\avogadro2.exe",
            ]
        )
    elif sys.platform == "darwin":
        found.extend(
            [
                "/Applications/Avogadro2.app/Contents/MacOS/Avogadro2",
                os.path.join("~", "Applications", "Avogadro2.app", "Contents",
                             "MacOS", "Avogadro2"),
            ]
        )
    else:
        found.extend(["/usr/bin/avogadro2", "/usr/local/bin/avogadro2"])

    on_path = shutil.which("avogadro2") or shutil.which("avogadro2.exe")
    if on_path:
        found.append(on_path)

    if sys.platform.startswith("win"):
        patterns = (r"C:\Program Files\Avogadro*\bin\avogadro2.exe",)
    elif sys.platform == "darwin":
        patterns = ("/Applications/Avogadro*.app/Contents/MacOS/Avogadro*",)
    else:
        patterns = (
            "/opt/avogadro*/usr/bin/avogadro2",
            "/opt/*Avogadro*.AppImage",
            os.path.join("~", "Applications", "*Avogadro*.AppImage"),
            os.path.join("~", "avogadro*", "bin", "avogadro2"),
        )
    for pattern in patterns:
        for path in _glob(pattern):
            found.append(path)

    seen: set[str] = set()
    ordered: list[str] = []
    for path in found:
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        ordered.append(path)
    return ordered


def find_avogadro() -> tuple[str | None, list[str]]:
    """The first runnable Avogadro candidate, and everywhere we looked."""
    tried = avogadro_candidates()
    for path in tried:
        if is_runnable(path):
            return path, tried
    return None, tried


def is_runnable(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def find_orca() -> tuple[str | None, list[str]]:
    """The first runnable candidate, and the full list of places we looked."""
    tried = candidate_paths()
    for path in tried:
        if is_runnable(path):
            return path, tried
    return None, tried


def describe_tried(tried: list[str], limit: int = 6) -> str:
    """A short, plain-language list of the places we looked."""
    shown = [path for path in tried if path]
    if not shown:
        return "PATH and the usual install folders"
    head = ", ".join(shown[:limit])
    if len(shown) > limit:
        head += f", and {len(shown) - limit} more"
    return head


class Settings:
    """Thin wrapper over QSettings so the window has one place to look."""

    def __init__(self, settings: QSettings | None = None) -> None:
        self._settings = settings or QSettings(ORG_NAME, APP_NAME)

    def orca_path(self) -> str:
        return str(self._settings.value(KEY_ORCA_PATH, "") or "")

    def set_orca_path(self, path: str) -> None:
        self._settings.setValue(KEY_ORCA_PATH, path)
        self._settings.sync()

    def avogadro_path(self) -> str:
        return str(self._settings.value(KEY_AVOGADRO_PATH, "") or "")

    def set_avogadro_path(self, path: str) -> None:
        self._settings.setValue(KEY_AVOGADRO_PATH, path)
        self._settings.sync()

    def avogadro_socket(self) -> str:
        name = str(self._settings.value(KEY_AVOGADRO_SOCKET, "") or "")
        return name or DEFAULT_AVOGADRO_SOCKET

    def set_avogadro_socket(self, name: str) -> None:
        self._settings.setValue(KEY_AVOGADRO_SOCKET, name or DEFAULT_AVOGADRO_SOCKET)
        self._settings.sync()

    def window_size(self):
        """The size the window was left at, or None the first time."""
        value = self._settings.value(KEY_WINDOW_SIZE, None)
        if isinstance(value, QSize) and value.width() > 0 and value.height() > 0:
            return value
        return None

    def set_window_size(self, size) -> None:
        self._settings.setValue(KEY_WINDOW_SIZE, size)

    def window_position(self):
        value = self._settings.value(KEY_WINDOW_POSITION, None)
        return value if isinstance(value, QPoint) else None

    def set_window_position(self, position) -> None:
        self._settings.setValue(KEY_WINDOW_POSITION, position)

    def structure_background(self) -> str:
        """The colour behind the 3D structure, as #rrggbb."""
        name = str(self._settings.value(KEY_STRUCTURE_BACKGROUND, "") or "")
        return name or DEFAULT_STRUCTURE_BACKGROUND

    def set_structure_background(self, name: str) -> None:
        self._settings.setValue(KEY_STRUCTURE_BACKGROUND,
                                name or DEFAULT_STRUCTURE_BACKGROUND)
        self._settings.sync()

    def last_directory(self) -> str:
        return str(self._settings.value(KEY_LAST_DIR, "") or "")

    def set_last_directory(self, path: str) -> None:
        self._settings.setValue(KEY_LAST_DIR, path)

    def recent_outputs(self) -> list[str]:
        """The ORCA outputs opened most recently, newest first."""
        value = self._settings.value(KEY_RECENT_OUTPUTS, [])
        if isinstance(value, str):
            return [value] if value else []
        return [str(path) for path in (value or []) if str(path)]

    def set_recent_outputs(self, paths) -> None:
        self._settings.setValue(KEY_RECENT_OUTPUTS, [str(path) for path in paths])

    def value(self, key: str, default):
        return self._settings.value(key, default)

    def set_value(self, key: str, value) -> None:
        self._settings.setValue(key, value)

    def sync(self) -> None:
        self._settings.sync()

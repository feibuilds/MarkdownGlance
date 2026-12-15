"""Which modifier keys are held, asked of the operating system.

A click on a preview's text is heard only through the phantom's link
callback, which is given the link and nothing else, and a phantom takes the
press before the view does: neither `drag_select` nor a mousemap binding runs
(ADR 0030). The callback comes on the release, while a Shift or a Ctrl that
made the click is still down, so it is read from the system at that moment.

Each platform's call is the plain one for "what is held now": `XQueryPointer`
on Linux, which is X11 or XWayland for Sublime Text, `CGEventSourceFlagsState`
on macOS and `GetAsyncKeyState` on Windows -- asynchronous, because the plugin
host is not the process the window belongs to. Anything that fails makes the
answer "nothing held", and a click then selects the one block it is on.
"""

import ctypes
from typing import Callable, FrozenSet, Optional

NOTHING: FrozenSet[str] = frozenset()


def _x11() -> Callable[[], FrozenSet[str]]:
    lib = None
    for name in ("libX11.so.6", "libX11.so"):
        try:
            lib = ctypes.CDLL(name)
            break
        except OSError:
            continue
    if lib is None:
        raise OSError("no libX11")
    lib.XOpenDisplay.restype = ctypes.c_void_p
    lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
    lib.XDefaultRootWindow.restype = ctypes.c_ulong
    lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    window = ctypes.POINTER(ctypes.c_ulong)
    number = ctypes.POINTER(ctypes.c_int)
    lib.XQueryPointer.restype = ctypes.c_int
    lib.XQueryPointer.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        window,
        window,
        number,
        number,
        number,
        number,
        ctypes.POINTER(ctypes.c_uint),
    ]
    display = lib.XOpenDisplay(None)
    if not display:
        raise OSError("no X display")
    root = lib.XDefaultRootWindow(display)

    def held() -> FrozenSet[str]:
        root_return, child = ctypes.c_ulong(), ctypes.c_ulong()
        values = [ctypes.c_int() for _ in range(4)]
        mask = ctypes.c_uint()
        lib.XQueryPointer(
            display,
            root,
            ctypes.byref(root_return),
            ctypes.byref(child),
            *(ctypes.byref(value) for value in values),
            ctypes.byref(mask),
        )
        # ShiftMask, ControlMask, Mod1Mask (Alt), Mod4Mask (Super).
        bits = {"shift": 1, "ctrl": 4, "alt": 8, "super": 64}
        return frozenset(key for key, bit in bits.items() if mask.value & bit)

    return held


def _quartz() -> Callable[[], FrozenSet[str]]:
    lib = ctypes.CDLL(
        "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
    )
    lib.CGEventSourceFlagsState.restype = ctypes.c_uint64
    lib.CGEventSourceFlagsState.argtypes = [ctypes.c_int32]
    # kCGEventFlagMaskShift, Control, Alternate, Command.
    bits = {"shift": 1 << 17, "ctrl": 1 << 18, "alt": 1 << 19, "super": 1 << 20}

    def held() -> FrozenSet[str]:
        # kCGEventSourceStateCombinedSessionState
        flags = lib.CGEventSourceFlagsState(0)
        return frozenset(key for key, bit in bits.items() if flags & bit)

    return held


def _win32() -> Callable[[], FrozenSet[str]]:
    user32 = ctypes.WinDLL("user32")  # type: ignore[attr-defined]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    # VK_SHIFT, VK_CONTROL, VK_MENU, VK_LWIN and VK_RWIN.
    keys = {"shift": (0x10,), "ctrl": (0x11,), "alt": (0x12,), "super": (0x5B, 0x5C)}

    def held() -> FrozenSet[str]:
        return frozenset(
            key
            for key, codes in keys.items()
            if any(user32.GetAsyncKeyState(code) & 0x8000 for code in codes)
        )

    return held


READERS = {"linux": _x11, "osx": _quartz, "windows": _win32}


class HeldModifiers:
    """Asks the system for the held modifiers, set up on first use."""

    def __init__(self, platform: str):
        self._platform = platform
        self._read: Optional[Callable[[], FrozenSet[str]]] = None
        self._failed = False

    def __call__(self) -> FrozenSet[str]:
        if self._failed:
            return NOTHING
        try:
            if self._read is None:
                self._read = READERS[self._platform]()
            return self._read()
        except Exception as error:  # noqa: BLE001 - a click still selects
            self._failed = True
            print("MarkdownGlance: modifier keys cannot be read:", repr(error))
            return NOTHING

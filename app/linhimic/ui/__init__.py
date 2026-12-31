"""Linhimic GTK 4 user interface package."""
import ctypes
import ctypes.util
import os

_FONTS_LOADED = False
HEADING_FONT = "Saira ExtraCondensed"


def register_fonts():
    """Register bundled SIL OFL fonts via fontconfig before GTK builds a font map."""
    global _FONTS_LOADED
    if _FONTS_LOADED:
        return
    _FONTS_LOADED = True
    fonts_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    try:
        lib_name = ctypes.util.find_library("fontconfig") or "libfontconfig.so.1"
        fc = ctypes.CDLL(lib_name)
        fc.FcInit()
        fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        fc.FcConfigAppFontAddFile.restype = ctypes.c_int
        for fname in ("SairaExtraCondensed-Light.ttf", "SairaExtraCondensed-Regular.ttf"):
            fpath = os.path.join(fonts_dir, fname)
            if os.path.exists(fpath):
                fc.FcConfigAppFontAddFile(None, fpath.encode("utf-8"))
    except OSError:
        pass

"""Run on Windows, on a laptop that has Nahimic installed (Python 3, no packages):

    python tools/export_windows_tuning.py my-laptop

Reads this laptop's own speaker correction filter through Nahimic's registered
settings interface and saves it as correction.wav for Linhimic. It only calls
functions that read; nothing on the Windows side is changed.

The filter was measured by the laptop's maker, so keep it for your own machine.
"""
import ctypes, os, re, struct, subprocess, sys, uuid
from ctypes import POINTER, WINFUNCTYPE, byref, c_long, c_ubyte, c_void_p, c_wchar_p, cast

SETTING_LEFT, SETTING_RIGHT, RATE = 14, 15, 48000
# positions in the interfaces' method tables, taken from their type library
GET_DEVICE_COUNT, GET_DEVICE, INITIALIZE, DEVICE_HWID, DEVICE_STORE, OPEN_SETTING, GET_FLOATS = 7, 8, 23, 9, 11, 9, 21

ole, aut = ctypes.windll.ole32, ctypes.windll.oleaut32
aut.SysAllocString.restype = aut.SafeArrayCreateVector.restype = c_void_p

def guid(s): return (c_ubyte * 16)(*uuid.UUID(s).bytes_le)
def call(obj, slot, *args):
    types = [c_long if isinstance(a, int) else c_void_p for a in args]
    return WINFUNCTYPE(c_long, c_void_p, *types)(cast(cast(obj, POINTER(c_void_p))[0], POINTER(c_void_p))[slot])(obj, *args) & 0xFFFFFFFF
def floats(store, setting):
    s = c_void_p()
    if call(store, OPEN_SETTING, setting, byref(s)): return []
    buf = (c_ubyte * 16)(); call(s, GET_FLOATS, buf)                 # first call reports the length
    n = struct.unpack_from('<i', buf, 8)[0]
    if not 0 < n <= 16384: return []
    arr = aut.SafeArrayCreateVector(4, 0, n); buf = (c_ubyte * 16)(*struct.pack('<Qi4x', arr, n))
    if call(s, GET_FLOATS, buf): return []
    p = c_void_p(); aut.SafeArrayAccessData(c_void_p(arr), byref(p))
    return list((ctypes.c_float * n).from_address(p.value))

def main(out):
    ids = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_SoundDevice).DeviceID'], capture_output=True, text=True).stdout.upper()
    mine = set(re.findall(r'SUBSYS_[0-9A-F]{8}', ids))
    ole.CoInitializeEx(None, 0)
    ctl = c_void_p()
    if ole.CoCreateInstance(guid('cdf28580-2862-11e9-b56e-0800200c9a66'), None, 1, guid('cdf25e70-2862-11e9-b56e-0800200c9a66'), byref(ctl)):
        sys.exit('Nahimic is not installed here.')
    call(ctl, INITIALIZE, c_void_p(aut.SysAllocString(c_wchar_p('A-Volute.Nahimic'))))
    n = c_long(); call(ctl, GET_DEVICE_COUNT, byref(n))
    for i in range(n.value):
        dev, name, store = c_void_p(), c_void_p(), c_void_p()
        if call(ctl, GET_DEVICE, i, byref(dev)) or call(dev, DEVICE_HWID, byref(name)) or not name.value: continue
        hwid = ctypes.wstring_at(name.value).upper()
        if hwid not in mine or call(dev, DEVICE_STORE, byref(store)): continue
        l, r = floats(store, SETTING_LEFT), floats(store, SETTING_RIGHT)
        if not l or len(l) != len(r): continue
        data = b''.join(struct.pack('<2f', a, b) for a, b in zip(l, r))
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, 'correction.wav'), 'wb') as f:
            f.write(b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' +
                    struct.pack('<IHHIIHH', 16, 3, 2, RATE, RATE * 8, 8, 32) + b'data' + struct.pack('<I', len(data)) + data)
        print(f'{hwid}: saved {len(l)} taps to {os.path.join(out, "correction.wav")}')
        return
    sys.exit('Nahimic has no speaker correction for this laptop: ' + ', '.join(sorted(mine)))

main(sys.argv[1] if len(sys.argv) > 1 else '.')

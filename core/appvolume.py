"""The volume of one program in the Windows volume mixer (Windows Core Audio, ctypes only, no extra package).

Windows keeps an audio session per program with its own volume (the sliders of the volume mixer). The radio
changes only Spotify's, so the game's sound stays as it is (the media volume keys change the whole PC).

    get("spotify.exe")          -> 0.0 .. 1.0, or None when the program has no audio session (not playing yet)
    set_level("spotify.exe", v) -> the level set, or None

The COM interfaces are called through their method tables (IMMDeviceEnumerator, IMMDevice,
IAudioSessionManager2, IAudioSessionEnumerator, IAudioSessionControl2, ISimpleAudioVolume); every pointer is
released again. Every audio session of the program on the default playback device is changed (Spotify may have
more than one).
"""
import sys

available = sys.platform == "win32"

if available:
    import ctypes
    from ctypes import POINTER, byref, c_float, c_int, c_uint, c_void_p, wintypes

    ole32 = ctypes.windll.ole32
    kernel32 = ctypes.windll.kernel32
    HRESULT = ctypes.c_long
    CLSCTX_ALL = 0x17
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        def __init__(self, text: str):
            super().__init__()
            ole32.CLSIDFromString(ctypes.c_wchar_p(text), byref(self))

    CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
    IID_IMMDeviceEnumerator = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    IID_IAudioSessionManager2 = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    IID_IAudioSessionControl2 = GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
    IID_ISimpleAudioVolume = GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")

    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    def method(obj, index: int, *argtypes):
        """The method at `index` of a COM object's table, callable as f(obj, *args) -> HRESULT."""
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)(table[index])

    def release(obj) -> None:
        if obj:
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents[2])(obj)

    def check(hr: int) -> None:
        if hr < 0:
            raise OSError(f"audio: HRESULT 0x{hr & 0xFFFFFFFF:08X}")

    def process_name(pid: int) -> str:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(520)
            buffer = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, byref(size)):
                return buffer.value.replace("/", "\\").rsplit("\\", 1)[-1].lower()
            return ""
        finally:
            kernel32.CloseHandle(handle)

    def volumes(process: str) -> list:
        """ISimpleAudioVolume pointers of every audio session of `process` (the caller releases them)."""
        ole32.CoInitializeEx(None, 0)                  # this thread may already be initialised: fine either way
        enumerator, device, manager, sessions = c_void_p(), c_void_p(), c_void_p(), c_void_p()
        found = []
        try:
            check(ole32.CoCreateInstance(byref(CLSID_MMDeviceEnumerator), None, CLSCTX_ALL,
                                         byref(IID_IMMDeviceEnumerator), byref(enumerator)))
            check(method(enumerator, 4, c_int, c_int, POINTER(c_void_p))(enumerator, 0, 1, byref(device)))   # eRender, eMultimedia
            check(method(device, 3, POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p))(
                device, byref(IID_IAudioSessionManager2), CLSCTX_ALL, None, byref(manager)))
            check(method(manager, 5, POINTER(c_void_p))(manager, byref(sessions)))                         # GetSessionEnumerator
            count = c_int()
            check(method(sessions, 3, POINTER(c_int))(sessions, byref(count)))
            for i in range(count.value):
                control, control2 = c_void_p(), c_void_p()
                try:
                    if method(sessions, 4, c_int, POINTER(c_void_p))(sessions, i, byref(control)) < 0:
                        continue
                    if method(control, 0, POINTER(GUID), POINTER(c_void_p))(control, byref(IID_IAudioSessionControl2), byref(control2)) < 0:
                        continue
                    pid = wintypes.DWORD()
                    if method(control2, 14, POINTER(wintypes.DWORD))(control2, byref(pid)) < 0 or not pid.value:
                        continue
                    if process_name(pid.value) != process.lower():
                        continue
                    volume = c_void_p()
                    if method(control2, 0, POINTER(GUID), POINTER(c_void_p))(control2, byref(IID_ISimpleAudioVolume), byref(volume)) >= 0:
                        found.append(volume)
                finally:
                    release(control2)
                    release(control)
        finally:
            for obj in (sessions, manager, device, enumerator):
                release(obj)
        return found

    def get(process: str):
        found = volumes(process)
        try:
            levels = []
            for volume in found:
                level = c_float()
                if method(volume, 4, POINTER(c_float))(volume, byref(level)) >= 0:
                    levels.append(level.value)
            return round(max(levels), 3) if levels else None
        finally:
            for volume in found:
                release(volume)

    def set_level(process: str, level: float):
        level = min(1.0, max(0.0, level))
        found = volumes(process)
        try:
            for volume in found:
                check(method(volume, 3, c_float, c_void_p)(volume, level, None))
            return round(level, 3) if found else None
        finally:
            for volume in found:
                release(volume)
else:
    def get(process: str):
        return None

    def set_level(process: str, level: float):
        return None

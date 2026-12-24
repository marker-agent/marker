"""윈도 창 기능은 그대로 두고 제목 줄만 가린다 (윈도에서만).

테두리를 아예 뺀 창(frameless)은 부드럽게 뜨기 · 화면 반쪽 붙이기 · Alt+Space 메뉴 ·
작업 표시줄을 비운 최대화가 다 빠진다. 그래서 보통 창으로 만들고, 윈도가 제목 줄 자리를
물을 때(WM_NCCALCSIZE) "없다"고만 답한다. 화면 안의 제목줄(app.html)이 그 자리에 보인다.
"""

import contextlib
import ctypes
import sys

ON = sys.platform == "win32"

WM_WINDOWPOSCHANGING, WM_WINDOWPOSCHANGED = 0x0046, 0x0047
WM_NCCALCSIZE, WM_NCLBUTTONDOWN = 0x0083, 0x00A1
# 가장자리 이름 (app.html의 data-rz) → 윈도의 자리 번호 (HTLEFT …)
EDGES = {"l": 10, "r": 11, "t": 12, "tl": 13, "tr": 14, "b": 15, "bl": 16, "c": 17}

if ON:
    from ctypes import wintypes as w

    _LRESULT = ctypes.c_ssize_t
    _PROC = ctypes.WINFUNCTYPE(
        _LRESULT, w.HWND, w.UINT, w.WPARAM, w.LPARAM, ctypes.c_size_t, ctypes.c_size_t
    )
    _user = ctypes.WinDLL("user32")
    _user.IsZoomed.argtypes = [w.HWND]
    _user.IsIconic.argtypes = [w.HWND]
    _user.GetDpiForWindow.argtypes = [w.HWND]
    _user.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, w.UINT]
    _user.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    _user.MonitorFromWindow.restype = w.HMONITOR
    _user.SetWindowPos.argtypes = [w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT]
    _user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    _user.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    _user.GetAsyncKeyState.restype = ctypes.c_short
    _com = ctypes.WinDLL("comctl32")
    _com.SetWindowSubclass.argtypes = [w.HWND, _PROC, ctypes.c_size_t, ctypes.c_size_t]
    _com.DefSubclassProc.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    _com.DefSubclassProc.restype = _LRESULT

    class _WindowPos(ctypes.Structure):
        _fields_ = [
            ("hwnd", w.HWND),
            ("after", w.HWND),
            *[(n, ctypes.c_int) for n in ("x", "y", "cx", "cy")],
            ("flags", w.UINT),
        ]

    _big: set[int] = set()  # 지금 최대화 · 최소화된 창
    _back: set[int] = set()  # 막 원래 크기로 돌아오는 중인 창

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("cbSize", w.DWORD),
            ("full", w.RECT),
            ("work", w.RECT),
            ("flags", w.DWORD),
        ]

    _user.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(_MonitorInfo)]

    def _maximized_area(hwnd, r) -> None:
        """최대화하면 윈도가 테두리만큼 화면 밖으로 넘긴다. 그만큼 안으로 줄인다."""
        dpi = _user.GetDpiForWindow(hwnd)
        pad = _user.GetSystemMetricsForDpi(92, dpi)  # SM_CXPADDEDBORDER
        x = _user.GetSystemMetricsForDpi(32, dpi) + pad  # SM_CXSIZEFRAME
        y = _user.GetSystemMetricsForDpi(33, dpi) + pad  # SM_CYSIZEFRAME
        r.left, r.right = r.left + x, r.right - x
        r.top, r.bottom = r.top + y, r.bottom - y
        info = _MonitorInfo(cbSize=ctypes.sizeof(_MonitorInfo))
        if _user.GetMonitorInfoW(_user.MonitorFromWindow(hwnd, 2), ctypes.byref(info)):
            f = info.full
            # 화면을 꽉 채우면 자동으로 숨는 작업 표시줄이 못 올라온다. 한 줄 비운다
            if (r.left, r.top, r.right, r.bottom) == (f.left, f.top, f.right, f.bottom):
                r.bottom -= 1

    @_PROC
    def _proc(hwnd, msg, wp, lp, _id, _data):
        if msg == WM_NCCALCSIZE and wp:
            if _user.IsZoomed(hwnd):
                _maximized_area(hwnd, ctypes.cast(lp, ctypes.POINTER(w.RECT))[0])
            return 0
        if msg == WM_WINDOWPOSCHANGING and hwnd in _back:
            # WinForms가 없는 제목 줄 높이를 더해 창을 키우려 한다. 크기 · 자리를 그대로 둔다
            ctypes.cast(lp, ctypes.POINTER(_WindowPos))[0].flags |= 0x0001 | 0x0002
        if msg == WM_WINDOWPOSCHANGED and hwnd not in _back:
            if _user.IsZoomed(hwnd) or _user.IsIconic(hwnd):
                _big.add(hwnd)
            elif hwnd in _big:
                _big.discard(hwnd)
                _back.add(hwnd)
                try:
                    return _com.DefSubclassProc(hwnd, msg, wp, lp)
                finally:
                    _back.discard(hwnd)
        return _com.DefSubclassProc(hwnd, msg, wp, lp)


def hide_caption(hwnd: int) -> None:
    """이 창의 제목 줄 · 테두리 자리를 없앤다. 창을 만든 스레드에서 불러야 한다."""
    if not _com.SetWindowSubclass(hwnd, _proc, 1, 0):
        raise OSError("SetWindowSubclass")
    # 크기 · 자리 · 순서는 그대로, 테두리만 다시 계산 (SWP_FRAMECHANGED)
    _user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x20)


def attach(window) -> None:
    """pywebview 창이 보이기 직전(before_show)에 부른다."""
    form = window.native
    hide_caption(form.Handle.ToInt64())

    def ready(_sender, args):
        # 화면의 app-region: drag를 진짜 제목 줄로 (끌기 · 두 번 누르기 · 오른쪽 메뉴를 윈도가 함)
        with contextlib.suppress(Exception):  # 옛 WebView2에는 없음: 전처럼 화면이 끈다
            if args.IsSuccess:
                core = form.browser.webview.CoreWebView2
                core.Settings.IsNonClientRegionSupportEnabled = True

    form.browser.webview.CoreWebView2InitializationCompleted += ready


def show(window, *, maximized: bool) -> None:
    """최대화 · 되돌리기. 윈도에 바로 시킨다 (WinForms를 거치면 되돌릴 때 창이 커진다)."""
    from System import Action

    form = window.native
    hwnd = form.Handle.ToInt64()
    form.BeginInvoke(Action(lambda: _user.ShowWindow(hwnd, 3 if maximized else 9)))


def drag_edge(window, edge: str) -> None:
    """가장자리를 누르면 그때부터 크기 조절은 윈도가 한다."""
    from System import Action

    form = window.native
    hwnd, where = form.Handle.ToInt64(), EDGES[edge]

    def go():
        left = 0x02 if _user.GetSystemMetrics(23) else 0x01  # 왼손잡이 마우스
        if _user.GetAsyncKeyState(left) >= 0:
            return  # 벌써 뗐으면 시작하지 않는다 (창이 마우스에 붙어 버림)
        at = w.POINT()
        _user.GetCursorPos(ctypes.byref(at))
        _user.ReleaseCapture()
        lp = (at.y & 0xFFFF) << 16 | (at.x & 0xFFFF)
        _user.PostMessageW(hwnd, WM_NCLBUTTONDOWN, where, lp)

    form.BeginInvoke(Action(go))

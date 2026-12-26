"""Crisp anti-aliased click-through overlay using Win32 UpdateLayeredWindow + Pillow RGBA."""
import ctypes, logging, math, time
from ctypes import wintypes
from PIL import Image, ImageDraw, ImageFont

ACCENT = (252, 163, 17)
NAVY = (20, 33, 61)
WHITE = (255, 255, 255)

WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_POPUP = 0x80000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
ULW_ALPHA, AC_SRC_OVER, AC_SRC_ALPHA = 2, 0, 1
WDA_EXCLUDEFROMCAPTURE = 0x11

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
    ]

class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

class SIZE(ctypes.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD),
    ]

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wintypes.HWND
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.UpdateLayeredWindow.argtypes = [
    wintypes.HWND, wintypes.HDC, ctypes.POINTER(POINT), ctypes.POINTER(SIZE),
    wintypes.HDC, ctypes.POINTER(POINT), wintypes.COLORREF, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD,
]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.CreateDIBSection.argtypes = [
    wintypes.HDC, ctypes.POINTER(BITMAPINFOHEADER), wintypes.UINT,
    ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
]
gdi32.CreateDIBSection.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]

_CLASS_NAME = "DeskPilotAlphaOverlay"
_WNDPROC = WNDPROC(lambda h, m, w, l: user32.DefWindowProcW(h, m, w, l))
_REGISTERED = False

def _font(size):
    for name in ("segoeuib.ttf", "arialbd.ttf", "seguisb.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default()

def _rgba_to_premul_bgra(img):
    """Pillow RGBA -> premultiplied BGRA bytes suitable for UpdateLayeredWindow."""
    r, g, b, a = img.convert("RGBa").split()
    return Image.merge("RGBA", (b, g, r, a)).tobytes()

def render_frame(action, region, progress=0.0, alpha=1.0):
    """Render a supersampled (2x) anti-aliased RGBA overlay frame for `action` inside `region`."""
    left, top, width, height = region
    ss = 2 if width * height <= 900_000 else 1
    img = Image.new("RGBA", (width * ss, height * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fade = max(0.0, min(1.0, alpha))
    x = (action["x"] - left) * ss
    y = (action["y"] - top) * ss
    t = action["type"]
    if t == "label":
        note = str(action.get("note", "")).strip()[:120]
        if note:
            font = _font(32)
            tx0, ty0, tx1, ty1 = d.textbbox((0, 0), note, font=font)
            tw, th = tx1 - tx0, ty1 - ty0
            pad_x, pad_y = 26, 14
            cx = (width * ss) // 2
            bx0 = max(12, cx - (tw // 2) - pad_x)
            by0 = max(12, (height * ss - th - pad_y * 2) // 2)
            d.rounded_rectangle((bx0, by0, bx0 + tw + pad_x * 2, by0 + th + pad_y * 2),
                                radius=18, fill=(*NAVY, int(238 * fade)),
                                outline=(*ACCENT, int(245 * fade)), width=4)
            d.text((bx0 + pad_x - tx0, by0 + pad_y - ty0), note, font=font, fill=(*WHITE, int(255 * fade)))
    elif t == "highlight":
        w, h = max(8, action.get("w", 40)) * ss, max(8, action.get("h", 40)) * ss
        d.rounded_rectangle((x, y, x + w, y + h), radius=14,
                            fill=(*ACCENT, int(36 * fade)),
                            outline=(*ACCENT, int(245 * fade)), width=7)
        note = str(action.get("note", "")).strip()
        if note:
            font = _font(30)
            tx0, ty0, tx1, ty1 = d.textbbox((0, 0), note, font=font)
            tw, th = tx1 - tx0, ty1 - ty0
            pad_x, pad_y = 18, 10
            bx = max(8, min(width * ss - tw - pad_x * 2 - 8, x))
            by = y - th - pad_y * 2 - 12 if y > th + pad_y * 2 + 16 else y + h + 12
            d.rounded_rectangle((bx, by, bx + tw + pad_x * 2, by + th + pad_y * 2),
                                radius=12, fill=(*NAVY, int(230 * fade)),
                                outline=(*ACCENT, int(220 * fade)), width=3)
            d.text((bx + pad_x - tx0, by + pad_y - ty0), note, font=font, fill=(*WHITE, int(255 * fade)))
    else:
        # Animated expanding click ripple + crisp center ring.
        r = int((18 + 30 * progress) * ss)
        ring_a = int(245 * fade * (1.0 - 0.55 * progress))
        d.ellipse((x - r, y - r, x + r, y + r), outline=(*ACCENT, ring_a), width=6)
        inner = 7 * ss
        d.ellipse((x - inner, y - inner, x + inner, y + inner), fill=(*ACCENT, int(210 * fade)))
        if t == "drag":
            x2 = (action["x2"] - left) * ss
            y2 = (action["y2"] - top) * ss
            d.line((x, y, x2, y2), fill=(*ACCENT, int(235 * fade)), width=7)
            angle = math.atan2(y2 - y, x2 - x)
            head = 26 * ss
            p1 = (x2 - head * math.cos(angle - 0.45), y2 - head * math.sin(angle - 0.45))
            p2 = (x2 - head * math.cos(angle + 0.45), y2 - head * math.sin(angle + 0.45))
            d.polygon([(x2, y2), p1, p2], fill=(*ACCENT, int(245 * fade)))
    return img if ss == 1 else img.resize((width, height), Image.Resampling.LANCZOS)

class Overlay:
    """Must be driven from the Tk main thread (uses root.after for smooth animations)."""
    def __init__(self, root):
        global _REGISTERED
        self.root = root
        self.hwnd = None
        self._timer = None
        try:
            hinst = kernel32.GetModuleHandleW(None)
            if not _REGISTERED:
                wc = WNDCLASSW()
                wc.lpfnWndProc = _WNDPROC
                wc.hInstance = hinst
                wc.lpszClassName = _CLASS_NAME
                user32.RegisterClassW(ctypes.byref(wc))
                _REGISTERED = True
            ex = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST
            self.hwnd = user32.CreateWindowExW(ex, _CLASS_NAME, "", WS_POPUP, 0, 0, 1, 1, None, None, hinst, None)
            if self.hwnd:
                user32.SetWindowDisplayAffinity(self.hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception as e:
            logging.warning("Alpha overlay unavailable: %s", e)
            self.hwnd = None

    def _compute_region(self, action, monitor):
        left, top, width, height = monitor
        pad = 96
        if action["type"] == "label":
            lw = min(width - 40, max(260, len(str(action.get("note", ""))) * 12 + 80))
            lh = 76
            return (left + (width - lw) // 2, top + 120, lw, lh)
        if action["type"] == "highlight":
            x0 = action["x"] - pad
            y0 = action["y"] - pad - 56
            x1 = action["x"] + action.get("w", 40) + pad + 320
            y1 = action["y"] + action.get("h", 40) + pad + 56
        elif action["type"] == "drag":
            x0 = min(action["x"], action["x2"]) - pad
            y0 = min(action["y"], action["y2"]) - pad
            x1 = max(action["x"], action["x2"]) + pad
            y1 = max(action["y"], action["y2"]) + pad
        else:
            x0, y0 = action["x"] - pad, action["y"] - pad
            x1, y1 = action["x"] + pad, action["y"] + pad
        x0 = max(left, int(x0))
        y0 = max(top, int(y0))
        x1 = min(left + width, int(x1))
        y1 = min(top + height, int(y1))
        return (x0, y0, max(16, x1 - x0), max(16, y1 - y0))

    def _present(self, img, region):
        if not self.hwnd:
            return
        left, top, width, height = region
        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = width
        bmi.biHeight = -height  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        screen_dc = user32.GetDC(None)
        mem_dc = gdi32.CreateCompatibleDC(screen_dc)
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(screen_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        try:
            if not hbmp or not bits.value:
                return
            data = _rgba_to_premul_bgra(img)
            ctypes.memmove(bits.value, data, len(data))
            old = gdi32.SelectObject(mem_dc, hbmp)
            pt_dst, pt_src, size = POINT(left, top), POINT(0, 0), SIZE(width, height)
            blend = BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            user32.UpdateLayeredWindow(self.hwnd, screen_dc, ctypes.byref(pt_dst), ctypes.byref(size),
                                       mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA)
            gdi32.SelectObject(mem_dc, old)
        finally:
            if hbmp:
                gdi32.DeleteObject(hbmp)
            gdi32.DeleteDC(mem_dc)
            user32.ReleaseDC(None, screen_dc)

    def show(self, action, monitor, hold_ms=None):
        self.clear()
        if not self.hwnd:
            return
        region = self._compute_region(action, monitor)
        duration = hold_ms if hold_ms is not None else (5000 if action["type"] == "label" else (3800 if action["type"] == "highlight" else 650))
        fade_ms = 320
        start = time.monotonic()

        def tick():
            elapsed = (time.monotonic() - start) * 1000
            if elapsed >= duration:
                self.clear()
                return
            progress = min(1.0, elapsed / (520 if action["type"] != "highlight" else duration))
            alpha = 1.0 if elapsed < duration - fade_ms else (duration - elapsed) / fade_ms
            self._present(render_frame(action, region, progress=progress, alpha=alpha), region)
            self._timer = self.root.after(28, tick)

        tick()

    def clear(self):
        if self._timer:
            try:
                self.root.after_cancel(self._timer)
            except Exception:
                pass
            self._timer = None
        if self.hwnd:
            user32.ShowWindow(self.hwnd, SW_HIDE)

    def close(self):
        self.clear()
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = None

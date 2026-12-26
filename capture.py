import base64, contextlib, ctypes, glob, io, os, shutil, time
from ctypes import wintypes
import mss
from PIL import Image, ImageDraw
import core

try:
    import uiautomation as auto
except ImportError:
    auto = None
user32 = ctypes.windll.user32

def thread_context():
    return auto.UIAutomationInitializerInThread() if auto else contextlib.nullcontext()

def active_title():
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buf, 512)
    return buf.value

def monitors():
    with mss.mss() as s:
        return [(m["left"], m["top"], m["width"], m["height"]) for m in s.monitors[1:]]

def active_monitor():
    r = wintypes.RECT()
    user32.GetWindowRect(user32.GetForegroundWindow(), ctypes.byref(r))
    return core.pick_monitor(monitors(), os.getenv("MONITOR") or "auto", ((r.left + r.right) // 2, (r.top + r.bottom) // 2))

def grab(monitor):
    with mss.mss() as s:
        raw = s.grab(dict(zip(("left", "top", "width", "height"), monitor)))
    return Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

def screenshot(monitor, max_width=1280):
    img = grab(monitor)
    scale = min(1, max_width / img.width)
    return img.resize((round(img.width * scale), round(img.height * scale))), scale

def zoom_screenshot(region, max_width=1280):
    """Capture a sub-region at native (or gently upscaled) resolution for dense UI clicks."""
    img = grab(region)
    scale = min(max_width / img.width, 2.0 if img.width <= 480 else 1.0)
    if scale != 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.Resampling.LANCZOS)
    return img, scale

def blocked_boxes(monitor, scale, exclude_hwnd=0):
    """Find visible BLOCKLIST windows overlapping `monitor` as screenshot-pixel (x, y, w, h) boxes."""
    left, top, width, height = monitor
    boxes = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if hwnd == exclude_hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        title = buf.value.strip()
        if not title or not core.blocked(title, os.environ):
            return True
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        x0, y0 = max(left, r.left), max(top, r.top)
        x1, y1 = min(left + width, r.right), min(top + height, r.bottom)
        if x1 > x0 and y1 > y0:
            boxes.append((int((x0 - left) * scale), int((y0 - top) * scale),
                          int((x1 - x0) * scale), int((y1 - y0) * scale)))
        return True
    user32.EnumWindows(visit, 0)
    return boxes

def draw_marks(img, elements):
    """Draw compact outlined corner badges on the model's copy (never the real screen)."""
    base = img.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    iw, ih = base.size
    for n, (_, _, x, y, w, h) in enumerate(elements, 1):
        d.rectangle((x, y, x + w, y + h), outline=(252, 163, 17, 170), width=1)
        label = str(n)
        tx0, ty0, tx1, ty1 = d.textbbox((0, 0), label)
        bw, bh = (tx1 - tx0) + 6, (ty1 - ty0) + 4
        bx = max(0, min(iw - bw, x))
        by = y - bh if y >= bh else max(0, min(ih - bh, y))
        d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=3, fill=(20, 33, 61, 220), outline=(252, 163, 17, 245), width=1)
        d.text((bx + 3 - tx0, by + 2 - ty0), label, fill=(255, 255, 255, 255))
    img.paste(Image.alpha_composite(base, layer).convert("RGB"))

def encode(img):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()

def save_shot(folder, step, img, note):
    os.makedirs(folder, exist_ok=True)
    for old in sorted(glob.glob("logs/run_*"))[:-5]:
        shutil.rmtree(old, ignore_errors=True)
    copy = img.copy()
    ImageDraw.Draw(copy).text((8, 8), note[:180], fill="red")
    copy.thumbnail((800, 800))
    copy.save(f"{folder}/step_{step:02}.jpg")

INTERACTIVE = {f"{n}Control" for n in "Button Edit Hyperlink MenuItem CheckBox RadioButton ComboBox ListItem TabItem".split()}

def scan_ui(scale, monitor, limit=60):
    """Return (elements, selectors, password_boxes) in screenshot pixels from a single UIA walk."""
    found, selectors, pw_boxes = [], [], []
    left, top, width, height = monitor
    if not auto:
        return found, selectors, pw_boxes
    try:
        for n, (c, _) in enumerate(auto.WalkControl(auto.GetForegroundControl(), maxDepth=12)):
            if n >= 800:
                break
            if c.IsOffscreen or not c.IsEnabled:
                continue
            r = c.BoundingRectangle
            if r.width() <= 0 or r.height() <= 0:
                continue
            if not (left <= r.xcenter() < left + width and top <= r.ycenter() < top + height):
                continue
            box = tuple(int(v * scale) for v in (r.left - left, r.top - top, r.width(), r.height()))
            try:
                if getattr(c, "IsPassword", False):
                    pw_boxes.append(box)
                    continue
            except Exception:
                pass
            if len(found) < limit and c.ControlTypeName in INTERACTIVE:
                name = (c.Name or "")[:60]
                aid = (getattr(c, "AutomationId", "") or "")[:60]
                found.append((c.ControlTypeName, name, *box))
                selectors.append({"control_type": c.ControlTypeName, "name": name, "automation_id": aid})
    except Exception:
        pass
    return found, selectors, pw_boxes

def elements(scale, monitor, limit=60):
    return scan_ui(scale, monitor, limit)[0]

def _find_control(name, automation_id=""):
    if not auto:
        raise RuntimeError("uiautomation is not installed")
    needle = str(name or "").strip().lower()
    aid_needle = str(automation_id or "").strip().lower()
    fallback = None
    for n, (c, _) in enumerate(auto.WalkControl(auto.GetForegroundControl(), maxDepth=14)):
        if n >= 1000:
            break
        if c.IsOffscreen or not c.IsEnabled:
            continue
        if aid_needle and (getattr(c, "AutomationId", "") or "").lower() == aid_needle:
            return c
        cname = (c.Name or "").strip().lower()
        if needle and cname == needle:
            return c
        if needle and fallback is None and needle in cname and c.ControlTypeName in INTERACTIVE:
            fallback = c
    return fallback

def uia_invoke(name, automation_id=""):
    """Invoke a UIA control directly without moving the mouse cursor."""
    ctrl = _find_control(name, automation_id)
    if ctrl is None:
        return f"failed: UIA control not found ({name!r})"
    for pat_name, method in (("GetInvokePattern", "Invoke"), ("GetTogglePattern", "Toggle"), ("GetSelectionItemPattern", "Select")):
        getter = getattr(ctrl, pat_name, None)
        if not getter:
            continue
        try:
            pat = getter()
            if pat:
                getattr(pat, method)()
                return f"ok: invoked {ctrl.Name or name} ({method})"
        except Exception:
            continue
    return f"failed: {ctrl.Name or name} does not support Invoke/Toggle/Select"

def uia_set_value(name, text, automation_id=""):
    """Set a UIA input control's value directly without moving the mouse or clobbering clipboard."""
    ctrl = _find_control(name, automation_id)
    if ctrl is None:
        return f"failed: UIA control not found ({name!r})"
    try:
        if getattr(ctrl, "IsPassword", False):
            return "failed: refusing background set_value on password field"
    except Exception:
        pass
    getter = getattr(ctrl, "GetValuePattern", None)
    pat = getter() if getter else None
    if not pat:
        return f"failed: {ctrl.Name or name} does not support ValuePattern"
    pat.SetValue(str(text))
    return f"ok: set value on {ctrl.Name or name}"

def element_at(x, y):
    try:
        return auto.ControlFromPoint(x, y).Name or ""
    except Exception:
        return ""

def focused_name():
    try:
        return auto.GetFocusedControl().Name or ""
    except Exception:
        return ""

def thumb(monitor):
    return grab(monitor).resize((160, 90)).convert("L").tobytes()

def wait_change(before, monitor, stop, timeout):
    end = time.time() + timeout
    while time.time() < end and not stop.is_set():
        if core.changed(before, thumb(monitor)):
            return True
        stop.wait(0.05)
    return False

import ctypes, os, time
import pyperclip
from ctypes import wintypes
import pyautogui
from pynput.keyboard import Controller
from pynput.mouse import Button, Controller as Mouse

pyautogui.PAUSE = 0.1
user32 = ctypes.windll.user32
keyboard = Controller()
mouse = Mouse()
POINTER = {"click", "double_click", "right_click", "move", "drag", "scroll"}

def focus_handle(hwnd):
    """Attach to the foreground thread so Windows allows the switch; tap Alt as a fallback."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    me = ctypes.windll.kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    user32.AttachThreadInput(me, other, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(me, other, False)
    if user32.GetForegroundWindow() != hwnd:
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)
    return user32.GetForegroundWindow() == hwnd

def _enum_windows(exclude_hwnd=0):
    items = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if hwnd == exclude_hwnd or not user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        title = buf.value.strip()
        if title:
            items.append((hwnd, title))
        return True
    user32.EnumWindows(visit, 0)
    return items

def list_windows(exclude_hwnd=0, limit=40):
    seen, titles = set(), []
    for _, title in _enum_windows(exclude_hwnd):
        if title not in seen:
            seen.add(title)
            titles.append(title[:120])
            if len(titles) >= limit:
                break
    return titles

def focus(title):
    if not title:
        return "no window title given"
    needle = title.lower()
    for hwnd, name in _enum_windows():
        if needle in name.lower():
            return "ok" if focus_handle(hwnd) else "failed: could not focus window"
    return f"no window matching {title!r}"

def get_clipboard(limit=4000):
    try:
        text = pyperclip.paste()
    except pyperclip.PyperclipException as e:
        return f"failed: clipboard unavailable ({e})"
    if not text:
        return "(clipboard empty)"
    if len(text) > limit:
        return text[:limit] + f"\n... (truncated from {len(text)} chars)"
    return text

def execute(a, stop):
    t = a["type"]
    if t in POINTER:
        mouse.position = (a["x"], a["y"])  # pynput handles negative multi-monitor coordinates
        time.sleep(0.05)
    if t == "click": mouse.click(Button.left)
    elif t == "double_click": mouse.click(Button.left, 2)
    elif t == "right_click": mouse.click(Button.right)
    elif t == "move": pass
    elif t == "drag":
        mouse.press(Button.left)
        try:
            for i in range(1, 11):
                if stop.is_set():
                    return "stopped"
                mouse.position = (a["x"] + (a["x2"] - a["x"]) * i // 10, a["y"] + (a["y2"] - a["y"]) * i // 10)
                if stop.wait(0.03):
                    return "stopped"
        finally:
            mouse.release(Button.left)
    elif t == "scroll": mouse.scroll(0, int(a["amount"]))  # positive = up
    elif t in ("open_app", "open_url"):
        os.startfile(a["url"] if t == "open_url" else a["name"])
    elif t == "type":
        if len(a["text"]) > 80:
            try:
                old = pyperclip.paste()
                pyperclip.copy(a["text"])
                pyautogui.hotkey("ctrl", "v")
                stop.wait(0.3)
                pyperclip.copy(old)
                return "ok"
            except pyperclip.PyperclipException:
                pass  # fall back to typing
        for ch in a["text"]:
            if stop.is_set(): return "stopped"
            keyboard.type(ch)
    elif t == "hotkey": pyautogui.hotkey(*a["keys"])
    elif t == "wait": stop.wait(min(float(a["seconds"]), 10))
    elif t == "focus": return focus(a["title"])
    else: raise ValueError(f"unknown action {t}")
    return "ok"

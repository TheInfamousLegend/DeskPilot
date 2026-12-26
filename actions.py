import ctypes, json, os, shutil, subprocess, time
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

def focus_handle(hwnd, restore=False):
    """Attach to the foreground thread so Windows allows the switch; tap Alt as a fallback."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    if restore and user32.IsIconic(hwnd):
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
            return "ok" if focus_handle(hwnd, restore=True) else "failed: could not focus window"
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

def _find_chrome_exe():
    for candidate in (
        shutil.which("chrome"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None

def resolve_chrome_profile(wanted):
    """Resolve a profile display name, Google account name, or folder ('Profile 2') via Chrome Local State."""
    needle = str(wanted or "").strip().lower()
    if not needle:
        return None
    ls = os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data\Local State")
    if not os.path.isfile(ls):
        return wanted
    with open(ls, "r", encoding="utf-8") as f:
        info = (json.load(f).get("profile") or {}).get("info_cache") or {}
    # 1) Exact folder match, 2) exact display name, 3) substring on display or account name.
    for folder in info:
        if folder.lower() == needle:
            return folder
    for folder, meta in info.items():
        if (meta.get("name") or "").strip().lower() == needle:
            return folder
    for folder, meta in info.items():
        hay = f"{meta.get('name') or ''} {meta.get('gaia_name') or ''}".lower()
        if needle in hay:
            return folder
    return None

def find_start_menu_app(wanted):
    """Find any installed Windows app shortcut (.lnk) matching `wanted` (exact then substring)."""
    needle = str(wanted or "").strip().lower().removesuffix(".exe")
    if not needle:
        return None
    roots = [
        os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs"),
        os.path.expandvars(r"%ProgramData%\Microsoft\Windows\Start Menu\Programs"),
    ]
    exact, partial = None, None
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _, files in os.walk(root):
            for fn in files:
                if not fn.lower().endswith(".lnk"):
                    continue
                stem = fn[:-4].strip().lower()
                if "uninstall" in stem:
                    continue
                full = os.path.join(dirpath, fn)
                if stem == needle:
                    exact = full
                    break
                if partial is None and needle in stem:
                    partial = full
            if exact:
                break
        if exact:
            break
    return exact or partial

def _glide_to(tx, ty, stop, steps=8, step_s=0.015):
    """Move the cursor smoothly to (tx, ty) via SetCursorPos so hover states trigger and motion is visible."""
    sx, sy = mouse.position
    for i in range(1, steps + 1):
        if stop.is_set():
            return False
        t = i / steps
        eased = 1 - (1 - t) ** 3  # cubic ease-out
        nx = round(sx + (tx - sx) * eased)
        ny = round(sy + (ty - sy) * eased)
        user32.SetCursorPos(nx, ny)
        stop.wait(step_s)
    user32.SetCursorPos(int(tx), int(ty))
    return True

def execute(a, stop):
    t = a["type"]
    if t in POINTER:
        if not _glide_to(a["x"], a["y"], stop):
            return "stopped"
        stop.wait(0.05)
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
    elif t == "open_app" and a["name"].lower().removesuffix(".exe") == "chrome" and a.get("profile"):
        chrome = _find_chrome_exe()
        if not chrome:
            return "failed: chrome.exe not found"
        folder = resolve_chrome_profile(a["profile"])
        if not folder:
            return f"failed: Chrome profile {a['profile']!r} not found"
        subprocess.Popen([chrome, f"--profile-directory={folder}"])
        return f"ok: opened Chrome ({folder})"
    elif t == "open_app":
        try:
            os.startfile(a["name"])
        except OSError:
            lnk = find_start_menu_app(a["name"])
            if not lnk:
                return f"failed: no installed app found matching {a['name']!r}"
            os.startfile(lnk)
            return f"ok: opened {os.path.basename(lnk)[:-4]}"
    elif t == "open_url" and a.get("profile"):
        chrome = _find_chrome_exe()
        folder = resolve_chrome_profile(a["profile"]) if chrome else None
        if chrome and folder:
            subprocess.Popen([chrome, f"--profile-directory={folder}", a["url"]])
            return f"ok: opened {a['url']} in Chrome ({folder})"
        os.startfile(a["url"])
    elif t == "media_key":
        vk = {"mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}.get(a.get("key"))
        if not vk:
            raise ValueError(f"unknown media key {a.get('key')!r}")
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
    elif t == "open_url":
        os.startfile(a["url"])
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

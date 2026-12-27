"""Pure logic with no Windows imports, so test_local.py can check it offline."""
import json, math, os, re
from urllib.parse import urlsplit

ALIASES = {"control": "ctrl", "super": "win", "meta": "win", "command": "win", "cmd": "win",
           "windows": "win", "return": "enter", "escape": "esc", "del": "delete", "option": "alt"}
NEEDS = {
    "click": "x y", "double_click": "x y", "right_click": "x y", "move": "x y", "drag": "x y x2 y2",
    "scroll": "x y amount", "type": "text", "hotkey": "keys", "wait": "seconds", "focus": "title",
    "highlight": "x y w h", "done": "", "click_mark": "mark", "open_app": "name", "open_url": "url",
    "list_windows": "", "get_clipboard": "", "zoom": "x y w h",
    "label": "note", "media_key": "key",
    # v5 background UIA, browser CDP, hybrid native tools, MCP, undo
    "uia_invoke": "name", "uia_set_value": "name text",
    "browser_tabs": "", "browser_click": "selector", "browser_fill": "selector text", "browser_open": "url",
    "file_ops": "op path", "shell_read": "command",
    "mcp_list": "", "mcp_call": "server tool", "undo_last": "",
}
SAFE_APPS = {"notepad", "calc", "explorer", "mspaint", "chrome", "msedge", "firefox", "winword", "excel", "powerpnt", "code", "spotify"}
SAFE_SITES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "reddit": "https://www.reddit.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "twitch": "https://www.twitch.tv",
    "netflix": "https://www.netflix.com",
    "discord": "https://discord.com/app",
}
MEDIA_KEYS = {"mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}
KNOWN_FOLDERS = {"downloads": "Downloads", "desktop": "Desktop", "documents": "Documents", "pictures": "Pictures", "music": "Music", "videos": "Videos"}
SHELL_APPS = {"powershell", "pwsh", "cmd", "bash", "wsl", "wt", "terminal", "python", "python3", "py", "regedit", "mmc", "mshta", "wscript", "cscript"}
MODES = {"turbo": "TURBO", "guide": "GUIDE_ME", "dry": "DRY_RUN", "tts": "TTS", "watch": "TRIGGERS", "live": "LIVE_MODE"}
SLASH = {"new", "stop", "pause", "save", "run", "run-ai", "undo", "triggers", "settings", "clear", *MODES}
MODS = {"alt": 1, "ctrl": 2, "shift": 4, "win": 8}
KEYS = {"space": 0x20, "tab": 9, "enter": 13, "esc": 27, "backspace": 8, **{f"f{i}": 0x6F + i for i in range(1, 13)}}
BATCHABLE = {"focus", "hotkey", "type", "wait"}
REPLAYABLE = {"open_app", "open_url", "focus", "hotkey", "wait", "uia_invoke", "uia_set_value", "browser_open", "browser_click", "browser_fill", "file_ops"}
FILE_OPS = {"list", "read", "mkdir", "move", "rename", "write", "delete"}
RISKY = re.compile(r"\b(delete|remove|erase|format|uninstall|install|send|submit|post|publish|pay|buy|purchase|order|confirm|transfer|shut ?down|restart|empty|overwrite|replace|sign out)\b", re.I)
COMMANDS = re.compile(r"\b(rm|del|rmdir|format|shutdown|reg|diskpart|taskkill|curl|wget|iwr|iex|invoke-expression|start-process|powershell|cmd|pip3?|pipx|npm|npx|yarn|pnpm|winget|choco|scoop|chmod|chown|icacls|takeown|schtasks|msiexec|net user|sc (create|delete|stop)|git (push|reset|clean))\b", re.I)
SENSITIVE = re.compile(r"password|passcode|card number|\bcvv\b|\bcvc\b|\bpin\b|\bssn\b|social insurance|api[_ -]?key|secret[_ -]?key|private[_ -]?key|bearer\s+\S+", re.I)
SECRET_VALUES = re.compile(r"(sk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,}|(?i:bearer)\s+[A-Za-z0-9._~+/=-]{16,})")
TERMINALS = ("powershell", "command prompt", "cmd.exe", "terminal", "bash")
SYSTEM_DIRS = ("c:\\windows", "c:\\program files", "c:\\program files (x86)", "c:\\programdata", "/etc", "/bin", "/sbin", "/usr", "/system")
# Exact commands only, run without a shell. Nothing the model writes is ever interpreted.
SHELL_COMMANDS = {
    "whoami": ["whoami"], "hostname": ["hostname"], "tasklist": ["tasklist"], "date": [],
    "git status": ["git", "status"], "git log": ["git", "log", "--oneline", "-20"],
    "git diff": ["git", "diff", "--no-ext-diff", "--no-textconv"], "git branch": ["git", "branch", "--list"],
    "python --version": ["python", "--version"], "py --version": ["py", "--version"],
    "node --version": ["node", "--version"], "npm --version": ["npm", "--version"],
}
# Files that usually hold secrets: reading or listing them always asks.
SECRET_PATHS = re.compile(r"(^|/)(\.env[^/]*|\.ssh|\.aws|\.azure|\.gnupg|\.git-credentials|\.netrc|appdata|mcp_servers\.json|id_(rsa|ed25519|ecdsa)[^/]*|credentials[^/]*|[^/]*\.(pem|key|pfx|kdbx))(/|$)")
PRICING = {  # USD per 1M tokens: (input, output, cache_read, cache_write)
    "claude-sonnet-5-6": (2.0, 10.0, 0.10, 2.50),
}

def normalize(keys):
    return [ALIASES.get(k.strip().lower(), k.strip().lower()) for k in keys]

def parse_hotkey(text):
    """'ctrl+alt+space' -> (Win32 modifier flags, virtual key code)."""
    parts = normalize(text.split("+"))
    if not parts or not all(parts):
        raise ValueError(f"empty HOTKEY: {text!r}")
    *mods, key = parts
    if key not in KEYS and not (len(key) == 1 and key.isalnum()):
        raise ValueError(f"unsupported HOTKEY key: {key}")
    return sum(MODS[m] for m in set(mods)), KEYS.get(key) or ord(key.upper())

def parse(reply):
    start, end = reply.find("{"), reply.rfind("}") + 1
    if start == -1 or end <= start:
        raise ValueError("no JSON object found")
    data = json.loads(reply[start:end])
    actions = data.get("actions") or [data["action"]]
    if not isinstance(actions, list) or not actions:
        raise ValueError("actions must be a non-empty list")
    for i, a in enumerate(actions):
        if isinstance(a, dict) and "type" not in a and len(a) == 1:
            k, v = next(iter(a.items()))
            if k in NEEDS and isinstance(v, dict):
                a = {"type": k, **v}
                actions[i] = a
        kind = a["type"]
        missing = [f for f in NEEDS[kind].split() if a.get(f) is None]
        if missing:
            raise ValueError(f"{kind} is missing {missing}")
        if kind in ("open_url", "browser_open") and not re.match(r"https?://", str(a["url"]), re.I):
            raise ValueError(f"{kind} only allows http(s)")
        if kind == "open_app" and (not re.fullmatch(r"[\w .-]+", str(a["name"])) or ".." in a["name"]):
            raise ValueError("open_app takes a plain app name, no paths or arguments")
        if kind == "open_app" and a.get("profile") is not None and not re.fullmatch(r"[\w .'-]{1,64}", str(a["profile"])):
            raise ValueError("open_app profile contains unsupported characters")
        if kind == "zoom" and (float(a["w"]) <= 0 or float(a["h"]) <= 0):
            raise ValueError("zoom width and height must be positive")
        if kind == "click_mark":
            int(a["mark"])
        if kind == "file_ops":
            op = str(a["op"]).lower()
            if op not in FILE_OPS:
                raise ValueError(f"unsupported file_ops op: {op}")
            a["op"] = op
            if op in ("move", "rename") and not a.get("dest"):
                raise ValueError(f"file_ops {op} requires dest")
            if op == "write" and a.get("text") is None:
                raise ValueError("file_ops write requires text")
        if kind == "shell_read":
            validate_shell_read(str(a["command"]))
        if kind == "hotkey":
            a["keys"] = normalize(a["keys"])
    return str(data.get("say", "")), actions[:4]

def validate_shell_read(cmd):
    """Return the fixed argument list for an allowed command ([] means the date)."""
    s = " ".join(str(cmd).split()).lower()
    if s not in SHELL_COMMANDS or re.search(r"[\r\n]", str(cmd)):
        raise ValueError("shell_read only runs: " + ", ".join(SHELL_COMMANDS))
    return list(SHELL_COMMANDS[s])

def _inside(path, root):
    path, root = path.lower(), root.lower().rstrip(os.sep)
    return path == root or path.startswith(root + os.sep)

def _real(path):
    return os.path.realpath(os.path.expanduser(path))

def read_risk(path, env=None):
    """Why reading `path` needs approval, or None."""
    env = os.environ if env is None else env
    real = _real(str(path))
    if SECRET_PATHS.search(real.lower().replace("\\", "/")):
        return "Reading a file that may hold secrets"
    roots = file_roots(env) or [os.path.join("~", d) for d in ("Desktop", "Documents", "Downloads")]
    if not any(_inside(real, _real(r)) for r in roots):
        return "Reading outside your usual folders"
    return None

FILE_EXTS = tuple("." + e for e in "txt pdf doc docx xls xlsx ppt pptx csv json md html htm css js py png jpg jpeg gif mp3 mp4 zip exe bat log".split())

def typed_hosts(texts):
    """Web hosts the user typed themselves. Saved-playbook prompts and filenames don't count."""
    typed = " ".join(t for t in texts if not t.startswith("Run saved playbook"))
    found = re.findall(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", typed.lower())
    return {h.removeprefix("www.") for h in found if not h.endswith(FILE_EXTS)}

def redact_boxes(spec, full, view, scale):
    """REDACT_REGIONS boxes in the pixels of the image being sent, including zoomed crops."""
    dx, dy = view[0] - full[0], view[1] - full[1]
    return [(math.floor((x - dx) * scale), math.floor((y - dy) * scale), math.ceil(w * scale) + 1, math.ceil(h * scale) + 1)
            for x, y, w, h in parse_redact_regions(spec, full)]

def approval_detail(a, limit=1500):
    """What the user is approving, with real content. Only known key formats are masked."""
    text = redact_secrets(json.dumps(a, ensure_ascii=False))
    if len(text) <= limit:
        return text
    return f"{text[:1000]}\n... {len(text) - 1400} characters NOT shown ...\n{text[-400:]}"

def compact_history(history, keep=4, limit=500):
    """Last 20 entries; older long results are shortened to save tokens."""
    recent = history[-20:]
    old = [h if len(h) <= limit else h[:limit] + " ...(shortened)" for h in recent[:-keep]]
    return old + recent[-keep:]

def validate_file_path(raw_path, roots=()):
    """Reject empty, system-directory, and out-of-root paths."""
    if not raw_path or "\x00" in raw_path:
        raise ValueError("invalid path")
    expanded = os.path.normpath(os.path.abspath(os.path.expanduser(raw_path)))
    low = _real(expanded).lower()
    for sys_dir in SYSTEM_DIRS:
        if low == sys_dir or low.startswith(sys_dir + os.sep) or low.startswith(sys_dir + "/"):
            raise ValueError(f"system directory blocked: {expanded}")
    if roots:
        norm_roots = [os.path.normpath(os.path.abspath(os.path.expanduser(r))).lower() for r in roots if r.strip()]
        if norm_roots and not any(_inside(_real(expanded), _real(r)) for r in norm_roots):
            raise ValueError(f"path outside FILE_ROOTS: {expanded}")
    return expanded

def file_roots(env):
    return [r.strip() for r in env.get("FILE_ROOTS", "").split(";") if r.strip()]

def redact_secrets(text):
    """Mask common API keys, tokens, and bearer credentials before API upload or logging."""
    return SECRET_VALUES.sub("<REDACTED_SECRET>", str(text or ""))

def parse_redact_regions(spec, monitor):
    """Parse REDACT_REGIONS env string ('toast;10,20,300,80') into monitor-relative (x, y, w, h) boxes."""
    _, _, width, height = monitor
    boxes = []
    for raw in str(spec or "").split(";"):
        tok = raw.strip().lower()
        if not tok:
            continue
        if tok == "toast":
            bw, bh = int(width * 0.28), int(height * 0.18)
            boxes.append((width - bw, height - bh, bw, bh))
            continue
        parts = [p.strip() for p in tok.split(",")]
        if len(parts) == 4 and all(p.lstrip("-").isdigit() for p in parts):
            x, y, w, h = (int(p) for p in parts)
            if w > 0 and h > 0:
                boxes.append((max(0, x), max(0, y), min(width, w), min(height, h)))
    return boxes

def to_screen(a, scale, monitor, coord_max=None):
    """Map screenshot pixels (or normalized 0..coord_max coordinates) to virtual-screen pixels."""
    a = dict(a)
    left, top, width, height = monitor
    if coord_max:
        for key, offset, size in (("x", left, width), ("y", top, height), ("x2", left, width), ("y2", top, height)):
            if a.get(key) is not None:
                a[key] = offset + max(5, min(size - 6, round((float(a[key]) / coord_max) * size)))
        for key, size in (("w", width), ("h", height)):
            if a.get(key) is not None:
                a[key] = max(1, round((float(a[key]) / coord_max) * size))
        return a
    for key, offset, size in (("x", left, width), ("y", top, height), ("x2", left, width), ("y2", top, height)):
        if a.get(key) is not None:
            a[key] = offset + max(5, min(size - 6, round(a[key] / scale)))  # stay out of kill corners
    for key in ("w", "h"):
        if a.get(key) is not None:
            a[key] = max(1, round(a[key] / scale))
    return a

def clip_region(a, monitor, scale, min_size=32, coord_max=None):
    """Zoom action in screenshot pixels (or normalized 0..coord_max) -> clamped (left, top, width, height)."""
    left, top, width, height = monitor
    if coord_max:
        x = max(0, min(width - min_size, round((float(a["x"]) / coord_max) * width)))
        y = max(0, min(height - min_size, round((float(a["y"]) / coord_max) * height)))
        w = max(min_size, min(width - x, round((float(a["w"]) / coord_max) * width)))
        h = max(min_size, min(height - y, round((float(a["h"]) / coord_max) * height)))
        return (left + x, top + y, w, h)
    x = max(0, min(width - min_size, round(a["x"] / scale)))
    y = max(0, min(height - min_size, round(a["y"] / scale)))
    w = max(min_size, min(width - x, round(a["w"] / scale)))
    h = max(min_size, min(height - y, round(a["h"] / scale)))
    return (left + x, top + y, w, h)

def bar_position(target_x, target_y, bar_w, bar_h, monitor, cur_x=None, cur_y=None):
    """Keep the floating bar clear of (target_x, target_y) and inside the active monitor."""
    left, top, width, height = monitor
    x = cur_x if cur_x is not None else left + (width - bar_w) // 2
    x = max(left + 12, min(left + width - bar_w - 12, x))
    y = cur_y if cur_y is not None else top + 40
    if x <= target_x <= x + bar_w and y <= target_y <= y + bar_h:
        mid = top + height / 2
        y = top + height - bar_h - 60 if target_y < mid else top + 40
    y = max(top + 12, min(top + height - bar_h - 12, y))
    return int(x), int(y)

def pick_monitor(monitors, setting, point):
    if setting.isdigit() and 1 <= int(setting) <= len(monitors):
        return monitors[int(setting) - 1]
    if setting == "auto":
        for m in monitors:
            if m[0] <= point[0] < m[0] + m[2] and m[1] <= point[1] < m[1] + m[3]:
                return m
    return next((m for m in monitors if m[:2] == (0, 0)), monitors[0])

def resolve_mark(a, elements):
    """click_mark -> click at the centre of element number `mark` (1-based)."""
    n = int(a["mark"])
    if not 1 <= n <= len(elements):
        raise ValueError(f"no element numbered {n}")
    _, name, x, y, w, h = elements[n - 1][:6]
    return {"type": "click", "x": x + w // 2, "y": y + h // 2, "target": name, "risky": a.get("risky", False)}

def changed(old, new):
    """Screen change between grayscale thumbnails. Mean alone misses typing, so also count strong pixels."""
    if len(old) != len(new):
        return True
    diff = [abs(p - q) for p, q in zip(old, new)]
    return sum(diff) / len(diff) > 2.0 or sum(d > 24 for d in diff) >= 3

def stuck(changes, n=3):
    return len(changes) >= n and not any(changes[-n:])

def command_parts(text):
    if not text.startswith("/"):
        return None, ""
    parts = text[1:].strip().split(None, 1)
    if not parts:
        return "unknown", ""
    name = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    return (name if name in SLASH else "unknown"), arg

def command(text):
    return command_parts(text)[0]

def is_sensitive(title, texts=()):
    return bool(SENSITIVE.search(" ".join([title, *texts])))

def risk(a, window, element, trusted=()):
    t = a["type"]
    if a.get("risky"):
        return "The model marked this as risky"
    if t == "open_app" and a["name"].lower().removesuffix(".exe") not in SAFE_APPS:
        return "This app isn't on the safe list"
    if t in ("open_url", "browser_open"):
        u = urlsplit(a["url"])
        if u.scheme != "https" or "@" in u.netloc or len(u.path + u.query + u.fragment) > 80 or RISKY.search(a["url"]):
            return "This link needs a check"
        host = (u.hostname or "").removeprefix("www.")
        known = {(urlsplit(s).hostname or "").removeprefix("www.") for s in SAFE_SITES.values()}
        if host not in known | set(trusted):
            return f"New website: {host}"
    if t == "file_ops":
        if a["op"] == "open_folder":
            return None
        if a["op"] in ("list", "read"):
            return read_risk(a["path"])
        return f"File operation ({a['op']}) modifies disk"
    if t == "mcp_call":
        return f"MCP tool call: {a['server']}.{a['tool']}"
    if t in ("get_clipboard",) and is_sensitive(window, [element]):
        return "Reading clipboard in a sensitive context"
    if t in ("uia_invoke", "browser_click") and RISKY.search(f"{a.get('name', '')} {a.get('selector', '')} {a.get('target', '')} {element}"):
        return "Target looks destructive or irreversible"
    if t in ("uia_set_value", "browser_fill"):
        if is_sensitive(window, [a.get("name", ""), a.get("selector", ""), a.get("target", ""), element]):
            return "Filling a sensitive field"
        if COMMANDS.search(str(a.get("text", ""))):
            return "Text looks like a command"
    if t in ("click", "double_click", "right_click", "drag") and RISKY.search(f"{a.get('target', '')} {element}"):
        return "Target looks destructive or irreversible"
    if t in ("type", "hotkey") and any(n in window.lower() for n in TERMINALS):
        return "Input into a terminal"
    if t == "type":
        if is_sensitive(window, [a.get("target", ""), element]):
            return "Typing into a sensitive field"
        if "\n" in a["text"] or "\r" in a["text"] or COMMANDS.search(a["text"]):
            return "Text submits or looks like a command"
    if t == "hotkey":
        k = set(normalize(a["keys"]))
        if k & {"enter", "delete"} or {"alt", "f4"} <= k or ("win" in k and k & {"r", "x"}):
            return "This shortcut can submit, delete, close or run"
    return None

def approval_key(a, window, element):
    """Return a session-allow key for repeatable low-risk approvals, or None if always prompt."""
    if a.get("risky") or is_sensitive(window, [a.get("target", ""), element]):
        return None
    t = a["type"]
    if t == "open_app":
        app = a["name"].lower().removesuffix(".exe").strip()
        if app and app not in SHELL_APPS:
            return f"open_app:{app}"
    if t in ("open_url", "browser_open"):
        u = urlsplit(a["url"])
        if u.scheme == "https" and "@" not in u.netloc and u.hostname and not RISKY.search(a["url"]):
            return f"open_url:{u.hostname.lower()}"
    return None

def choose_model(env, step, changes, bad_replies=0, steered=False):
    """Route routine mid-run steps to FAST_MODEL if configured; escalate to primary when needed."""
    primary_provider = env.get("PROVIDER") or "anthropic"
    primary_model = (env.get("MODEL") or "claude-sonnet-5-6") if primary_provider == "anthropic" else env.get("MODEL", "")
    primary = {
        "tier": "main",
        "provider": primary_provider,
        "model": primary_model,
        "base_url": env.get("BASE_URL") or ("https://api.openai.com/v1" if primary_provider != "anthropic" else ""),
        "api_key": env.get("API_KEY", ""),
    }
    fast_model = (env.get("FAST_MODEL") or "").strip()
    if not fast_model:
        return primary
    escalate_n = max(1, int(env.get("ESCALATE_AFTER_STUCK") or 2))
    if step == 1 or steered or bad_replies > 0 or stuck(changes, n=escalate_n):
        return primary
    fast_provider = (env.get("FAST_PROVIDER") or primary_provider).strip()
    fast_key = (env.get("FAST_API_KEY") or env.get("API_KEY") or "").strip()
    if not fast_key:
        return primary
    return {
        "tier": "fast",
        "provider": fast_provider,
        "model": fast_model,
        "base_url": env.get("FAST_BASE_URL") or env.get("BASE_URL") or ("https://api.openai.com/v1" if fast_provider != "anthropic" else ""),
        "api_key": fast_key,
    }

def valid_playbook_name(name):
    return bool(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", name or ""))

def redact_action(raw):
    out = dict(raw)
    if out.get("text"):
        out["text"] = f"<redacted {len(out['text'])} chars>"
    if out.get("url"):
        u = urlsplit(out["url"])
        if u.query or u.fragment or "@" in u.netloc:
            out["url"] = f"{u.scheme}://{u.hostname or ''}{u.path}"
    return out

def is_redacted_placeholder(val):
    return isinstance(val, str) and bool(re.fullmatch(r"<redacted \d+ chars>", val))

def build_playbook(name, asks, history):
    if not valid_playbook_name(name):
        raise ValueError("Playbook name must be 1-40 letters, digits, '-' or '_'")
    steps = []
    for entry in history[-40:]:
        if "invalid reply" in entry:
            continue
        m = re.match(r"^\d+\.\s+(\{.*\})\s*->\s*(.*)$", entry)
        if not m:
            continue
        try:
            raw = json.loads(m.group(1))
        except ValueError:
            continue
        if not m.group(2).startswith("failed"):
            steps.append(redact_action(raw))
    return {"version": 2, "name": name, "asks": [str(x) for x in asks[-5:]], "steps": steps}

def playbook_prompt(playbook, done_steps=(), failed_note=""):
    goal = "; ".join(playbook.get("asks") or [])
    steps = [f"- {json.dumps(s, ensure_ascii=False)}" for s in playbook.get("steps", [])[:20]]
    prefix = ""
    if done_steps:
        prefix += "Already completed deterministically:\n" + "\n".join(f"- {s}" for s in done_steps) + "\n"
    if failed_note:
        prefix += f"Zero-token replay stopped because: {failed_note}\nFinish the remaining steps from the live screen.\n"
    return (f"Run saved playbook '{playbook.get('name', '')}'.\n"
            f"Original goal: {goal}\n{prefix}"
            f"Saved step pattern (verify against the live screen; ask for redacted inputs):\n"
            + ("\n".join(steps) if steps else "- (no recorded steps)"))

def validate_triggers(data):
    """Validate triggers.json entries strictly before starting the local watcher."""
    if not isinstance(data, list):
        raise ValueError("triggers.json must be a JSON list")
    valid = []
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"trigger {i} must be an object")
        kind = item.get("type")
        if kind not in ("new_file", "window_title"):
            raise ValueError(f"trigger {i}: unsupported type {kind!r}")
        if kind == "new_file" and not item.get("path"):
            raise ValueError(f"trigger {i}: new_file requires 'path'")
        if kind == "window_title" and not item.get("match"):
            raise ValueError(f"trigger {i}: window_title requires 'match'")
        if not item.get("playbook") and not item.get("prompt"):
            raise ValueError(f"trigger {i}: requires 'playbook' or 'prompt'")
        if item.get("playbook") and not valid_playbook_name(item["playbook"]):
            raise ValueError(f"trigger {i}: invalid playbook name {item['playbook']!r}")
        valid.append({
            "name": str(item.get("name") or f"trigger-{i+1}"),
            "type": kind,
            "path": str(item.get("path") or ""),
            "pattern": str(item.get("pattern") or "*"),
            "match": str(item.get("match") or ""),
            "playbook": str(item.get("playbook") or ""),
            "prompt": str(item.get("prompt") or ""),
            "cooldown_sec": max(5, int(item.get("cooldown_sec") or 30)),
            "require_confirm": bool(item.get("require_confirm", True)),
        })
    return valid

def new_usage():
    return {"input": 0, "output": 0, "cached": 0, "cost": 0.0, "priced": False}

def add_usage(totals, usage, provider="anthropic", model=""):
    if not isinstance(usage, dict):
        return totals
    if provider == "anthropic":
        inp = int(usage.get("input_tokens") or 0)
        out = int(usage.get("output_tokens") or 0)
        cache_r = int(usage.get("cache_read_input_tokens") or 0)
        cache_w = int(usage.get("cache_creation_input_tokens") or 0)
        totals["input"] += inp + cache_r + cache_w
        totals["output"] += out
        totals["cached"] += cache_r
        price = PRICING.get(model)
        if price:
            pi, po, pr, pw = price
            totals["cost"] += (inp * pi + out * po + cache_r * pr + cache_w * pw) / 1_000_000
            totals["priced"] = True
    else:
        inp = int(usage.get("prompt_tokens") or 0)
        out = int(usage.get("completion_tokens") or 0)
        details = usage.get("prompt_tokens_details") or {}
        cache_r = int(details.get("cached_tokens") or 0)
        totals["input"] += inp
        totals["output"] += out
        totals["cached"] += cache_r
    return totals

def format_usage(totals):
    if not totals or (not totals.get("input") and not totals.get("output")):
        return ""
    fmt = lambda n: f"{n / 1000:.1f}k" if n >= 1000 else str(n)
    cached = f" ({fmt(totals['cached'])} cached)" if totals.get("cached") else ""
    cost = f" · ${totals['cost']:.3f}" if totals.get("priced") else ""
    return f"{fmt(totals['input'])} in{cached} / {fmt(totals['output'])} out{cost}"

def blocked(window, env):
    words = lambda name, default="": [w.strip().lower() for w in env.get(name, default).split(",") if w.strip()]
    title, allow = window.lower(), words("ALLOWLIST")
    if any(w in title for w in words("BLOCKLIST", "1password,bitwarden,lastpass,keepass,bank")):
        return True
    return bool(allow) and not any(w in title for w in allow)

def quick_action(task, env=None):
    """Handle obvious 'open <safe app>' (and Chrome profile) requests locally in milliseconds (0 tokens)."""
    env = env if env is not None else {}
    text = str(task or "").strip()
    pm = (
        re.fullmatch(r"(?:please\s+)?(?:open|launch|start)\s+(?:google\s+)?chrome\s+(?:with\s+)?(?:profile|as)\s+([\w .'-]+?)[.!]?", text, re.I)
        or re.fullmatch(r"(?:please\s+)?(?:open|launch|start)\s+(?:my\s+)?([\w .'-]+?)\s+(?:google\s+)?chrome(?:\s+profile)?[.!]?", text, re.I)
    )
    if pm:
        prof = pm.group(1).strip()
        words = prof.lower().split()
        if prof.lower() not in ("google", "my", "the") and not (set(words) & {"on", "in", "and", "with", "for", "from", "to"}):
            return {"type": "open_app", "name": "chrome", "profile": prof}
    lm = re.fullmatch(r"label\s+(.+)", text, re.I)
    if lm:
        return {"type": "label", "note": lm.group(1).strip()[:120]}
    low = text.lower().rstrip(".!")
    if low in ("scroll down", "page down"):
        return {"type": "hotkey", "keys": ["pagedown"]}
    if low in ("scroll up", "page up"):
        return {"type": "hotkey", "keys": ["pageup"]}
    if low in ("mute", "unmute", "toggle mute"):
        return {"type": "media_key", "key": "mute"}
    if low in ("volume up", "louder", "turn it up"):
        return {"type": "media_key", "key": "volume_up"}
    if low in ("volume down", "quieter", "turn it down"):
        return {"type": "media_key", "key": "volume_down"}
    m = re.fullmatch(r"\s*(?:please\s+)?(?:open|launch|start|show)\s+(?:my\s+)?([\w .-]+?)(?:\s+(?:app|folder))?[.!]?\s*", text, re.I)
    if not m:
        return None
    raw = m.group(1).strip().lower()
    if raw in KNOWN_FOLDERS:
        folder = os.path.join(os.path.expanduser("~"), KNOWN_FOLDERS[raw])
        return {"type": "file_ops", "op": "open_folder", "path": folder}
    if raw == "settings":
        return {"type": "open_url", "url": "ms-settings:"}
    aliases = {"vs code": "code", "vscode": "code", "google chrome": "chrome", "edge": "msedge",
               "microsoft edge": "msedge", "word": "winword", "powerpoint": "powerpnt",
               "calculator": "calc", "file explorer": "explorer", "paint": "mspaint"}
    app = aliases.get(raw, raw.removesuffix(".exe"))
    if app in SAFE_APPS:
        action = {"type": "open_app", "name": app}
        if app == "chrome" and (env.get("CHROME_PROFILE") or "").strip():
            action["profile"] = env["CHROME_PROFILE"].strip()
        return action
    if raw in SAFE_SITES:
        action = {"type": "open_url", "url": SAFE_SITES[raw]}
        if (env.get("CHROME_PROFILE") or "").strip():
            action["profile"] = env["CHROME_PROFILE"].strip()
        return action
    if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[\w./-]*)?", raw) and ".." not in raw and not raw.endswith(FILE_EXTS):
        url = f"https://{raw}"
        action = {"type": "open_url", "url": url}
        if (env.get("CHROME_PROFILE") or "").strip():
            action["profile"] = env["CHROME_PROFILE"].strip()
        return action
    return None

def window_changed(planned_title, current_title):
    """Pre-click target guard: detect if another window stole focus while the AI was thinking."""
    a, b = str(planned_title or "").strip().lower(), str(current_title or "").strip().lower()
    return bool(a and b and a != b)

def mouse_moved_by_user(expected_pos, actual_pos, threshold=45):
    """Input guard: yield control if the user moved the physical mouse between steps."""
    if not expected_pos or not actual_pos:
        return False
    dx = actual_pos[0] - expected_pos[0]
    dy = actual_pos[1] - expected_pos[1]
    return (dx * dx + dy * dy) ** 0.5 > threshold

def is_local_route(route):
    base = (route.get("base_url") or "").lower()
    return "localhost" in base or "127.0.0.1" in base or "[::1]" in base

def provider_label(env):
    """Short transparent indicator naming who receives screenshots/prompts."""
    provider = (env.get("PROVIDER") or "anthropic").strip().lower()
    model = (env.get("MODEL") or ("claude-sonnet-5-6" if provider == "anthropic" else "")).strip()
    base = (env.get("BASE_URL") or "").lower()
    if env.get("LIVE_MODE") == "1" and "generativelanguage.googleapis.com" in base:
        return f"google live: {(env.get('LIVE_MODEL') or 'gemini-4-live').strip()}"
    if "localhost" in base or "127.0.0.1" in base:
        who = "local"
    elif "generativelanguage.googleapis.com" in base:
        who = "google"
    elif "openrouter.ai" in base:
        who = "openrouter"
    elif "nvidia.com" in base:
        who = "nvidia"
    elif provider == "anthropic":
        who = "anthropic"
    else:
        who = "openai"
    return f"{who}: {model}" if model else who

def friendly_api_error(status_code, model, body=""):
    if status_code == 429:
        return f"Rate limit reached on {model}. Wait a few seconds or switch models in /settings."
    if status_code in (401, 403):
        return f"API key rejected by {model}. Update it in /settings."
    if status_code == 404:
        return f"Model '{model}' not found on this server. Check the model name in /settings."
    if status_code in (502, 503, 504):
        return f"'{model}' is temporarily overloaded ({status_code}). Try again shortly."
    return f"API error ({model}, HTTP {status_code}): {str(body)[:180]}"

def config_error(env):
    provider = env.get("PROVIDER") or "anthropic"
    if provider not in ("anthropic", "openai"):
        return "PROVIDER must be anthropic or openai."
    if not env.get("API_KEY", "").strip():
        return "API_KEY is empty. Add it to .env."
    if provider == "openai" and not env.get("MODEL", "").strip():
        return "MODEL is required when PROVIDER=openai."
    for key in ("HOTKEY", "VOICE_HOTKEY"):
        val = (env.get(key) or ("ctrl+alt+d" if key == "HOTKEY" else "")).strip()
        if not val:
            continue
        try:
            parse_hotkey(val)
        except (KeyError, ValueError) as e:
            return f"Bad {key}: {e}"

"""Hybrid native tools: Recycle-Bin-only file ops, undo stack, and strict read-only shell."""
import ctypes, os, shutil, subprocess, time
from ctypes import wintypes
import core

UNDO_DIR = os.path.join("logs", "undo")

class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]

def recycle_path(path):
    """Move a file or folder to the Windows Recycle Bin (never permanently delete)."""
    shell32 = ctypes.windll.shell32
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path) + "\x00\x00"
    op.fFlags = 0x0040 | 0x0010 | 0x0004  # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
    rc = shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or op.fAnyOperationsAborted:
        raise OSError(f"Recycle Bin operation failed (code {rc})")

def preview(a, env=None):
    """Build a human-readable before -> after preview for approval dialogs."""
    env = env if env is not None else os.environ
    roots = core.file_roots(env)
    op = a["op"]
    src = core.validate_file_path(a["path"], roots)
    if op in ("move", "rename"):
        dest = core.validate_file_path(a["dest"], roots)
        return f"{op}: {src} -> {dest}"
    if op == "write":
        old_size = os.path.getsize(src) if os.path.isfile(src) else None
        new_bytes = len(a["text"].encode("utf-8"))
        delta = f"overwrite ({old_size}B -> {new_bytes}B, backup saved)" if old_size is not None else f"create ({new_bytes}B)"
        return f"write: {src} [{delta}]"
    if op == "delete":
        return f"delete (to Recycle Bin): {src}"
    return f"{op}: {src}"

def file_op(a, undo_stack, env=None):
    env = env if env is not None else os.environ
    roots = core.file_roots(env)
    op = a["op"]
    src = core.validate_file_path(a["path"], roots)
    if op == "list":
        entries = sorted(os.listdir(src))[:100]
        return "\n".join(entries) if entries else "(empty folder)"
    if op == "open_folder":
        if not os.path.isdir(src):
            raise FileNotFoundError(f"folder not found: {src}")
        os.startfile(src)
        return f"ok: opened {src}"
    if op == "read":
        with open(src, "r", encoding="utf-8", errors="replace") as f:
            text = f.read(8001)
        note = "\n... (truncated)" if len(text) > 8000 else ""
        return core.redact_secrets(text[:8000]) + note
    if op == "mkdir":
        os.makedirs(src, exist_ok=True)
        return f"ok: created {src}"
    if op in ("move", "rename"):
        dest = core.validate_file_path(a["dest"], roots)
        if os.path.exists(dest):
            raise FileExistsError(f"destination already exists: {dest}")
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        shutil.move(src, dest)
        undo_stack.append({"op": "move", "src": dest, "dest": src})
        return f"ok: moved {src} -> {dest}"
    if op == "write":
        os.makedirs(os.path.dirname(src) or ".", exist_ok=True)
        if os.path.isfile(src):
            os.makedirs(UNDO_DIR, exist_ok=True)
            backup = os.path.join(UNDO_DIR, f"{int(time.time() * 1000)}_{os.path.basename(src)}")
            shutil.copy2(src, backup)
            undo_stack.append({"op": "restore", "path": src, "backup": backup})
        else:
            undo_stack.append({"op": "recycle", "path": src})
        with open(src, "w", encoding="utf-8") as f:
            f.write(a["text"])
        return f"ok: wrote {len(a['text'].encode('utf-8'))} bytes to {src}"
    if op == "delete":
        recycle_path(src)
        return f"ok: sent to Recycle Bin: {src}"
    raise ValueError(f"unsupported file_ops op: {op}")

def undo_last(undo_stack):
    if not undo_stack:
        return "Nothing to undo."
    item = undo_stack.pop()
    kind = item["op"]
    if kind == "move":
        shutil.move(item["src"], item["dest"])
        return f"Undid move: restored {item['dest']}"
    if kind == "restore":
        shutil.copy2(item["backup"], item["path"])
        return f"Undid write: restored {item['path']} from backup"
    if kind == "recycle":
        recycle_path(item["path"])
        return f"Undid create: sent {item['path']} to Recycle Bin"
    return f"Cannot undo: {kind}"

def shell_read(command):
    """Run one of the fixed read-only commands. No shell is involved."""
    argv = core.validate_shell_read(command)
    if not argv:
        return time.strftime("%Y-%m-%d %H:%M:%S")
    exe = shutil.which(argv[0])
    if not exe:
        return f"failed: {argv[0]} is not installed"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run([exe, *argv[1:]], capture_output=True, text=True, errors="replace",
                       timeout=15, creationflags=flags)
    out = (r.stdout or "") + (f"\n[stderr]\n{r.stderr}" if r.stderr else "")
    out = core.redact_secrets(out.strip())
    if len(out) > 6000:
        out = out[:6000] + "\n... (truncated)"
    return out or f"(no output, exit {r.returncode})"

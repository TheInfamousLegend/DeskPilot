import ctypes, json, os, queue, subprocess, sys, threading
import tkinter as tk
import pystray
from PIL import Image
from ctypes import wintypes
from dotenv import load_dotenv
import actions, agent, capture, core, gemini_live, mcp_client, overlay, replay, safety, tools, triggers, voice

user32 = ctypes.windll.user32
BG = "#11131a"       # calm graphite-ink ground
SURFACE = "#1b1f2a"  # quiet flat control surface
HOVER = "#252a38"
BORDER = "#2a2f3e"   # 1px hairline border
FG = "#f4f5f7"       # primary text
MUTED = "#8d95a6"    # secondary / muted text
ACCENT = "#fca311"   # single amber accent
ACCENT_INK = "#11131a"
PLAYBOOKS = "playbooks"

def _round_corners(hwnd):
    """Apply native Windows 11 rounded corners + shadow when available (no-op on older Windows)."""
    try:
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass

def _flat_btn(parent, text, command, bg=SURFACE, fg=MUTED, padx=10, pady=4, font=("Segoe UI", 9)):
    b = tk.Button(
        parent, text=text, command=command,
        bg=bg, fg=fg, activebackground=HOVER, activeforeground=FG,
        relief="flat", bd=0, highlightthickness=0, cursor="hand2",
        padx=padx, pady=pady, font=font,
    )
    b._base_bg = bg
    b.bind("<Enter>", lambda e: b.config(bg=HOVER if b._base_bg == SURFACE else b._base_bg))
    b.bind("<Leave>", lambda e: b.config(bg=b._base_bg))
    return b

class App:
    def __init__(self):
        self.q, self.running, self.previous, self.answer = queue.Queue(), False, 0, None
        self.paused, self.notes, self.typing, self.lines = threading.Event(), queue.Queue(), False, []
        self.session = self._new_session()
        self.pending_event = ("", "")
        self.recorder = voice.Recorder()
        self.drawer_open = False

        r = self.root = tk.Tk()
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        r.configure(bg=BORDER, padx=1, pady=1)

        card = self.card = tk.Frame(r, bg=BG, padx=16, pady=12)
        card.pack(fill="both", expand=True)
        card.columnconfigure(0, weight=1)

        # Main calm prompt row: spacious input + 3 quiet controls (mic, stop/hide, drawer)
        top = tk.Frame(card, bg=BG)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)

        self.entry = tk.Entry(
            top, font=("Segoe UI", 13), width=38,
            bg=BG, fg=FG, insertbackground=ACCENT, insertwidth=2,
            relief="flat", bd=0, highlightthickness=0,
        )
        self.entry.grid(row=0, column=0, sticky="ew", ipady=4, padx=(0, 10))

        self.mic_btn = _flat_btn(top, "Mic", self.toggle_voice, padx=10, pady=5)
        self.mic_btn.grid(row=0, column=1, padx=(0, 6))

        self.stop_btn = _flat_btn(top, "×", self.stop, padx=10, pady=5, font=("Segoe UI", 11))
        self.stop_btn.grid(row=0, column=2, padx=(0, 6))

        self.menu_btn = _flat_btn(top, "···", self.toggle_log, padx=9, pady=5, font=("Segoe UI", 10, "bold"))
        self.menu_btn.grid(row=0, column=3)

        # Subtle status + destination row (clean, single-line calm readout)
        meta = tk.Frame(card, bg=BG)
        meta.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        meta.columnconfigure(0, weight=1)

        self.label = tk.Label(
            meta, text="Ask anything...",
            bg=BG, fg=MUTED, anchor="w", justify="left",
            wraplength=490, font=("Segoe UI", 9),
        )
        self.label.grid(row=0, column=0, sticky="ew")

        self.dest_label = tk.Label(
            meta, text=core.provider_label(os.environ),
            bg=BG, fg="#636b7d", anchor="e", font=("Segoe UI", 8),
        )
        self.dest_label.grid(row=0, column=1, sticky="e", padx=(12, 0))

        # Inline approval buttons (hidden unless asking permission)
        self.ask_row = tk.Frame(card, bg=BG)
        self.allow_btn = _flat_btn(self.ask_row, "Allow", lambda: self.answer and self.answer("allow"),
                                   bg=ACCENT, fg=ACCENT_INK, padx=14, pady=5, font=("Segoe UI", 9, "bold"))
        self.session_btn = _flat_btn(self.ask_row, "Allow (session)", lambda: self.answer and self.answer("session"),
                                     bg=SURFACE, fg=FG, padx=12, pady=5)
        self.deny_btn = _flat_btn(self.ask_row, "Deny", lambda: self.answer and self.answer("deny"),
                                  bg=SURFACE, fg=MUTED, padx=14, pady=5)
        self.allow_btn.pack(side="left", padx=(0, 6))
        self.session_btn.pack(side="left", padx=(0, 6))
        self.deny_btn.pack(side="left")

        # Collapsible quiet drawer (mode chips, quick actions, usage & recent steps)
        self.log_frame = tk.Frame(card, bg=BG)
        tk.Frame(self.log_frame, bg=BORDER, height=1).pack(fill="x", pady=(10, 8))

        chips = tk.Frame(self.log_frame, bg=BG)
        chips.pack(fill="x")
        self.chips = {}
        for name, env in core.MODES.items():
            btn = _flat_btn(chips, name, lambda env=env: self.toggle(env), padx=9, pady=3, font=("Segoe UI", 8))
            btn.pack(side="left", padx=(0, 5))
            self.chips[env] = btn

        actions_row = tk.Frame(chips, bg=BG)
        actions_row.pack(side="right")
        _flat_btn(actions_row, "Pause", self.toggle_pause, bg=BG, fg=MUTED, padx=6, pady=3, font=("Segoe UI", 8)).pack(side="left")
        _flat_btn(actions_row, "New", lambda: self.command("new"), bg=BG, fg=MUTED, padx=6, pady=3, font=("Segoe UI", 8)).pack(side="left")
        _flat_btn(actions_row, "Settings", lambda: self.command("settings"), bg=BG, fg=MUTED, padx=6, pady=3, font=("Segoe UI", 8)).pack(side="left")

        self.usage_label = tk.Label(self.log_frame, text="", bg=BG, fg=ACCENT, anchor="w", justify="left", font=("Segoe UI", 8))
        self.usage_label.pack(fill="x", pady=(8, 0))
        self.history_label = tk.Label(
            self.log_frame, text="", bg=BG, fg=MUTED, anchor="w", justify="left",
            wraplength=600, font=("Consolas", 8),
        )
        self.history_label.pack(fill="x", pady=(2, 0))

        self.paint()
        self.entry.bind("<Return>", self.submit)
        r.bind("<Escape>", lambda e: self.running or r.withdraw())
        r.update()
        self.bar_hwnd = user32.GetParent(r.winfo_id())
        user32.SetWindowDisplayAffinity(self.bar_hwnd, 0x11)
        _round_corners(self.bar_hwnd)
        self.overlay = overlay.Overlay(r)
        r.withdraw()
        self.kill = safety.KillSwitch()
        self.watcher = triggers.TriggerWatcher(
            on_trigger=lambda trig, detail: self.post(lambda: self.handle_trigger(trig, detail)),
            is_enabled=lambda: os.getenv("TRIGGERS") == "1",
            exclude_hwnd=self.bar_hwnd,
        )
        self.watcher.start()
        threading.Thread(target=self.hotkey, daemon=True).start()
        self.start_tray()
        self.poll()
        hk = (os.getenv("HOTKEY") or "ctrl+alt+d").title()
        self.root.after(200, lambda: (self.show(), self.label.config(text=f"Ready — press {hk} anytime.")))

    def _new_session(self):
        return {"asks": [], "history": [], "usage": core.new_usage(), "allow": set(), "undo": []}

    def paint(self):
        for env, chip in self.chips.items():
            active = os.getenv(env) == "1"
            bg, fg = (ACCENT, ACCENT_INK) if active else (SURFACE, MUTED)
            chip._base_bg = bg
            chip.config(bg=bg, fg=fg)
        if self.recorder.active:
            self.mic_btn._base_bg = ACCENT
            self.mic_btn.config(bg=ACCENT, fg=ACCENT_INK, text="Rec")
        else:
            self.mic_btn._base_bg = SURFACE
            self.mic_btn.config(bg=SURFACE, fg=MUTED, text="Mic")
        if self.running:
            self.stop_btn._base_bg = ACCENT
            self.stop_btn.config(bg=ACCENT, fg=ACCENT_INK, text="Stop", font=("Segoe UI", 9, "bold"))
        else:
            self.stop_btn._base_bg = SURFACE
            self.stop_btn.config(bg=SURFACE, fg=MUTED, text="×", font=("Segoe UI", 11))

    def toggle(self, env):
        os.environ[env] = "0" if os.getenv(env) == "1" else "1"
        self.paint()
        self.dest_label.config(text=core.provider_label(os.environ))
        self.tray.update_menu()

    def _open_or_create(self, path, default):
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(default, f, indent=2)
        os.startfile(path)

    def start_tray(self):
        item = pystray.MenuItem
        do = lambda fn: lambda icon, entry: self.post(fn)
        mode = lambda label, env: item(label, do(lambda: self.toggle(env)), checked=lambda entry: os.getenv(env) == "1")
        menu = pystray.Menu(
            item("Show bar", do(self.show), default=True),
            mode("Turbo", "TURBO"), mode("Guide Me", "GUIDE_ME"), mode("Dry Run", "DRY_RUN"),
            mode("TTS", "TTS"), mode("Triggers (watch)", "TRIGGERS"), mode("Gemini 4 Live", "LIVE_MODE"),
            item("Pause/Resume", do(self.toggle_pause)),
            item("Undo last file op", do(lambda: self.command("undo"))),
            item("Settings (API key & shortcut)", do(lambda: self.command("settings"))),
            item("New session", do(lambda: self.command("new"))),
            item("Open logs", do(lambda: (os.makedirs("logs", exist_ok=True), os.startfile("logs")))),
            item("Open playbooks", do(lambda: (os.makedirs(PLAYBOOKS, exist_ok=True), os.startfile(PLAYBOOKS)))),
            item("Edit triggers.json", do(lambda: self._open_or_create("triggers.json", []))),
            item("Edit mcp_servers.json", do(lambda: self._open_or_create("mcp_servers.json", {"servers": {}}))),
            item("Exit", do(self.exit)))
        self.tray = pystray.Icon("DeskPilot", Image.new("RGB", (64, 64), ACCENT), "DeskPilot", menu)
        self.tray.run_detached()

    def exit(self):
        self.kill.stop.set()
        self.watcher.stop()
        self.recorder.stop()
        mcp_client.manager.close_all()
        self.overlay.close()
        self.tray.stop()
        self.root.quit()

    def handle_trigger(self, trig, detail):
        if self.running:
            return
        cmd_text = (f"/run {trig['playbook']}" if trig["playbook"] else trig["prompt"]).strip()
        # The filename or window title is untrusted, so it never becomes part of the instructions.
        self.pending_event = (cmd_text, "" if trig["playbook"] else detail)
        if not trig["require_confirm"]:
            self.submit_text(cmd_text)
            return
        self.show()
        self.entry.delete(0, "end")
        self.entry.insert(0, cmd_text)
        self.label.config(text=f"Trigger '{trig['name']}': {detail}. Enter to run, Esc to dismiss.")

    def toggle_voice(self):
        if self.recorder.active:
            self.recorder.stop()
            self.paint()
            return
        self.show()
        def on_text(text):
            self.post(lambda: (self.paint(), self.submit_text(text, from_voice=True)))
        def on_status(msg):
            self.post(lambda: (self.paint(), self.label.config(text=msg)))
        self.recorder.start(on_text, on_status)
        self.paint()

    def save_playbook(self, name):
        if not core.valid_playbook_name(name):
            self.label.config(text="Usage: /save <name> (letters, digits, - or _)")
            return
        if not self.session["asks"]:
            self.label.config(text="Nothing to save yet.")
            return
        os.makedirs(PLAYBOOKS, exist_ok=True)
        path = os.path.join(PLAYBOOKS, f"{name}.json")
        data = core.build_playbook(name, self.session["asks"], self.session["history"])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        self.label.config(text=f"Saved playbook '{name}' ({len(data['steps'])} steps).")

    def _run_agent(self, stop):
        base = (os.getenv("BASE_URL") or "").lower()
        model = (os.getenv("MODEL") or "").lower()
        if "generativelanguage.googleapis.com" in base and (os.getenv("LIVE_MODE") == "1" or "live" in model):
            return gemini_live.run(self.session, self, stop)
        return agent.run(self.session, self, stop)

    def run_playbook(self, name, use_ai_only=False):
        if self.running:
            self.label.config(text="Stop the current run before /run")
            return
        if not core.valid_playbook_name(name):
            self.label.config(text="Usage: /run <name>")
            return
        path = os.path.join(PLAYBOOKS, f"{name}.json")
        if not os.path.exists(path):
            self.label.config(text=f"Playbook '{name}' not found.")
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if use_ai_only:
            self.submit_text(core.playbook_prompt(data))
            return
        self.session["event"] = ""
        self.running = True
        self.paint()
        stop = self.kill.new_run()
        self._refocus_previous()
        def work():
            try:
                with capture.thread_context():
                    status, done, reason = replay.run(data, self.session, self, stop)
                    if status == "done":
                        result = f"Replay finished ({len(done)} steps, 0 tokens)."
                    elif status == "stopped":
                        result = reason
                    else:
                        self.status(f"Self-healing: {reason}")
                        self.session["asks"].append(core.playbook_prompt(data, done, reason))
                        result = self._run_agent(stop)
            except Exception as e:
                result = f"Error: {e}"
            self.post(lambda: self.finish(result))
        threading.Thread(target=work, daemon=True).start()

    def open_settings(self):
        self.label.config(text="Opening Settings...")
        def work():
            subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__) or ".", "setup_wizard.py")])
            load_dotenv(override=True)
            self.post(lambda: (
                self.dest_label.config(text=core.provider_label(os.environ)),
                self.label.config(text="Settings saved. Restart if you changed the shortcut."),
            ))
        threading.Thread(target=work, daemon=True).start()

    def command(self, name, arg=""):
        modes = core.MODES
        if name in modes:
            self.toggle(modes[name])
            self.label.config(text=f"{name} {'on' if os.getenv(modes[name]) == '1' else 'off'}")
        elif name == "stop": self.stop()
        elif name == "pause": self.toggle_pause()
        elif name == "clear":
            self.overlay.clear()
            self.label.config(text="Overlay cleared.")
        elif name == "settings": self.open_settings()
        elif name == "save": self.save_playbook(arg)
        elif name == "run": self.run_playbook(arg, use_ai_only=False)
        elif name == "run-ai": self.run_playbook(arg, use_ai_only=True)
        elif name == "undo":
            try:
                self.label.config(text=tools.undo_last(self.session["undo"]))
            except Exception as e:
                self.label.config(text=f"Undo failed: {e}")
        elif name == "triggers":
            count, err = self.watcher.reload()
            self.label.config(text=err or f"Reloaded {count} trigger(s).")
        elif name == "new" and self.running:
            self.label.config(text="Stop the run before /new")
        elif name == "new":
            self.session = self._new_session()
            self.lines = []
            self.history_label.config(text="")
            self.usage_label.config(text="")
            self.tray.title = "DeskPilot"
            self.label.config(text="New session.")
        else:
            self.label.config(text="/settings  /new  /undo  /save <name>  /run <name>  /live  /turbo  /guide  /dry")

    def run(self):
        self.root.mainloop()

    def hotkey(self):
        mods, vk = core.parse_hotkey(os.getenv("HOTKEY") or "ctrl+alt+d")
        if not user32.RegisterHotKey(None, 1, mods | 0x4000, vk):
            self.post(lambda: (self.show(), self.label.config(text="Hotkey taken. Change it in /settings.")))
        user32.RegisterHotKey(None, 2, 0x0002 | 0x0004 | 0x4000, 0x50)  # Ctrl+Shift+P
        voice_hk = (os.getenv("VOICE_HOTKEY") or "").strip()
        if voice_hk:
            vm, vvk = core.parse_hotkey(voice_hk)
            if not user32.RegisterHotKey(None, 3, vm | 0x4000, vvk):
                self.post(lambda: self.status(f"VOICE_HOTKEY ({voice_hk}) is taken."))
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:
                if msg.wParam == 1:
                    self.post(self.show)
                elif msg.wParam == 2:
                    self.post(self.toggle_pause)
                elif msg.wParam == 3:
                    self.post(self.toggle_voice)

    def toggle_pause(self):
        if not self.running:
            return
        if self.paused.is_set():
            self.paused.clear()
            self.label.config(text="Resumed.")
            self._refocus_previous()
        else:
            self.paused.set()
            self.label.config(text="Paused — Ctrl+Shift+P to resume.")

    def toggle_log(self):
        self.drawer_open = not self.drawer_open
        if self.drawer_open:
            self.log_frame.grid(row=3, column=0, sticky="ew")
        else:
            self.log_frame.grid_forget()

    def log(self, line):
        def add():
            self.lines = (self.lines + [line])[-6:]
            self.history_label.config(text="\n".join(self.lines))
        self.post(add)

    def set_usage(self, text):
        def update():
            self.usage_label.config(text=text)
            self.tray.title = f"DeskPilot — {text}"[:120] if text else "DeskPilot"
        self.post(update)

    def post(self, fn):
        self.q.put(fn)

    def _refocus_previous(self):
        if self.previous and self.previous != self.bar_hwnd and not user32.IsIconic(self.previous):
            actions.focus_handle(self.previous)

    def poll(self):
        while not self.q.empty():
            self.q.get()()
        fg = user32.GetForegroundWindow()
        if fg and fg != self.bar_hwnd and fg != self.overlay.hwnd and user32.IsWindowVisible(fg):
            self.previous = fg
        self.typing = fg == self.bar_hwnd and bool(self.entry.get())
        self.root.after(30, self.poll)

    def _move_bar(self, x, y):
        user32.SetWindowPos(self.bar_hwnd, -1, int(x), int(y), 0, 0, 0x0001 | 0x0010)

    def show(self):
        current = user32.GetForegroundWindow()
        if current != self.bar_hwnd:
            self.previous = current
        self.root.deiconify()
        if not self.running:
            left, top, width, height = capture.active_monitor()
            bw = max(self.root.winfo_reqwidth(), 640)
            self._move_bar(left + (width - bw) // 2, top + 40)
        self.root.lift()
        self.entry.focus_force()

    def submit(self, _=None):
        task = self.entry.get().strip()
        if not task:
            return
        self.entry.delete(0, "end")
        self.submit_text(task)

    def submit_text(self, task, from_voice=False):
        name, arg = core.command_parts(task)
        if name:
            self.command(name, arg)
            if self.running and not self.paused.is_set():
                self._refocus_previous()
            return
        if self.running:
            self.notes.put(task)
            self.label.config(text=f"{'Heard' if from_voice else 'Queued'}: {task}")
            self._refocus_previous()
            return
        self.session["asks"].append(task)
        pending, event = self.pending_event
        self.session["event"] = event if pending and pending in task else ""  # survives small edits
        self.pending_event = ("", "")
        self.running = True
        self.paint()
        if from_voice:
            self.label.config(text=f"Heard: {task}")
        stop = self.kill.new_run()
        self._refocus_previous()
        def work():
            try:
                with capture.thread_context():
                    result = self._run_agent(stop)
            except Exception as e:
                result = f"Error: {e}"
            self.post(lambda: self.finish(result))
        threading.Thread(target=work, daemon=True).start()

    def finish(self, result):
        self.running = False
        self.paused.clear()
        self.paint()
        self.overlay.clear()
        self.label.config(text=result)

    def stop(self):
        if self.running:
            self.kill.stop.set()
            self.label.config(text="Stopping...")
        else:
            self.root.withdraw()

    def status(self, text):
        self.post(lambda: self.label.config(text=text))

    def clear(self):
        self.post(self.overlay.clear)

    def highlight(self, a, monitor, hold_ms=None):
        def draw():
            self.overlay.show(a, monitor, hold_ms=hold_ms)
            r = self.root
            bw, bh = max(r.winfo_width(), 640), max(r.winfo_height(), 90)
            if a["type"] != "label":
                nx, ny = core.bar_position(a["x"], a["y"], bw, bh, monitor, r.winfo_rootx(), r.winfo_rooty())
                if (nx, ny) != (r.winfo_rootx(), r.winfo_rooty()):
                    self._move_bar(nx, ny)
        self.post(draw)

    def confirm(self, text, stop, session_ok=False):
        reply, ready = [], threading.Event()
        def choose(choice):
            reply.append(choice)
            ready.set()
        def open_prompt():
            self.answer = choose
            self.label.config(text=text)
            if session_ok:
                self.session_btn.pack(side="left", padx=(0, 6), before=self.deny_btn)
            else:
                self.session_btn.pack_forget()
            self.ask_row.grid(row=2, column=0, sticky="w", pady=(10, 0))
            self.root.deiconify()
        self.post(open_prompt)
        while not ready.wait(0.1) and not stop.is_set():
            pass
        self.post(self.ask_row.grid_forget)
        if stop.is_set():
            return "deny"
        return reply[0] if reply else "deny"

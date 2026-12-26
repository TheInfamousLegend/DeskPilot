"""Friendly first-run setup & settings popup so users never have to edit .env files."""
import os, webbrowser
import core

BG, FG, ACCENT, MUTED, INPUT_BG = "#14213d", "#ffffff", "#fca311", "#b8c0d4", "#1d2d50"
HOTKEY_CHOICES = ("ctrl+alt+d", "ctrl+shift+space", "win+shift+d", "ctrl+alt+space", "alt+space")
DEFAULTS = {
    "USE_UIA": "1",
    "THINKING_EFFORT": "low",
    "STRUCTURED": "1",
    "REDACT_REGIONS": "toast",
    "MONITOR": "auto",
}

def merge_env(existing_text, updates):
    """Update or append KEY=VALUE pairs while preserving comments and unrelated settings."""
    lines = existing_text.splitlines() if existing_text else []
    seen = set()
    out = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        out.append(line)
    for key, val in updates.items():
        if key not in seen:
            out.append(f"{key}={val}")
    return "\n".join(out) + "\n"

def save_env(updates, path=".env"):
    existing = ""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            existing = f.read()
    merged = merge_env(existing, {**DEFAULTS, **updates})
    with open(path, "w", encoding="utf-8") as f:
        f.write(merged)
    for k, v in updates.items():
        os.environ[k] = v

def open_wizard(env_path=".env", initial=False):
    """Show the setup popup. Returns True if valid settings were saved, False if cancelled."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    saved = {"ok": False}
    win = tk.Tk()
    win.title("DeskPilot Setup" if initial else "DeskPilot Settings")
    win.configure(bg=BG, padx=22, pady=18)
    win.resizable(False, False)
    win.attributes("-topmost", True)

    cur_provider = (os.getenv("PROVIDER") or "anthropic").strip()
    cur_base = (os.getenv("BASE_URL") or "").strip()
    if cur_provider == "anthropic":
        preset = "claude"
    elif not cur_base:
        preset = "openai"
    else:
        preset = "custom"

    provider_var = tk.StringVar(value=preset)
    key_var = tk.StringVar(value=(os.getenv("API_KEY") or "").strip())
    show_key = tk.BooleanVar(value=False)
    model_var = tk.StringVar(value=(os.getenv("MODEL") or "").strip())
    url_var = tk.StringVar(value=cur_base)
    hotkey_var = tk.StringVar(value=(os.getenv("HOTKEY") or "ctrl+alt+d").strip())

    tk.Label(win, text="Welcome to DeskPilot" if initial else "DeskPilot Settings",
             bg=BG, fg=FG, font=("Segoe UI", 16, "bold"), anchor="w").pack(fill="x")
    tk.Label(win, text="Paste your AI key once, pick your shortcut, and you're ready to go.",
             bg=BG, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(2, 14))

    # Provider selection
    tk.Label(win, text="1. Choose your AI provider", bg=BG, fg=FG,
             font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
    pframe = tk.Frame(win, bg=BG)
    pframe.pack(fill="x", pady=(4, 10))
    for label, val in (
        ("Claude (Recommended)", "claude"),
        ("OpenAI (ChatGPT)", "openai"),
        ("Other / Local (Ollama, OpenRouter...)", "custom"),
    ):
        tk.Radiobutton(
            pframe, text=label, variable=provider_var, value=val,
            bg=BG, fg=FG, selectcolor=INPUT_BG, activebackground=BG, activeforeground=FG,
            font=("Segoe UI", 10), anchor="w",
        ).pack(fill="x", pady=1)

    # API key input
    tk.Label(win, text="2. Paste your API key", bg=BG, fg=FG,
             font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", pady=(4, 0))
    krow = tk.Frame(win, bg=BG)
    krow.pack(fill="x", pady=(4, 2))
    key_entry = tk.Entry(krow, textvariable=key_var, show="*", width=44,
                         bg=INPUT_BG, fg=FG, insertbackground=ACCENT, relief="flat", font=("Segoe UI", 10))
    key_entry.pack(side="left", fill="x", expand=True, ipady=5)
    tk.Checkbutton(
        krow, text="Show", variable=show_key,
        command=lambda: key_entry.config(show="" if show_key.get() else "*"),
        bg=BG, fg=MUTED, selectcolor=INPUT_BG, activebackground=BG, activeforeground=FG,
    ).pack(side="left", padx=(8, 0))

    links = tk.Frame(win, bg=BG)
    links.pack(fill="x", pady=(0, 10))
    tk.Label(links, text="Need a key? ", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
    for text, link in (
        ("Get Claude key", "https://console.anthropic.com/settings/keys"),
        ("Get OpenAI key", "https://platform.openai.com/api-keys"),
    ):
        lbl = tk.Label(links, text=text, bg=BG, fg=ACCENT, cursor="hand2", font=("Segoe UI", 9, "underline"))
        lbl.pack(side="left", padx=(0, 10))
        lbl.bind("<Button-1>", lambda e, u=link: webbrowser.open(u))

    # Optional model / URL fields (shown based on provider)
    extra = tk.Frame(win, bg=BG)
    extra.pack(fill="x", pady=(0, 10))
    model_lbl = tk.Label(extra, text="Model name (optional for Claude, required for OpenAI/Other)", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w")
    model_entry = tk.Entry(extra, textvariable=model_var, bg=INPUT_BG, fg=FG, insertbackground=ACCENT, relief="flat", font=("Segoe UI", 10))
    url_lbl = tk.Label(extra, text="Server URL (example: http://localhost:11434/v1)", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w")
    url_entry = tk.Entry(extra, textvariable=url_var, bg=INPUT_BG, fg=FG, insertbackground=ACCENT, relief="flat", font=("Segoe UI", 10))

    def refresh_fields(*_):
        choice = provider_var.get()
        for w in (model_lbl, model_entry, url_lbl, url_entry):
            w.pack_forget()
        if choice == "openai":
            model_lbl.config(text="Model name (e.g. gpt-4o)")
            model_lbl.pack(fill="x")
            model_entry.pack(fill="x", ipady=4, pady=(2, 4))
        elif choice == "custom":
            url_lbl.pack(fill="x")
            url_entry.pack(fill="x", ipady=4, pady=(2, 6))
            model_lbl.config(text="Model name")
            model_lbl.pack(fill="x")
            model_entry.pack(fill="x", ipady=4, pady=(2, 4))

    provider_var.trace_add("write", refresh_fields)
    refresh_fields()

    # Shortcut picker
    tk.Label(win, text="3. Keyboard shortcut to open DeskPilot", bg=BG, fg=FG,
             font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x")
    hk_box = ttk.Combobox(win, textvariable=hotkey_var, values=HOTKEY_CHOICES, state="normal", width=26)
    hk_box.pack(anchor="w", pady=(4, 14))

    status_lbl = tk.Label(win, text="", bg=BG, fg=MUTED, font=("Segoe UI", 9), anchor="w", justify="left", wraplength=420)
    status_lbl.pack(fill="x", pady=(0, 6))

    def current_updates():
        choice = provider_var.get()
        provider = "anthropic" if choice == "claude" else "openai"
        return {
            "PROVIDER": provider,
            "API_KEY": key_var.get().strip(),
            "MODEL": model_var.get().strip(),
            "BASE_URL": url_var.get().strip() if choice == "custom" else "",
            "HOTKEY": (hotkey_var.get().strip() or "ctrl+alt+d").lower(),
        }

    def test_connection():
        import threading, time, requests
        updates = current_updates()
        err = core.config_error(updates)
        if err:
            status_lbl.config(text=err, fg="#ff6b6b")
            return
        status_lbl.config(text="Testing connection...", fg=ACCENT)
        def work():
            t0 = time.time()
            try:
                if updates["PROVIDER"] == "anthropic":
                    r = requests.post(
                        "https://api.anthropic.com/v1/messages",
                        headers={"x-api-key": updates["API_KEY"], "anthropic-version": "2023-06-01"},
                        json={"model": updates["MODEL"] or "claude-sonnet-5-6", "max_tokens": 16,
                              "messages": [{"role": "user", "content": "Say ok"}]},
                        timeout=15,
                    )
                else:
                    base = (updates["BASE_URL"] or "https://api.openai.com/v1").rstrip("/")
                    r = requests.post(
                        f"{base}/chat/completions",
                        headers={"Authorization": f"Bearer {updates['API_KEY']}"},
                        json={"model": updates["MODEL"], "max_tokens": 16,
                              "messages": [{"role": "user", "content": "Say ok"}]},
                        timeout=15,
                    )
                dt = time.time() - t0
                if r.ok:
                    msg, color = f"Connected in {dt:.1f}s ({updates['MODEL'] or 'default'}).", "#7ee787"
                else:
                    msg, color = core.friendly_api_error(r.status_code, updates["MODEL"] or "default", r.text), "#ff6b6b"
            except Exception as e:
                msg, color = f"Connection failed: {e}", "#ff6b6b"
            win.after(0, lambda: status_lbl.config(text=msg, fg=color))
        threading.Thread(target=work, daemon=True).start()

    def submit():
        updates = current_updates()
        err = core.config_error(updates)
        if err:
            messagebox.showerror("Check your settings", err, parent=win)
            return
        save_env(updates, env_path)
        saved["ok"] = True
        win.destroy()

    btns = tk.Frame(win, bg=BG)
    btns.pack(fill="x", pady=(4, 0))
    tk.Button(btns, text="Save & Start DeskPilot" if initial else "Save Settings",
              command=submit, bg=ACCENT, fg="#14213d", relief="flat",
              font=("Segoe UI", 10, "bold"), padx=14, pady=6).pack(side="left")
    tk.Button(btns, text="Test connection", command=test_connection, bg=INPUT_BG, fg=ACCENT,
              relief="flat", font=("Segoe UI", 10), padx=12, pady=6).pack(side="left", padx=(8, 0))
    tk.Button(btns, text="Cancel", command=win.destroy, bg=INPUT_BG, fg=FG,
              relief="flat", font=("Segoe UI", 10), padx=14, pady=6).pack(side="left", padx=(8, 0))

    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    ww, wh = win.winfo_reqwidth(), win.winfo_reqheight()
    win.geometry(f"+{(sw - ww) // 2}+{(sh - wh) // 2}")
    key_entry.focus_force()
    win.mainloop()
    return saved["ok"]

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    open_wizard(initial=False)


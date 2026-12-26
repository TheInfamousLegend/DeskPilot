# DeskPilot v5
A local-first, privacy-hardened Windows desktop agent — faster, cheaper, and more extensible than pure screenshot/video agents.

## Setup (Windows 10 2004+ or 11, Python 3.10+)
    py -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env      (then add your API_KEY)
    py main.py

Optional extras:
- **Voice input (push-to-talk):** `pip install sounddevice` (then set `VOICE_HOTKEY=ctrl+alt+v` and `STT_API_KEY`, or use `PROVIDER=openai`).
- **Browser DOM control (no mouse move):** `pip install playwright` and launch Chrome/Edge with `--remote-debugging-port=9222` (`browser_tabs` works without Playwright).
- **MCP servers:** add `mcp_servers.json` (or click **Edit mcp_servers.json** in the tray menu).
- **Local triggers:** add `triggers.json` (or click **Edit triggers.json** in the tray menu) and toggle **watch**.

## What makes v5 better than Skydive
1. **Background UIA + Browser DOM (doesn't hijack your mouse):** `uia_invoke` / `uia_set_value` operate Windows controls directly via UI Automation patterns (refuses password fields); `browser_tabs` / `browser_open` / `browser_click` / `browser_fill` drive Chrome/Edge via CDP.
2. **Hybrid native tools + MCP:** `file_ops` (list, read, mkdir, move, rename, write with backup, **Recycle-Bin-only** delete, before→after previews, `/undo`), strictly allowlisted read-only `shell_read` (no pipes/chaining/redirection), and a built-in stdlib JSON-RPC **MCP client** (`mcp_list`, `mcp_call`).
3. **Zero-token self-healing playbooks:** `/run <name>` replays deterministic steps (`open_app`, `open_url`, `focus`, `hotkey`, `wait`, `uia_invoke`, `file_ops`, `browser_*`) in milliseconds at **$0**. If a step fails or contains redacted input, it hands off seamlessly to the AI to finish and self-heal. (`/run-ai <name>` skips replay.)
4. **Smart model routing:** Set `FAST_MODEL` (e.g., a cheap cloud model or local Ollama/LM Studio OpenAI-compatible model) for routine mid-run steps; DeskPilot automatically escalates to `MODEL` on step 1, user steering, invalid replies, or stuck loops.
5. **Local privacy firewall (before upload):** Automatically blacks out UIA `IsPassword` fields, overlapping `BLOCKLIST` windows, and `REDACT_REGIONS` (`toast` masks bottom-right Windows notifications by default) right on the screenshot copy before JPEG encoding. `redact_secrets()` also masks common API keys/tokens in clipboard, file, shell, and MCP output.
6. **Zero-token local triggers (`triggers.json`):** Watches folders (`new_file`) and window titles (`window_title`) locally while idle; prompts for confirmation by default before launching a playbook or task.

## Use & Slash Commands
- `Ctrl+Alt+Space` opens the floating bar. Type a task and press Enter (voice is optional).
- Type while running to steer mid-turn. `Ctrl+Shift+P` pauses/resumes. `Esc`, Stop, or primary-screen corners stop immediately.
- Mode chips (and tray menu) toggle live: **turbo**, **guide**, **dry**, **tts**, **watch**.
- Slash commands: `/new` `/stop` `/pause` `/guide` `/turbo` `/dry` `/tts` `/watch` `/undo` `/triggers` `/save <name>` `/run <name>` `/run-ai <name>`

### Example `triggers.json`
```json
[
  {
    "name": "pdf-downloads",
    "type": "new_file",
    "path": "~/Downloads",
    "pattern": "*.pdf",
    "prompt": "Summarize the new PDF filename and suggest a folder.",
    "cooldown_sec": 30,
    "require_confirm": true
  }
]
```

### Example `mcp_servers.json`
```json
{
  "servers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:/docs"],
      "readonly_tools": ["read_file", "list_directory"]
    }
  }
}
```

## Files
`core.py` (pure logic), `privacy.py` (screenshot redaction), `capture.py` (screenshots, zoom, UIA scan/Invoke/Value, blocked window boxes), `actions.py` (mouse, keyboard, windows, clipboard), `tools.py` (Recycle Bin `file_ops`, undo stack, `shell_read`), `browser_cdp.py` (optional Chrome/Edge CDP), `mcp_client.py` (stdlib MCP stdio client), `replay.py` (zero-token playbook replay + heal handoff), `triggers.py` (local watcher), `overlay.py` (alpha click-through overlay), `voice.py` (optional STT + SAPI TTS), `agent.py` (smart-routed loop, caching, usage), `ui.py` (bar, chips, tray), `safety.py` (kill switch), `main.py` (startup), `test_local.py` (offline checks).

## Verify offline
    python test_local.py

## Limits
- Not a sandbox: always review approvals (especially `file_ops`, `mcp_call`, and `open_app`).
- Cannot control elevated (Administrator) apps unless DeskPilot is also elevated.
- Long pastes restore only text clipboard contents, so copied images/files are lost.
- `SAVE_SHOTS=1` saves thumbnails in `logs/run_*` (skips sensitive windows/elements, keeps last 5 runs).

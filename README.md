# DeskPilot

Type what you want done on your Windows PC, and DeskPilot does it for you.  
No talking needed, no coding needed, no editing config files.

---

## Start in 3 easy steps

1. **Download this folder**  
   Click the green **Code** button at the top of this page → **Download ZIP** → unzip it anywhere.
2. **Double-click `Start DeskPilot.bat`**  
   The first time, it sets itself up automatically (takes about 30–60 seconds).  
   *(If it says Python is missing, it opens python.org for you — install Python and check **"Add python.exe to PATH"**, then double-click `Start DeskPilot.bat` again.)*
3. **Paste your AI key in the popup window**  
   Click **Save & Start DeskPilot**. That's it!

---

## How to use it

* Press **`Ctrl + Alt + D`** anytime to open the bar.
* Type what you want in plain English and press **Enter**.
* **No microphone needed** — typing works out of the box.

**Good first tries:**
* `Open Notepad and type hello`
* `Show me where the Start button is`
* `List the files in my Downloads folder`
* `Open YouTube in my browser`

While it works, you can type a quick correction in the bar anytime (like *"no, click the other one"*).

---

## Safety & stopping

* **Stop right away:** Press **`Esc`**, click **Stop**, or push your mouse into any corner of your main screen.
* **Pause / Resume:** Press **`Ctrl + Shift + P`** or click **Pause**.
* **Asks first:** DeskPilot pauses and asks **Allow / Deny** before deleting, sending, buying, running commands, or opening unfamiliar apps.
* **Deleted files go to the Recycle Bin** (never permanently wiped).
* **Privacy:** Password fields, overlapping blocked apps (like 1Password or banking windows), and bottom-right Windows notifications are automatically blacked out before screenshots are sent.

---

## The little buttons at the bottom

| Button | What it does |
| --- | --- |
| **turbo** | Moves faster with shorter pauses |
| **guide** | Only highlights where to click so you do it yourself |
| **dry** | Practice mode — shows what it *would* do without touching anything |
| **tts** | Reads short updates out loud |
| **watch** | Watches for local triggers you set up (`triggers.json`) |

Want to change your API key or shortcut later? Type **`/settings`** in the bar, or right-click the **DeskPilot icon** by your clock → **Settings**.

---

## Common fixes

* **Shortcut doesn't open the bar:** Open **Settings** (tray icon by your clock) and pick a different shortcut, then restart DeskPilot.
* **Can't click inside an admin app:** Right-click `Start DeskPilot.bat` → **Run as administrator**.
* **Want to start fresh:** Type **`/new`** in the bar.
* **Undo the last file move/edit:** Type **`/undo`** in the bar.

---

<details>
<summary><b>Advanced features & developer setup (optional)</b></summary>

DeskPilot also includes power-user features that stay out of your way until you want them:

* **Background UIA & Browser DOM control:** Uses Windows UI Automation (`uia_invoke` / `uia_set_value`, refuses password fields) and optional Chrome/Edge CDP (`browser_cdp.py`, `pip install playwright`, `--remote-debugging-port=9222`) to act without hijacking your mouse.
* **Hybrid native tools & MCP:** Safe `file_ops` (with `/undo` and Recycle-Bin-only deletes), strictly allowlisted read-only `shell_read`, and a stdlib JSON-RPC MCP client configured via `mcp_servers.json`.
* **Zero-token self-healing playbooks:** Save a task with `/save <name>` and replay it at $0 with `/run <name>` (falls back to AI automatically if a step changes or contains redacted text). Use `/run-ai <name>` to skip deterministic replay.
* **Smart model routing:** Set `FAST_MODEL` (cloud or local Ollama/LM Studio OpenAI-compatible URL) in `.env` to run routine steps cheaply and escalate to `MODEL` only on step 1, steering, invalid replies, or stuck loops.
* **Local event triggers:** Add `new_file` or `window_title` rules in `triggers.json` (0 tokens while idle; asks confirmation by default), reload with `/triggers`, and toggle **watch**.
* **Optional voice input:** Run `pip install sounddevice` inside `.venv`, then set `VOICE_HOTKEY=ctrl+alt+v` and `STT_API_KEY` (or use `PROVIDER=openai`) in `.env`.
* **Gemini 4 Live mode & voice (optional):** With a Gemini API key and `BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai`, toggle **live** (`/live` or `LIVE_MODE=1`) to run tasks over the Gemini Live WebSocket (`LIVE_MODEL=gemini-4-live`). For voice input, set `GEMINI_API_KEY` (optionally `GEMINI_LIVE_MODEL`, default `gemini-4-live`), run `pip install sounddevice websocket-client` inside `.venv`, and set `VOICE_HOTKEY=ctrl+alt+v`. Then the Mic button streams speech through Gemini Live and submits the input transcription; without `GEMINI_API_KEY` it falls back to `STT_*`.
* **All slash commands:** `/settings` `/new` `/stop` `/pause` `/clear` `/guide` `/turbo` `/dry` `/tts` `/watch` `/live` `/undo` `/triggers` `/save <name>` `/run <name>` `/run-ai <name>`
* **Manual setup & tests:**
  ```powershell
  py -m venv .venv
  .venv\Scripts\activate
  pip install -r requirements.txt
  python test_local.py
  py main.py
  ```

### Files
`Start DeskPilot.bat` (one-click launcher), `setup_wizard.py` (GUI setup/settings), `core.py` (pure logic), `privacy.py` (screenshot redaction), `capture.py` (screenshots, zoom, UIA Invoke/Value, blocked-window masking), `actions.py` (mouse, keyboard, windows, clipboard), `tools.py` (Recycle Bin `file_ops`, undo, `shell_read`), `browser_cdp.py` (optional CDP), `mcp_client.py` (MCP stdio client), `replay.py` (zero-token replay + heal), `triggers.py` (local watcher), `overlay.py` (alpha click-through overlay), `voice.py` (optional STT + SAPI TTS), `gemini_live.py` (Gemini 4 Live WebSocket desktop & voice backend), `agent.py` (loop, routing, caching, usage), `ui.py` (bar, chips, tray), `safety.py` (kill switch), `main.py` (startup), `test_local.py` (offline checks).

</details>

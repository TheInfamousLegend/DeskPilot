"""Offline checks: python test_local.py"""
import json, os, tempfile
import core

# --- v2/v3 regression checks ---
assert core.to_screen({"type": "click", "x": 640, "y": 360}, 0.5, (0, 0, 2560, 1440))["x"] == 1280
assert core.to_screen({"type": "click", "x": 500, "y": 500}, 0.6667, (0, 0, 1920, 1080), coord_max=1000) == {"type": "click", "x": 960, "y": 540}
assert core.to_screen({"type": "click", "x": 500, "y": 500}, 1.0, (-1920, 0, 1920, 1080), coord_max=1000) == {"type": "click", "x": -960, "y": 540}
assert core.to_screen({"type": "click", "x": 0, "y": 9999}, 1, (0, 0, 1920, 1080)) == {"type": "click", "x": 5, "y": 1074}
assert core.normalize(["Control", "Super", "Return", "Escape"]) == ["ctrl", "win", "enter", "esc"]
assert core.parse_hotkey("alt+space") == (1, 0x20)
assert core.parse_hotkey("ctrl+alt+space") == (3, 0x20)
assert core.parse_hotkey("ctrl+shift+k") == (6, ord("K"))
assert core.parse_hotkey("ctrl+tab") == (2, 9)
assert core.risk({"type": "type", "text": "npm install x"}, "Notepad", "")
assert core.risk({"type": "type", "text": "abc"}, "Sign in", "Password")
assert core.risk({"type": "hotkey", "keys": ["Return"]}, "Notepad", "")
assert core.risk({"type": "type", "text": "hello"}, "Notepad", "") is None
assert core.blocked("Bitwarden", {}) and not core.blocked("Notepad", {})
assert core.parse('x {"say":"ok","actions":[{"type":"hotkey","keys":["Control","s"]}]} y')[1][0]["keys"] == ["ctrl", "s"]
for bad in ("not json", '{"action":{"type":"click"}}', '{"actions":[]}'):
    try:
        core.parse(bad)
        raise AssertionError(bad)
    except (ValueError, KeyError):
        pass
assert "MODEL" in core.config_error({"PROVIDER": "openai", "API_KEY": "k", "MODEL": ""})
assert core.config_error({"API_KEY": "k"}) is None
assert "VOICE_HOTKEY" in core.config_error({"API_KEY": "k", "VOICE_HOTKEY": "ctrl+boguskey"})
assert core.config_error({"API_KEY": "k", "VOICE_HOTKEY": "ctrl+alt+v"}) is None

left = (-1920, 0, 1920, 1080)
main = (0, 0, 2560, 1440)
assert core.to_screen({"type": "click", "x": 100, "y": 50}, 1, left)["x"] == -1820
assert core.pick_monitor([main, left], "auto", (-100, 10)) == left
assert core.pick_monitor([main, left], "2", (0, 0)) == left
assert core.pick_monitor([left, main], "9", (0, 0)) == main

flat = bytes(14400)
assert not core.changed(flat, bytes([255]) + flat[1:])
assert core.changed(flat, bytes([60] * 3) + flat[3:])
assert core.changed(flat, bytes([3]) * 14400)
assert core.stuck([True, False, False, False]) and not core.stuck([False, False])

mark = core.parse('{"actions":[{"type":"click_mark","mark":1}]}')[1][0]
assert core.resolve_mark(mark, [("ButtonControl", "Delete", 10, 20, 40, 10)])["x"] == 30
assert core.risk(core.resolve_mark(mark, [("ButtonControl", "Delete", 0, 0, 4, 4)]), "", "")
assert core.risk({"type": "open_app", "name": "notepad"}, "", "") is None
assert core.risk({"type": "open_app", "name": "powershell"}, "", "")
assert core.risk({"type": "open_url", "url": "https://example.com"}, "", "", trusted={"example.com"}) is None
assert core.risk({"type": "open_url", "url": "https://example.com"}, "", "")
for url in ("http://example.com", "https://a@evil.com", "https://x.com/?d=" + "a" * 99):
    assert core.risk({"type": "open_url", "url": url}, "", ""), url
for bad in ({"type": "open_url", "url": "file:///c:/x"}, {"type": "open_app", "name": "c:\\x.bat"}):
    try:
        core.parse(json.dumps({"actions": [bad]}))
        raise AssertionError(bad)
    except ValueError:
        pass
assert core.command("/Turbo") == "turbo" and core.command("/bogus") == "unknown" and core.command("open notepad") is None

# --- v4 checks ---
_, acts = core.parse('{"say":"check","actions":[{"type":"list_windows"}]}')
assert acts[0]["type"] == "list_windows"
_, acts = core.parse('{"say":"clip","actions":[{"type":"get_clipboard"}]}')
assert acts[0]["type"] == "get_clipboard"
_, acts = core.parse('{"say":"zoom","actions":[{"type":"zoom","x":100,"y":50,"w":200,"h":120}]}')
assert acts[0]["type"] == "zoom"
assert core.clip_region({"x": 100, "y": 50, "w": 200, "h": 100}, main, 0.5) == (200, 100, 400, 200)
assert core.clip_region({"x": -20, "y": 5, "w": 10, "h": 10}, left, 1.0) == (-1920, 5, 32, 32)
bx, by = core.bar_position(-1000, 60, 640, 100, left, cur_x=-1300, cur_y=40)
assert left[0] <= bx <= left[0] + left[2] - 640 and by > 500
assert core.approval_key({"type": "open_app", "name": "Discord"}, "Desktop", "") == "open_app:discord"
assert core.approval_key({"type": "open_app", "name": "powershell"}, "Desktop", "") is None
assert core.approval_key({"type": "open_url", "url": "https://docs.python.org/3/"}, "Browser", "") == "open_url:docs.python.org"
assert core.command_parts("/save my-flow_1") == ("save", "my-flow_1")
assert core.valid_playbook_name("morning-setup_2") and not core.valid_playbook_name("../evil")
u = core.new_usage()
core.add_usage(u, {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 2000, "cache_creation_input_tokens": 0}, "anthropic", "claude-sonnet-5-6")
assert u["input"] == 3000 and u["cached"] == 2000 and "3.0k in (2.0k cached) / 500 out" in core.format_usage(u)

# --- v5 checks ---
# Background UIA & browser CDP parsing/risk
assert core.parse('{"actions":[{"type":"uia_invoke","name":"Save"}]}')[1][0]["type"] == "uia_invoke"
assert core.risk({"type": "uia_invoke", "name": "Delete All"}, "App", "")
assert core.risk({"type": "uia_set_value", "name": "Password", "text": "abc"}, "Login", "")
assert core.risk({"type": "uia_set_value", "name": "Search", "text": "cats"}, "App", "") is None
assert core.parse('{"actions":[{"type":"browser_fill","selector":"#q","text":"hello"}]}')[1][0]["type"] == "browser_fill"
assert core.approval_key({"type": "browser_open", "url": "https://example.com"}, "Chrome", "") == "open_url:example.com"

# shell_read: exact commands only
assert core.validate_shell_read("git status") == ["git", "status"]
for bad_cmd in ("git status; rm -rf /", "dir (Remove-Item x)", "get-date @(Remove-Item x)", "git branch -D main",
                "git diff --output=x", "git status\nwhoami", "get-content C:/x", "powershell -c evil"):
    try:
        core.validate_shell_read(bad_cmd)
        raise AssertionError(f"should reject: {bad_cmd}")
    except ValueError:
        pass

# reads, links, redaction, approval text, history
docs = os.path.join(os.path.expanduser("~"), "Documents")
assert core.read_risk(os.path.join(docs, "a.txt"), {}) is None
assert core.read_risk(os.path.join(docs, ".env"), {})
assert core.read_risk(os.path.join(os.path.expanduser("~"), "elsewhere.txt"), {})
assert core.typed_hosts(["open www.Example.com please"]) == {"example.com"}
assert core.risk({"type": "open_url", "url": "https://example.com/" + "a" * 100}, "", "", trusted={"example.com"})
assert core.redact_boxes("10,20,30,40", (0, 0, 1000, 800), (10, 20, 100, 100), 2)[0][:2] == (0, 0)
assert "rm -rf" in core.approval_detail({"type": "type", "text": "rm -rf /"})
assert len(core.compact_history(["x" * 9000] * 10)[0]) < 600

assert core.quick_action("open notes.txt") is None
assert core.typed_hosts(["read notes.txt", "Run saved playbook 'x' https://evil.example"]) == set()

# file_ops validation & path containment
assert core.parse('{"actions":[{"type":"file_ops","op":"list","path":"C:/temp"}]}')[1][0]["op"] == "list"
assert core.risk({"type": "file_ops", "op": "list", "path": docs}, "", "") is None
assert core.risk({"type": "file_ops", "op": "read", "path": os.path.join(docs, "a.txt")}, "", "") is None
assert core.risk({"type": "file_ops", "op": "delete", "path": "C:/temp/a.txt"}, "", "")
try:
    core.validate_file_path(r"C:\Windows\System32\cmd.exe")
    raise AssertionError("should block system dir")
except ValueError:
    pass
with tempfile.TemporaryDirectory() as tmp:
    allowed = os.path.join(tmp, "note.txt")
    assert core.validate_file_path(allowed, roots=[tmp]) == os.path.normpath(allowed)
    try:
        core.validate_file_path(os.path.join(tmp, "..", "escape.txt"), roots=[tmp])
        raise AssertionError("should block root escape")
    except ValueError:
        pass

# MCP risk & command checks
assert core.risk({"type": "mcp_call", "server": "fs", "tool": "write_file"}, "", "")
assert core.command_parts("/undo") == ("undo", "")
assert core.command_parts("/run-ai demo") == ("run-ai", "demo")
assert core.command_parts("/triggers") == ("triggers", "")
assert core.command_parts("/watch") == ("watch", "")
assert core.parse('{"say":"Opening","actions":[{"open_app":{"name":"Spotify"}}]}')[1] == [{"type": "open_app", "name": "Spotify"}]
assert core.command_parts("/settings") == ("settings", "")

# Instant zero-token quick_action fast path
assert core.quick_action("open chrome") == {"type": "open_app", "name": "chrome"}
assert core.quick_action("open chrome", {"CHROME_PROFILE": "Profile 2"}) == {"type": "open_app", "name": "chrome", "profile": "Profile 2"}
assert core.quick_action("open chrome profile school") == {"type": "open_app", "name": "chrome", "profile": "school"}
assert core.quick_action("open my work chrome profile") == {"type": "open_app", "name": "chrome", "profile": "work"}
assert core.quick_action("open spotify on chrome") is None  # not a Chrome profile name
assert core.quick_action("Please launch Google Chrome!") == {"type": "open_app", "name": "chrome"}
assert core.quick_action("open vs code") == {"type": "open_app", "name": "code"}
assert core.quick_action("open youtube") == {"type": "open_url", "url": "https://www.youtube.com"}
assert core.quick_action("open youtube", {"CHROME_PROFILE": "Profile 2"}) == {"type": "open_url", "url": "https://www.youtube.com", "profile": "Profile 2"}
assert core.quick_action("open github.com") == {"type": "open_url", "url": "https://github.com"}
assert core.quick_action("open powershell") is None  # never bypass approval for shells
assert core.quick_action("open chrome and search cats") is None  # multi-step goes to LLM

# Opensky-inspired built-ins, guards, and privacy/error helpers
assert core.quick_action("label Take a break") == {"type": "label", "note": "Take a break"}
assert core.quick_action("scroll down") == {"type": "hotkey", "keys": ["pagedown"]}
assert core.quick_action("scroll up") == {"type": "hotkey", "keys": ["pageup"]}
assert core.quick_action("mute") == {"type": "media_key", "key": "mute"}
assert core.quick_action("volume up") == {"type": "media_key", "key": "volume_up"}
assert core.quick_action("open downloads")["op"] == "open_folder"
assert core.quick_action("open settings") == {"type": "open_url", "url": "ms-settings:"}
assert core.window_changed("Spotify", "Discord")
assert not core.window_changed("Spotify", "spotify")
assert core.mouse_moved_by_user((100, 100), (160, 100))
assert not core.mouse_moved_by_user((100, 100), (110, 105))
assert core.provider_label({"PROVIDER": "openai", "BASE_URL": "http://localhost:11434/v1", "MODEL": "qwen3-vl:4b"}) == "local: qwen3-vl:4b"
assert core.provider_label({"PROVIDER": "openai", "BASE_URL": "https://generativelanguage.googleapis.com/v1beta/openai", "MODEL": "gemini-3.5-flash-lite"}) == "google: gemini-3.5-flash-lite"
assert "Rate limit" in core.friendly_api_error(429, "gemini-3-flash-preview")
assert "not found" in core.friendly_api_error(404, "bad-model")
assert core.is_local_route({"base_url": "http://localhost:11434/v1"})
assert not core.is_local_route({"base_url": "https://generativelanguage.googleapis.com/v1beta/openai"})
assert core.command_parts("/clear") == ("clear", "")
assert core.command_parts("/live") == ("live", "")
import gemini_live
assert gemini_live.normalize_call({"type": "open", "name": "notepad"}) == {"type": "open_app", "name": "notepad"}
assert gemini_live.normalize_call({"type": "open", "url": "https://example.com"}) == {"type": "open_url", "url": "https://example.com"}
assert gemini_live.normalize_call({"type": "press", "keys": "ctrl+s"}) == {"type": "hotkey", "keys": ["ctrl", "s"]}

# Setup wizard env merge helper
import setup_wizard
merged = setup_wizard.merge_env("# comment\nPROVIDER=anthropic\nAPI_KEY=old\nCUSTOM=keep\n", {"API_KEY": "new", "HOTKEY": "ctrl+alt+space"})
assert "# comment" in merged and "API_KEY=new" in merged and "CUSTOM=keep" in merged and "HOTKEY=ctrl+alt+space" in merged

# Smart model routing
env_r = {"PROVIDER": "anthropic", "API_KEY": "k", "MODEL": "claude-sonnet-5-6", "FAST_MODEL": "claude-haiku-x", "ESCALATE_AFTER_STUCK": "2"}
assert core.choose_model(env_r, step=1, changes=[])["tier"] == "main"  # step 1 plans on main
assert core.choose_model(env_r, step=2, changes=[True])["tier"] == "fast"  # routine step routes fast
assert core.choose_model(env_r, step=3, changes=[False, False])["tier"] == "main"  # stuck escalates
assert core.choose_model(env_r, step=3, changes=[True], bad_replies=1)["tier"] == "main"
assert core.choose_model(env_r, step=3, changes=[True], steered=True)["tier"] == "main"
assert core.choose_model({"PROVIDER": "anthropic", "API_KEY": "k"}, step=2, changes=[True])["tier"] == "main"

# Privacy secret & region redaction
assert "sk-ant-" not in core.redact_secrets("key=sk-ant-api03-1234567890abcdef123456")
assert "ghp_" not in core.redact_secrets("token ghp_1234567890abcdefghij12345")
boxes = core.parse_redact_regions("toast;10,20,300,80", (0, 0, 1000, 500))
assert boxes[0] == (720, 410, 280, 90) and boxes[1] == (10, 20, 300, 80)

# Playbook v2 & self-healing prompt
pb = core.build_playbook("v5-demo", ["Open notepad"], [
    '1. {"type": "open_app", "name": "notepad"} -> ok',
    '2. {"type": "uia_set_value", "name": "Editor", "text": "my-secret"} -> ok',
    '3. {"type": "open_url", "url": "https://example.com/a?tok=secret"} -> ok',
])
assert pb["version"] == 2 and "my-secret" not in json.dumps(pb) and "tok=secret" not in json.dumps(pb)
assert core.is_redacted_placeholder(pb["steps"][1]["text"])
hp = core.playbook_prompt(pb, done_steps=["open_app: ok"], failed_note="step 2 redacted")
assert "Already completed deterministically" in hp and "step 2 redacted" in hp

# Triggers validation
tr = core.validate_triggers([{"name": "dl", "type": "new_file", "path": "~/Downloads", "pattern": "*.pdf", "prompt": "Check it"}])
assert tr[0]["require_confirm"] is True and tr[0]["cooldown_sec"] == 30
try:
    core.validate_triggers([{"type": "window_title", "match": "err", "playbook": "../bad"}])
    raise AssertionError("should reject invalid playbook name")
except ValueError:
    pass

# Real offline file_ops + undo check inside a temp directory
import tools
with tempfile.TemporaryDirectory() as tmp:
    undo = []
    f = os.path.join(tmp, "hello.txt")
    tools.file_op({"op": "write", "path": f, "text": "v1"}, undo, env={"FILE_ROOTS": tmp})
    assert open(f, encoding="utf-8").read() == "v1"
    tools.file_op({"op": "write", "path": f, "text": "v2"}, undo, env={"FILE_ROOTS": tmp})
    assert open(f, encoding="utf-8").read() == "v2"
    msg = tools.undo_last(undo)
    assert "Undid write" in msg and open(f, encoding="utf-8").read() == "v1"
    # Clean up shadow backup created during test
    if os.path.isdir(tools.UNDO_DIR):
        for fn in os.listdir(tools.UNDO_DIR):
            if fn.endswith("_hello.txt"):
                os.remove(os.path.join(tools.UNDO_DIR, fn))
    f2 = os.path.join(tmp, "moved.txt")
    tools.file_op({"op": "move", "path": f, "dest": f2}, undo, env={"FILE_ROOTS": tmp})
    assert os.path.exists(f2) and not os.path.exists(f)
    msg = tools.undo_last(undo)
    assert "Undid move" in msg and os.path.exists(f)
    listed = tools.file_op({"op": "list", "path": tmp}, undo, env={"FILE_ROOTS": tmp})
    assert "hello.txt" in listed

# Gemini Live voice backend (offline protocol/plumbing checks)
import gemini_live
import voice
assert gemini_live.config({}) == ("", "models/gemini-4-live")
assert gemini_live.config({"GEMINI_API_KEY": " k ", "GEMINI_LIVE_MODEL": "gemini-3.8-live"}) == ("k", "models/gemini-3.8-live")
assert gemini_live.config({"GEMINI_API_KEY": "k", "GEMINI_LIVE_MODEL": "models/gemini-4-live"})[1] == "models/gemini-4-live"
setup = gemini_live.setup_message("models/gemini-4-live")["setup"]
assert setup["model"] == "models/gemini-4-live"
assert setup["generationConfig"]["responseModalities"] == ["AUDIO"]  # gemini-4-live rejects TEXT
assert setup["inputAudioTranscription"] == {}
audio = gemini_live.audio_message(b"\x00\x01")["realtimeInput"]["audio"]
assert audio["data"] == "AAE=" and audio["mimeType"] == "audio/pcm;rate=16000"
assert gemini_live.end_audio_message() == {"realtimeInput": {"audioStreamEnd": True}}
assert gemini_live.ws_url("k").endswith("BidiGenerateContent?key=k")
assert gemini_live.parse_event('{"setupComplete": {}}')["kind"] == "setup_complete"
assert gemini_live.parse_event('{"goAway": {"timeLeft": "1s"}}')["kind"] == "go_away"
ev = gemini_live.parse_event({"serverContent": {"inputTranscription": {"text": "open notepad"}, "voiceActivity": None}})
assert ev == {"kind": "content", "input_transcript": "open notepad"}
ev = gemini_live.parse_event({"serverContent": {"outputTranscription": {"text": "Sure"}, "modelTurn": {"parts": [{"inlineData": {"data": "AAA="}}]}, "turnComplete": True}})
assert ev["output_transcript"] == "Sure" and ev["audio"] == ["AAA="] and ev["turn_complete"]
assert gemini_live.parse_event({"error": {"message": "bad key"}}) == {"kind": "error", "message": "bad key"}
assert gemini_live.parse_event(b"not json")["kind"] == "unknown"
ok, why = gemini_live.available({"GEMINI_API_KEY": ""})
assert not ok and "GEMINI_API_KEY" in why
if gemini_live.websocket is None:
    ok, why = gemini_live.available({"GEMINI_API_KEY": "k"})
    assert not ok and "websocket-client" in why
assert voice.voice_backend({"GEMINI_API_KEY": "k"}) == "gemini-live"
assert voice.voice_backend({"STT_API_KEY": "k"}) == "stt"

class FakeLive:
    def __init__(self):
        self.sent, self.ended, self.done = [], False, False
    def send_audio(self, pcm):
        self.sent.append(pcm)
    def end_audio(self):
        self.ended = True
    def recv(self, timeout=0.1):
        time.sleep(0.01)
        if not self.done:
            self.done = True
            return {"kind": "content", "input_transcript": "open notepad"}
        return None

import queue, threading, time
q = queue.Queue(); q.put(b"\x00\x01" * 1600)
fake = FakeLive()
assert gemini_live.collect_transcript(fake, q, threading.Event(), max_seconds=2, settle_sec=0.03) == "open notepad"
assert fake.sent and not fake.ended  # auto-settled on transcript without waiting for a model reply

q2 = queue.Queue()
stop = threading.Event(); stop.set()
fake2 = FakeLive()
assert gemini_live.collect_transcript(fake2, q2, stop, max_seconds=2, settle_sec=0.03) == "open notepad"
assert fake2.ended  # manual stop flushes the stream with audioStreamEnd

print("All checks passed")

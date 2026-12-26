"""Zero-token local event watcher (new files, window titles) driven by triggers.json."""
import fnmatch, json, logging, os, threading, time
import actions, core

def load_triggers(path="triggers.json"):
    if not os.path.exists(path):
        return [], ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return core.validate_triggers(raw), ""
    except Exception as e:
        return [], f"triggers.json error: {e}"

class TriggerWatcher:
    def __init__(self, on_trigger, is_enabled, exclude_hwnd=0):
        self.on_trigger = on_trigger
        self.is_enabled = is_enabled
        self.exclude_hwnd = exclude_hwnd
        self.triggers = []
        self._stop = threading.Event()
        self._thread = None
        self._seen_files = {}
        self._seen_titles = {}
        self._last_fire = {}

    def reload(self, path="triggers.json"):
        items, err = load_triggers(path)
        self.triggers = items
        self._seen_files.clear()
        self._seen_titles.clear()
        for t in items:
            if t["type"] == "new_file":
                self._seen_files[t["name"]] = self._scan_dir(t["path"], t["pattern"])
            elif t["type"] == "window_title":
                self._seen_titles[t["name"]] = False
        return len(items), err

    def start(self):
        self.reload()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _scan_dir(self, folder, pattern):
        root = os.path.expanduser(folder)
        if not os.path.isdir(root):
            return set()
        try:
            return {e for e in os.listdir(root) if fnmatch.fnmatch(e.lower(), pattern.lower())}
        except OSError:
            return set()

    def _loop(self):
        while not self._stop.wait(2.0):
            if not self.is_enabled() or not self.triggers:
                continue
            now = time.monotonic()
            win_titles = None
            for t in list(self.triggers):
                name = t["name"]
                if now - self._last_fire.get(name, 0.0) < t["cooldown_sec"]:
                    continue
                if t["type"] == "new_file":
                    cur = self._scan_dir(t["path"], t["pattern"])
                    prev = self._seen_files.get(name, set())
                    added = sorted(cur - prev)
                    self._seen_files[name] = cur
                    if added:
                        self._last_fire[name] = now
                        detail = os.path.join(os.path.expanduser(t["path"]), added[0])
                        self._fire(t, detail)
                elif t["type"] == "window_title":
                    if win_titles is None:
                        try:
                            win_titles = actions.list_windows(exclude_hwnd=self.exclude_hwnd)
                        except Exception as e:
                            logging.debug("trigger window scan failed: %s", e)
                            win_titles = []
                    matched = next((w for w in win_titles if t["match"].lower() in w.lower()), "")
                    was = self._seen_titles.get(name, False)
                    self._seen_titles[name] = bool(matched)
                    if matched and not was:
                        self._last_fire[name] = now
                        self._fire(t, matched)

    def _fire(self, trigger, detail):
        try:
            self.on_trigger(trigger, detail)
        except Exception as e:
            logging.warning("trigger '%s' callback failed: %s", trigger["name"], e)

import threading, time
import pyautogui
from pynput import keyboard

pyautogui.FAILSAFE = False  # replaced by the watcher below, which ignores an already-parked mouse

class KillSwitch:
    """Physical Esc, or moving the mouse into a corner of the main screen."""
    def __init__(self):
        self.stop = threading.Event()
        keyboard.Listener(win32_event_filter=self._key).start()
        threading.Thread(target=self._corners, daemon=True).start()

    def new_run(self):
        self.stop = threading.Event()
        return self.stop

    def _key(self, msg, data):
        if data.vkCode == 0x1B and msg in (0x100, 0x104) and not data.flags & 0x10:  # not injected
            self.stop.set()
        return True

    def _corners(self):
        w, h = pyautogui.size()
        was_inside = True
        while True:
            x, y = pyautogui.position()
            inside = x in (0, 1, w - 2, w - 1) and y in (0, 1, h - 2, h - 1)
            if inside and not was_inside:
                self.stop.set()
            was_inside = inside
            time.sleep(0.05)

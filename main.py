import ctypes, logging, os, sys
from logging.handlers import RotatingFileHandler
from tkinter import messagebox
ctypes.windll.shcore.SetProcessDpiAwareness(2)  # must run before screen libraries load

from dotenv import load_dotenv
load_dotenv()
import core

error = core.config_error(os.environ)
if error:
    messagebox.showerror("DeskPilot setup", error)
    sys.exit(1)
os.makedirs("logs", exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                    handlers=[RotatingFileHandler("logs/deskpilot.log", maxBytes=500_000, backupCount=3, encoding="utf-8")])

from ui import App
App().run()

# -*- coding: utf-8 -*-
"""在本地按 1.0 缩放、右下角启动（避免被系统 DPI 虚拟化缩成 0.4）"""
import sys, os, ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M
from PySide6.QtWidgets import QApplication

M.CFG["scale"] = float(os.environ.get("CATPET_SCALE", "1.0"))
M.CFG["corner"] = "br"
M.CFG["x"] = M.CFG["y"] = None

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
pet = M.CatPet()
pet.show()
M.start_hooks()
sys.exit(app.exec())

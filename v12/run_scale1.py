import sys, os, ctypes
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception as e:
    print("dpi", e)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M
from PySide6.QtWidgets import QApplication
M.CFG["scale"] = 1.0
M.CFG["corner"] = "free"
M.CFG["x"], M.CFG["y"] = 30, 300
app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
pet = M.CatPet()
pet.show()
print("S=%s W=%s H=%s dpr=%s" % (pet.S, pet.W, pet.H, pet.devicePixelRatioF()), flush=True)
M.start_hooks()
sys.exit(app.exec())

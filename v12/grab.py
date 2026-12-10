import sys, os, ctypes
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtCore import Qt

scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
out   = sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\Shu JM\Doubao\chats\2026-12-08\new-chat\catpet\build\v12_grab.png"

M.CFG["scale"] = scale
app = QApplication([])
pet = M.CatPet()
pet.pose = "idle"
pm = pet.grab()
print("grab", pm.width(), pm.height(), "expected", pet.W, pet.H, flush=True)
img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
img.save(out)
# 合成到浅灰底，便于查看
canvas = QImage(img.width(), img.height(), QImage.Format_ARGB32)
canvas.fill(QColor(236, 238, 242))
p = QPainter(canvas); p.drawImage(0, 0, img); p.end()
canvas.save(out.replace(".png", "_bg.png"))
print("saved", flush=True)

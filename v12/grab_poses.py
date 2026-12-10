import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as M
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QColor
scale=1.0
app=QApplication([])
M.CFG["scale"]=scale
pet=M.CatPet()
base=r"C:\Users\Shu JM\Doubao\chats\2026-12-08\new-chat\catpet\build"
for pose in ("idle","L","R","M"):
    pet.pose=pose
    pet.lit={}; pet.mouse_dx=0; pet.mouse_dy=0; pet.lean=0.0; pet.breath=1.0
    pm=pet.grab(); img=pm.toImage().convertToFormat(QImage.Format_ARGB32)
    canvas=QImage(img.width(),img.height(),QImage.Format_ARGB32); canvas.fill(QColor(236,238,242))
    p=QPainter(canvas); p.drawImage(0,0,img); p.end()
    canvas.save(base+r"\v12_pose_%s.png"%pose)
print("done")

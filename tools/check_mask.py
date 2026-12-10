# -*- coding: utf-8 -*-
"""对比：开启 setMask 与关闭 setMask 时，猫渲染出来是否有差别（查耳朵被裁的真正原因）。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion
from PySide6.QtCore import QRect

app = QApplication(sys.argv)
pet = m.CatPet()
pet.resize(pet.W, pet.H)

CASES = [
    ("idle", 0.0, 0.0, 0.0),
    ("M", -6.0, -13.0, -7.0),
    ("M", 6.0, 13.0, 5.0),
    ("L", -4.0, -10.0, 0.0),
]

out = []
for pose, lean, dx, dy in CASES:
    pet.pose = pose
    pet.lean = lean
    pet.cat_dx = dx
    pet.cat_dy = dy
    pet.bob = 0.0

    # A: 正常（带 setMask）
    pet._mask_key = None
    pet._rebuild_mask(force=True)
    a = pet.grab().toImage()

    # B: 关掉 setMask
    pet.setMask(QRegion())
    pet.update()
    app.processEvents()
    b = pet.grab().toImage()

    diff = 0
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixelColor(x, y).alpha() != b.pixelColor(x, y).alpha():
                diff += 1
    print("%-5s lean=%5.1f dx=%6.1f dy=%5.1f -> 被 mask 削掉/改变的像素: %d" % (pose, lean, dx, dy, diff))

    canvas = QPixmap(a.size())
    canvas.fill(QColor(255, 255, 255, 255))
    p = QPainter(canvas)
    p.drawImage(0, 0, a)
    p.end()
    fn = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_mask_%s_%d.png" % (pose, int(lean)))
    canvas.save(fn)
    out.append(fn)

print("saved", out)
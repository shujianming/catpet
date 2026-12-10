# -*- coding: utf-8 -*-
"""大尺寸预览：强制 S=1.0 渲染，方便检查细节（爪层接缝、边缘等）。

用法： python tools/preview_big.py [idle|L|R|M]
输出： preview_big.png（项目根目录）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main as m
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

m.CFG["scale"] = 1.0
m.CFG["corner"] = "br"

app = QApplication(sys.argv)
posed = sys.argv[1] if len(sys.argv) > 1 else "idle"

pet = m.CatPet()
pet.resize(pet.W, pet.H)
pet.pose = posed
if posed == "M":
    pet.mouse_dx = pet.mouse_range_x * 0.5
    pet.mouse_dy = -pet.mouse_range_y * 0.4
    pet.cat_dx = pet.mouse_dx * 0.85
    pet.cat_dy = pet.mouse_dy * 0.75
    pet.lean = -5.0
pet.tick()
pet.pose = posed

pm = pet.grab()

canvas = QPixmap(pm.size())
p = QPainter(canvas)
p.fillRect(canvas.rect(), QColor(235, 238, 242))
p.drawPixmap(0, 0, pm)
p.end()

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "preview_big.png")
canvas.save(out)
print("saved", out, pm.size())
# -*- coding: utf-8 -*-
"""把小猫渲染成一张预览图（不显示真实窗口），用于文档 / 分享。

用法： python tools/preview.py [idle|L|R|M]
输出： preview.png（在项目根目录）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main as m
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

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
if posed in ("L", "R"):
    pet.on_key_down(0x46 if posed == "L" else 0x4A)
    pet.pose = posed
    pet.lean = -4.0 if posed == "L" else 4.0
pet.tick()
pet.pose = posed
if posed == "M":
    pet.cat_dx = pet.mouse_dx * 0.85
    pet.cat_dy = pet.mouse_dy * 0.75

pm = pet.grab()

# 铺一个中性渐变底，方便看清透明边缘
canvas = QPixmap(pm.size())
canvas.fill(QColor(0, 0, 0, 0))
p = QPainter(canvas)
g = QLinearGradient(0, 0, canvas.width(), canvas.height())
g.setColorAt(0.0, QColor(238, 241, 246))
g.setColorAt(1.0, QColor(206, 214, 226))
p.fillRect(canvas.rect(), g)
p.drawPixmap(0, 0, pm)
p.end()

out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "preview.png")
canvas.save(out)
print("saved", out, pm.size())
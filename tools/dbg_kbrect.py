# -*- coding: utf-8 -*-
"""调试：把键盘矩形涂成半透明红，一眼看出哪些猫的像素盖在键盘上。

输出 build/_dbg_kbrect.png
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main as m
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

m.CFG["scale"] = 1.0
app = QApplication(sys.argv)
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

pet = m.CatPet()
pet.resize(pet.W, pet.H)
pet.pose = "idle"

# 正常的层次：猫 → 键盘（这里换成红色矩形）→ 阴影 → 爪 → 鼠标
pm = QPixmap(pet.W, pet.H)
pm.fill(QColor(0, 0, 0, 0))
p = QPainter(pm)
pet.draw_cat(p)
p.setPen(Qt.NoPen)
p.setBrush(QColor(255, 0, 0, 90))
p.drawRect(QRectF(pet.KB_X, pet.KB_Y, pet.KB_W, pet.KB_H))
pet.draw_cat_shadow(p)
pet.draw_paws(p)
pet.draw_mouse(p)
p.end()

canvas = QPixmap(pm.size())
c = QPainter(canvas)
c.fillRect(canvas.rect(), QColor(0, 120, 200))
c.drawPixmap(0, 0, pm)
c.end()
canvas.save(os.path.join(root, "build", "_dbg_kbrect.png"))
print("ok", pet.KB_X, pet.KB_Y, pet.KB_W, pet.KB_H)
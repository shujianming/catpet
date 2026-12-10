# -*- coding: utf-8 -*-
"""对比：有爪层 / 无爪层，以及爪层单独一张，定位"右爪看起来怪"的原因。

输出 build/_probe_A.png（正常）、build/_probe_B.png（去掉爪层）、build/_probe_P.png（只画爪层）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main as m
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

m.CFG["scale"] = 1.0
app = QApplication(sys.argv)
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

pet = m.CatPet()
pet.resize(pet.W, pet.H)
pet.pose = "idle"
pet.lean = 0.0
pet.cat_dx = pet.cat_dy = 0.0


def flat(pm, path):
    canvas = QPixmap(pm.size())
    p = QPainter(canvas)
    p.fillRect(canvas.rect(), QColor(0, 120, 200))
    p.drawPixmap(0, 0, pm)
    p.end()
    canvas.save(path)


flat(pet.grab(), os.path.join(root, "build", "_probe_A.png"))

saved = pet.paw.get("idle")
pet.paw["idle"] = []
flat(pet.grab(), os.path.join(root, "build", "_probe_B.png"))
pet.paw["idle"] = saved

# 只画爪层
pm = QPixmap(pet.W, pet.H)
pm.fill(QColor(0, 0, 0, 0))
p = QPainter(pm)
pet.draw_paws(p)
p.end()
flat(pm, os.path.join(root, "build", "_probe_P.png"))
print("ok", pet.W, pet.H)
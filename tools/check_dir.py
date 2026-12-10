# -*- coding: utf-8 -*-
"""校验：真实鼠标往右/往下移动时，小鼠标是否按“面对面镜像”往左/往上走。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
pet = m.CatPet()
pet.resize(pet.W, pet.H)

# 关掉自动衰减与自动归零，只看映射符号
def feed(dx, dy):
    pet.mouse_dx = 0.0
    pet.mouse_dy = 0.0
    m.BRIDGE.mdx = dx
    m.BRIDGE.mdy = dy
    pet.tick()
    return pet.mouse_dx, pet.mouse_dy

print("S =", pet.S)
print("真实鼠标 右移 +120 -> 小鼠标 dx =", round(feed(120, 0)[0], 2), "(应为负)")
print("真实鼠标 左移 -120 -> 小鼠标 dx =", round(feed(-120, 0)[0], 2), "(应为正)")
print("真实鼠标 下移 +120 -> 小鼠标 dy =", round(feed(0, 120)[1], 2), "(应为负)")
print("真实鼠标 上移 -120 -> 小鼠标 dy =", round(feed(0, -120)[1], 2), "(应为正)")
print("鼠标与键盘间隙(px) =", round(pet.KB_X - (pet.mouse_x0 + pet.mouse_w / 2), 1))
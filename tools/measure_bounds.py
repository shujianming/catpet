# -*- coding: utf-8 -*-
"""测量：猫在不同姿态/倾斜/晃动下，实际占用的像素范围。
用来确定 CAT_X / CAT_TOP 需要留多少余量，才不会被窗口边界裁掉。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main as m
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QPainter, QPixmap, QRegion, QBitmap
from PySide6.QtCore import QRectF

app = QApplication(sys.argv)
pet = m.CatPet()
S = pet.S
W, H = int(pet.W), int(pet.H)
w, h = int(pet.CAT_W), int(pet.CAT_H)
cx = pet.CAT_X + w / 2

print("S=%.2f  W,H=%d,%d  CAT_W=%.1f CAT_H=%.1f  CAT_X=%.1f CAT_TOP=%.1f KB_Y=%.1f"
      % (S, W, H, pet.CAT_W, pet.CAT_H, pet.CAT_X, pet.CAT_TOP, pet.KB_Y))

# 晃动上限（tick 里：cat_dx = mouse_dx*0.85，mouse_dx 夹在 ±mouse_range_x）
sway_x = pet.mouse_range_x * 0.85
sway_y = pet.mouse_range_y * 0.75
bob = 1.2 * S
print("sway: ±%.1f x, ±%.1f y, bob ±%.1f" % (sway_x, sway_y, bob))

worst_l = worst_t = worst_r = worst_b = 0
for pose, pm in pet.pix.items():
    for lean in [x / 2.0 for x in range(-13, 14)]:
        img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.translate(cx, pet.KB_Y); p.rotate(lean); p.translate(-cx, -pet.KB_Y)
        p.drawPixmap(QRectF(pet.CAT_X, pet.CAT_TOP, w, h), pm, QRectF(pm.rect()))
        p.end()
        am = img.createAlphaMask()
        reg = QRegion(QBitmap.fromImage(am))
        if reg.isEmpty():
            continue
        br = reg.boundingRect()
        left, top, right, bottom = br.left(), br.top(), br.right(), br.bottom()
        worst_l = min(worst_l, left - sway_x) if worst_l else left - sway_x
        worst_t = min(worst_t, top - sway_y - bob) if worst_t else top - sway_y - bob
        worst_r = max(worst_r, right + sway_x)
        worst_b = max(worst_b, bottom + sway_y + bob)
        if (left - sway_x) < 0 or (top - sway_y - bob) < 0:
            print("  !! 越界 pose=%s lean=%.1f  left=%.0f top=%.0f  (需 %.1f / %.1f)"
                  % (pose, lean, left - sway_x, top - sway_y - bob,
                     sway_x - left, sway_y + bob - top))

print("含晃动的整体包围盒: left=%.1f top=%.1f right=%.1f bottom=%.1f  (窗口 %d x %d)"
      % (worst_l, worst_t, worst_r, worst_b, W, H))
print("左边余量 %.1f  顶边余量 %.1f  右边余量 %.1f  底边余量 %.1f"
      % (worst_l, worst_t, W - worst_r, H - worst_b))
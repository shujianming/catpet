# -*- coding: utf-8 -*-
"""把四帧猫图拆成"身体层 + 前爪层"（方案 B：分层拼装）。

输出到 assets/layers/：
  body_idle.png / body_L.png / body_R.png / body_M.png   抠掉了压在键盘上的前爪
  pawL_idle.png / pawR_idle.png                          待机时按在键盘上的两只爪
  pawR_liftL.png                                         左爪敲键时仍按在键上的右爪
  pawL_liftR.png                                         右爪敲键时仍按在键上的左爪
  pawLM_M.png / pawR_M.png                               伸爪搭鼠标时的左爪（伸出去那只）与右爪

裁剪框按归一化坐标固定，运行时按同一套坐标贴回，保证与身体严丝合缝。
蒙版用"爪子自身 alpha + 框内收边"，不再用椭圆——椭圆装不下爪尖，
会把爪子外角切掉（这正是之前"爪子缺一块"的直接原因）。
"""
import os
from PIL import Image, ImageChops, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets")
OUT = os.path.join(SRC, "layers")
os.makedirs(OUT, exist_ok=True)

# 猫画布 660x792（顶部 23px 已裁掉，底部留 32px 透明余量）
CANVAS = (660, 827)
RIM = 654.0          # 键盘后沿在画布上的 y（与 main.py 的 KB_Y 对应）

# 前爪裁剪框（归一化 u0, v0, u1, v1），与 main.py 的 PAW_BOX 完全一致。
# 框必须完整包住爪子并留 ~20px 余量：收边带落在空白处，爪子边缘才不会被打薄。
PAW_BOX = {
    "L":  (0.035, 0.760, 0.560, 1.000),   # 待机/抬爪时的左爪（画面左侧）
    "R":  (0.440, 0.760, 0.990, 1.000),   # 待机/抬爪时的右爪（画面右侧）
    "LM": (0.010, 0.740, 0.420, 1.000),   # 伸爪帧里伸向鼠标的那只左爪
}
RAMP = 9             # 框边收边宽度（像素）


def mask_of(frame, key):
    """爪子蒙版：取爪子 alpha 轮廓，并向框边 9px 内平滑归零。"""
    w, h = frame.size
    u0, v0, u1, v1 = PAW_BOX[key]
    x0, y0 = int(u0 * w), int(v0 * h)
    x1, y1 = int(round(u1 * w)), int(round(v1 * h))
    rect = (x0, y0, x1, y1)
    bw, bh = x1 - x0, y1 - y0

    a = frame.crop(rect).getchannel("A")
    m = a.point(lambda v: 255 if v > 6 else 0)
    m = m.filter(ImageFilter.MaxFilter(5))       # 外扩 2px，保住毛边
    m = m.filter(ImageFilter.GaussianBlur(1.0))

    ramp = Image.new("L", (bw, bh), 0)
    rp = ramp.load()
    for y in range(bh):
        for x in range(bw):
            d = min(x, y, bw - 1 - x, bh - 1 - y)
            rp[x, y] = 255 if d >= RAMP else int(255 * d / float(RAMP))
    m = ImageChops.multiply(m, ramp)

    full = Image.new("L", (w, h), 0)
    full.paste(m, (x0, y0))
    return full, rect


def cut(frame, key):
    m, rect = mask_of(frame, key)
    sprite = frame.crop(rect)
    sprite.putalpha(ImageChops.multiply(sprite.getchannel("A"), m.crop(rect)))
    return sprite, rect


def erase(frame, keys):
    """从身体层里挖掉爪子。

    现在全部传空列表：爪层和身体层是同源像素，直接在身体上面再叠一层就行，
    挖掉反而会在挖孔与贴回之间留下一像素的接缝（缩放重采样时对不齐，透出底色）。
    """
    out = frame.copy()
    for key in keys:
        m, _ = mask_of(frame, key)
        out.putalpha(ImageChops.multiply(out.getchannel("A"), ImageChops.invert(m)))
    return out


def bottom_ramp(size, v0=0.962, p=1.2):
    """下缘渐隐的纵向权重：v0 以上为 1，到画面最底部平滑降到 0。"""
    w, h = size
    ramp = Image.new("L", (1, h))
    px = ramp.load()
    top = int(v0 * h)
    for y in range(h):
        if y <= top:
            a = 255
        else:
            t = min(1.0, (y - top) / float(h - top))
            a = int(round(255 * ((1.0 - t) ** p)))
        px[0, y] = a
    return ramp.resize((w, h))


# 键盘左沿在画面里的归一化位置：(KB_X - CAT_X) / CAT_W
U_KB = (84.0 - 28.0) / 330.0


def bake_body(frame):
    """下缘渐隐：只在画布最底下 38px 把 alpha 收到 0。

    以前是"键盘左边一整条都不透明、只渐隐 u<U_KB"，那是因为爪子原本烘在身体层里、
    爪尖一淡就成了白雾；现在爪子是独立图层、整块实心贴回去，不再需要那条竖着切的边界
    （u=U_KB 处会留下一道竖直接缝，抬爪姿态的胳膊也会被横着切一刀）。
    """
    w, h = frame.size
    ramp = bottom_ramp((w, h))
    out = frame.copy()
    out.putalpha(ImageChops.multiply(frame.getchannel("A"), ramp))
    return out


def shadow(frame, pose):
    """生成"键盘压在猫身上"的接触阴影层：只在猫轮廓内、贴着后沿往下变深。"""
    w, h = frame.size
    v0 = (RIM - 34.0) / h
    v1 = (RIM + 52.0) / h
    top = int(v0 * h)
    bot = int(round(v1 * h))
    ramp = Image.new("L", (1, h), 0)
    px = ramp.load()
    for y in range(h):
        if y <= top:
            a = 0
        else:
            t = min(1.0, (y - top) / float(bot - top))
            a = int(round(112 * (t ** 1.7)))
        px[0, y] = a
    ramp = ramp.resize((w, h))
    alpha = ImageChops.multiply(frame.getchannel("A"), ramp)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.putalpha(alpha)
    return out


def main():
    idle = Image.open(os.path.join(SRC, "cat_idle_s.png")).convert("RGBA")
    lift_l = Image.open(os.path.join(SRC, "cat_lift_l_s.png")).convert("RGBA")
    lift_r = Image.open(os.path.join(SRC, "cat_lift_r_s.png")).convert("RGBA")
    mouse = Image.open(os.path.join(SRC, "cat_mouse_s.png")).convert("RGBA")

    jobs = [
        # 姿态,  源帧,    挖掉的爪,       要导出的爪子
        ("idle", idle,   [],           [("L", "L"), ("R", "R")]),
        ("L",    lift_l, [],           [("R", "R")]),
        ("R",    lift_r, [],           [("L", "L")]),
        ("M",    mouse,  [],           [("LM", "LM"), ("R", "R")]),
    ]

    name_of = {"idle": "idle", "L": "liftL", "R": "liftR", "M": "M"}
    src_of = {"idle": idle, "L": lift_l, "R": lift_r, "M": mouse}
    for pose, frame, erases, sprites in jobs:
        body = bake_body(erase(frame, erases))
        body.save(os.path.join(OUT, "body_%s.png" % pose))
        print("body_%s.png" % pose)

        for side, key in sprites:
            sp, rect = cut(src_of[pose], key)
            fn = "paw%s_%s.png" % (side, name_of[pose])
            sp.save(os.path.join(OUT, fn))
            print(" ", fn, sp.size, rect)

        shadow(frame, pose).save(os.path.join(OUT, "shadow_%s.png" % pose))
        print("shadow_%s.png" % pose)


if __name__ == "__main__":
    main()
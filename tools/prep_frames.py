# -*- coding: utf-8 -*-
"""把四张抠好的绿幕帧统一到同一画布、统一尺寸，输出 assets/cat_*_s.png。

四张图都来自同一次构图（1402x1682，同一机位），所以**不能各自按 bbox 裁剪**，
否则姿势一变就把对齐关系弄丢了。改为：取四张的并集 bbox 一次性裁，再统一缩放。
"""
import os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "src")
OUT = os.path.join(ROOT, "assets")

FRAMES = {
    "cat_idle_s.png": "cat_idle_v3_cut.png",
    "cat_lift_l_s.png": "cat_lift_l_v3_cut.png",
    "cat_lift_r_s.png": "cat_lift_r_v3_cut.png",
    "cat_mouse_s.png": "cat_mouse_v8_cut.png",
}

TARGET_W = 660
PAD = 4
BOT_PAD = 32      # 底部透明余量，防止伸爪帧的爪尖被画布底边切掉


# 固定裁剪框（像素，基于四帧共同的 1402x1682 原图）。四帧同一机位，必须切同一个框，
# 否则抠图算法一调整、并集 bbox 一变，所有布局常量就得跟着重算。
FIXED_BOX = (0, 20, 1320, 1610)


def main():
    imgs = {k: Image.open(os.path.join(SRC, v)).convert("RGBA") for k, v in FRAMES.items()}

    x0, y0, x1, y1 = FIXED_BOX
    print("fixed crop", x0, y0, x1, y1, "->", x1 - x0, y1 - y0)

    tw = TARGET_W
    th = int(round((y1 - y0) * tw / float(x1 - x0)))

    # 四帧是分别生成的，身体下缘高度天然不一致。伸爪帧如果下缘比待机帧高，
    # 猫身和键盘前沿之间就会露出一条桌面，所以要把它整体下移、对齐胸口下缘。
    # 抬爪帧不用动（爪子本来就在原位）。
    def central_bottom(c):
        a = c.getchannel("A")
        lo = 0
        for x in range(int(tw * 0.30), int(tw * 0.70)):
            for y in range(th - 1, -1, -1):
                if a.getpixel((x, y)) > 60:
                    lo = max(lo, y)
                    break
        return lo

    def bottom_of(im):
        c = im.crop((x0, y0, x1, y1)).resize((tw, th), Image.LANCZOS)
        a = c.getchannel("A")
        low = 0
        for x in range(0, tw, 2):
            for y in range(th - 1, low, -1):
                if a.getpixel((x, y)) > 60:
                    low = max(low, y)
                    break
        return c, low

    canvases = {k: bottom_of(v) for k, v in imgs.items()}
    print("bottoms =", {k: v[1] for k, v in canvases.items()})

    ref = central_bottom(canvases["cat_idle_s.png"][0])
    cur = central_bottom(canvases["cat_mouse_s.png"][0])
    d = max(0, min(80, ref - cur))
    DY = {"cat_mouse_s.png": d}
    print("central bottoms idle=%d mouse=%d -> dy=%d" % (ref, cur, d))

    for name, (c, low) in canvases.items():
        dy = DY.get(name, 0)
        # 底部留一段透明余量：伸爪帧下移后爪子正好顶到画布底边，
        # 不补空间的话爪尖会被画布边界硬切（表现为"脚显示不全"）。
        moved = Image.new("RGBA", (tw, th + BOT_PAD), (0, 0, 0, 0))
        moved.paste(c, (0, dy))
        c = moved
        c.save(os.path.join(OUT, name))
        print("saved", name, c.size, "dy=%d" % dy)

    # 顺带打印 idle 帧的爪底轮廓，方便定 PAW_BOX / 布局
    idle = Image.open(os.path.join(OUT, "cat_idle_s.png")).convert("RGBA")
    a = idle.getchannel("A")
    W, H = idle.size
    print("canvas", W, H)
    print("bottom profile (u -> v_max):")
    for i in range(0, 21):
        u = i / 20.0
        x = min(W - 1, int(u * (W - 1)))
        col = [a.getpixel((x, y)) for y in range(H)]
        ys = [y for y, v in enumerate(col) if v > 40]
        vm = (max(ys) / float(H)) if ys else -1
        print("  u=%.2f v_max=%.3f" % (u, vm))


if __name__ == "__main__":
    main()
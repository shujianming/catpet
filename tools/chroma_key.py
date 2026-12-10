# -*- coding: utf-8 -*-
"""把绿幕猫图抠成透明 PNG。

d = G - max(R, B)：绿幕上 d 很大（约 140+），猫身上 d 很小。
按 d 做软键，再对半透明边缘做去绿溢出（despill），最后按 alpha 裁掉四周空白。
"""
import sys
from PIL import Image

T0, T1 = 30, 60          # s 在 T0 以下完全不透明，T1 以上完全透明


def key(src_path, dst_path, pad=0):
    im = Image.open(src_path).convert("RGBA")
    w, h = im.size
    px = im.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            s = min(g - r, g - b)
            luma = 0.3 * r + 0.6 * g + 0.1 * b
            # 绿幕投下的深绿阴影绝对差值不大，但整体很暗且绿是最大通道——单独清掉，
            # 否则会在爪子底下留一层灰黑色残影。
            if luma < 112 and g >= r and g >= b and s > 18:
                al = 0
            elif s <= T0:
                al = 255
            elif s >= T1:
                al = 0
            else:
                al = int(round(255 * (T1 - s) / float(T1 - T0)))
            if al == 0:
                px[x, y] = (0, 0, 0, 0)
                continue
            if 0 < al < 255:
                # 半透明边缘是"猫毛 x alpha + 绿幕 x (1-alpha)"的混合，
                # 直接留着会挂一圈绿灰色的毛边。这里按绿幕色做一次反混合，
                # 把猫毛的本色解出来，边缘才不会是剪出来的硬边。
                af = al / 255.0
                ga, gb, gc = 20.0, 170.0, 88.0
                r = int(max(0, min(255, (r - ga * (1 - af)) / af)))
                g = int(max(0, min(255, (g - gb * (1 - af)) / af)))
                b = int(max(0, min(255, (b - gc * (1 - af)) / af)))
            if s > 0:
                # 去绿溢出：绿通道不超过蓝、红里的较大者
                m = max(r, b)
                if g > m:
                    g = m
            px[x, y] = (r, g, b, min(a, al))

    # 修边：绿幕在猫毛边缘会留下一圈绿灰色的"脏边"（半透明像素颜色被绿幕污染，
    # 合成到任何底色上都像剪贴画）。先把 matte 往里收 2px、再轻微羽化，
    # 把脏边整圈切掉，轮廓就变回毛边而不是多边形。
    from PIL import ImageFilter
    a = im.getchannel("A")
    a = a.filter(ImageFilter.MinFilter(5))
    a = a.filter(ImageFilter.GaussianBlur(1.1))
    im.putalpha(a)

    # 补洞：绿幕的绿色反光会打在猫毛上，把爪子内部抠出一些窟窿。
    # 从画面外框做一次泛洪，凡是"没被外面连到"的透明像素，都是内部窟窿，填成不透明。
    W, H = im.size
    ap = im.load()
    from collections import deque
    seen = bytearray(W * H)
    q = deque()
    for x in range(W):
        for y in (0, H - 1):
            if ap[x, y][3] < 128 and not seen[y * W + x]:
                seen[y * W + x] = 1
                q.append((x, y))
    for y in range(H):
        for x in (0, W - 1):
            if ap[x, y][3] < 128 and not seen[y * W + x]:
                seen[y * W + x] = 1
                q.append((x, y))
    while q:
        cx, cy = q.popleft()
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < W and 0 <= ny < H:
                i = ny * W + nx
                if not seen[i] and ap[nx, ny][3] < 128:
                    seen[i] = 1
                    q.append((nx, ny))

    filled = 0
    R = 7
    for y in range(H):
        for x in range(W):
            i = y * W + x
            r, g, b, a = ap[x, y]
            if a >= 128 or seen[i]:
                continue
            # 内部窟窿：颜色取周围不透明像素的平均值，别用原色（原色是绿幕/暗影，
            # 直接用会在爪子上糊出一块黑或绿的斑）
            sr = sg = sb = n = 0
            for yy in range(max(0, y - R), min(H, y + R + 1)):
                for xx in range(max(0, x - R), min(W, x + R + 1)):
                    rr, gg, bb, aa = ap[xx, yy]
                    if aa >= 200:
                        sr += rr; sg += gg; sb += bb; n += 1
            if n == 0:
                continue
            ap[x, y] = (sr // n, sg // n, sb // n, 255)
            filled += 1
    print("filled holes:", filled)

    # 按 alpha 包围盒裁掉四周透明区（pad 为负数时保留整幅画布，多帧对齐用）
    if pad >= 0:
        bbox = im.getbbox()
        if bbox:
            x0, y0, x1, y1 = bbox
            x0 = max(0, x0 - pad); y0 = max(0, y0 - pad)
            x1 = min(w, x1 + pad); y1 = min(h, y1 + pad)
            im = im.crop((x0, y0, x1, y1))
    im.save(dst_path)
    print("saved", dst_path, im.size)


if __name__ == "__main__":
    pad = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    key(sys.argv[1], sys.argv[2], pad)
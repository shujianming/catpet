# -*- coding: utf-8 -*-
"""
桌面小猫 · 键鼠联动

  · 真实键盘按下 -> 小猫面前的小键盘对应键亮起 + 小猫抬爪敲下去
  · 真实鼠标移动 -> 小猫伸爪推桌上的小鼠标，小鼠标跟着移动
  · 真实鼠标点击/滚轮 -> 小鼠标高亮 + 小猫跟着点一下

窗口为无边框、透明、置顶、鼠标穿透，不会挡住桌面操作。
托盘图标右键可切换大小 / 位置 / 显示隐藏 / 退出。
"""

import json
import math
import os
import sys
import ctypes
import ctypes.wintypes as _wt
import threading
import time

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBitmap,
    QBrush,
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QRegion,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

# ---------------------------------------------------------------- 路径 / 配置

# 打包成 exe 后素材在临时解包目录里，配置则写到 %APPDATA%\CatPet
FROZEN = getattr(sys, "frozen", False)
if FROZEN:
    BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    CFG_DIR = os.path.join(os.environ.get("APPDATA", BASE), "CatPet")
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
    CFG_DIR = BASE
ASSETS = os.path.join(BASE, "assets")
CFG_PATH = os.path.join(CFG_DIR, "config.json")
try:
    os.makedirs(CFG_DIR, exist_ok=True)
except Exception:
    pass

# ver 用来在升级后重置默认值（v2：默认缩放改成 0.5，并记住拖拽位置）
DEFAULT_CFG = {"ver": 2, "scale": 0.5, "corner": "br", "visible": True, "x": None, "y": None}

CFG = dict(DEFAULT_CFG)
try:
    with open(CFG_PATH, "r", encoding="utf-8") as f:
        CFG.update(json.load(f))
except Exception:
    pass

if CFG.get("ver") != DEFAULT_CFG["ver"]:
    # 老配置沿用了 1.0 的缩放，直接搬过来会让窗口很大，这里重置为新的默认值
    CFG["ver"] = DEFAULT_CFG["ver"]
    CFG["scale"] = DEFAULT_CFG["scale"]
    CFG["x"] = CFG["y"] = None
    CFG["corner"] = DEFAULT_CFG["corner"]
    try:
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(CFG, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

DEBUG = os.environ.get("CATPET_DEBUG") == "1"
_debug_file = os.path.join(BASE, "debug.log")


def dlog(msg):
    if not DEBUG:
        return
    try:
        with open(_debug_file, "a", encoding="utf-8") as f:
            f.write("%.3f  %s\n" % (time.time() % 1000, msg))
    except Exception:
        pass


def save_cfg():
    try:
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(CFG, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------- 键位表
# (显示文字, 宽度单位, 虚拟键码)  一行共 15 个单位宽

VK_BACK, VK_TAB, VK_CAPS, VK_ENTER = 0x08, 0x09, 0x14, 0x0D
VK_SHIFT_L, VK_SHIFT_R = 0xA0, 0xA1
VK_CTRL_L, VK_CTRL_R = 0xA2, 0xA3
VK_ALT_L, VK_ALT_R = 0xA4, 0xA5
VK_WIN_L, VK_WIN_R = 0x5B, 0x5C
VK_SPACE, VK_MENU = 0x20, 0x5D
VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN = 0x25, 0x26, 0x27, 0x28
VK_FN = 0xFF  # 占位，无对应真实键

DIGITS = list("1234567890")
LETTERS_1 = list("QWERTYUIOP")
LETTERS_2 = list("ASDFGHJKL")
LETTERS_3 = list("ZXCVBNM")

ROWS = [
    [("`", 1, 0xC0)]
    + [(c, 1, 0x30 + int(c)) for c in DIGITS]
    + [("-", 1, 0xBD), ("=", 1, 0xBB), ("Back", 2, VK_BACK)],
    [("Tab", 1.5, VK_TAB)]
    + [(c, 1, ord(c)) for c in LETTERS_1]
    + [("[", 1, 0xDB), ("]", 1, 0xDD), ("\\", 1.5, 0xDC)],
    [("Caps", 1.75, VK_CAPS)]
    + [(c, 1, ord(c)) for c in LETTERS_2]
    + [(";", 1, 0xBA), ("'", 1, 0xDE), ("Enter", 2.25, VK_ENTER)],
    [("Shift", 2.25, VK_SHIFT_L)]
    + [(c, 1, ord(c)) for c in LETTERS_3]
    + [(",", 1, 0xBC), (".", 1, 0xBE), ("/", 1, 0xBF), ("Shift", 2.75, VK_SHIFT_R)],
    [("Ctrl", 1.25, VK_CTRL_L), ("Win", 1.25, VK_WIN_L), ("Alt", 1.25, VK_ALT_L),
     ("", 5.5, VK_SPACE), ("Alt", 1.25, VK_ALT_R), ("Ctrl", 1.25, VK_CTRL_R),
     ("<", 0.5, VK_LEFT), ("^", 0.5, VK_UP), ("v", 0.5, VK_DOWN), (">", 0.5, VK_RIGHT)],
]

# 前爪层：四帧素材里"压在键盘上的那只爪"已经单独切成了一张透明 PNG（见 tools/build_layers.py）
# 这里记录每只爪在猫帧里的裁剪框（归一化 u0, v0, u1, v1），运行时按同一坐标贴回去
# v1.2 原始槽位（抬爪 L/R、鼠标 M 三种姿态仍然用它们，一格都不许动）
PAW_BOX = {
    "L": (0.257, 0.844, 0.493, 0.996),
    "R": (0.567, 0.844, 0.803, 0.996),
}
# idle（双爪放在键盘上、不打字不动鼠标）专用槽位：
# 按验收过的 130% 爪子重新量出来的位置和大小（用户对比图 idle130_final.png 实测）
PAW_BOX_IDLE = {
    "L": (0.1897, 0.7364, 0.5685, 0.9970),
    "R": (0.5024, 0.7537, 0.8697, 1.0013),
}
# 每种姿态要压在键盘上面画的爪子（左边=猫的右手，右边=猫的左手）
PAW_DRAW = {
    "idle": [("L", "pawL_idle.png"), ("R", "pawR_idle.png")],
    "L": [("R", "pawR_liftL.png")],
    "R": [("L", "pawL_liftR.png")],
    "M": [("R", "pawR_M.png")],
}
# 每种姿态要压在键盘上面画的爪子（左边=猫的右手，右边=猫的左手）
PAW_DRAW = {
    "idle": [("L", "pawL_idle.png"), ("R", "pawR_idle.png")],
    "L": [("R", "pawR_liftL.png")],
    "R": [("L", "pawL_liftR.png")],
    "M": [("R", "pawR_M.png")],
}


class Key:
    __slots__ = ("label", "units", "vk", "rect", "font_size", "row")

    def __init__(self, label, units, vk):
        self.label = label
        self.units = units
        self.vk = vk
        self.rect = QRectF()
        self.font_size = 10.0
        self.row = 0


KEYS = [Key(*r) for row in ROWS for r in row]
KEYS_BY_VK = {}
for _k in KEYS:
    KEYS_BY_VK.setdefault(_k.vk, []).append(_k)


# ---------------------------------------------------------------- 全局钩子


class Bridge(QObject):
    """把钩子线程采集到的事件安全地送进 GUI 线程。"""

    key_down = Signal(int)
    key_up = Signal(int)
    click = Signal(int)
    wheel = Signal(int)
    hotkey = Signal(str)

    def __init__(self):
        super().__init__()
        self.lock = threading.Lock()
        self.mdx = 0.0
        self.mdy = 0.0

    def take_move(self):
        with self.lock:
            dx, dy = self.mdx, self.mdy
            self.mdx = self.mdy = 0.0
        return dx, dy


BRIDGE = Bridge()

_KEYNAME_VK = {
    "shift": VK_SHIFT_L, "shift_l": VK_SHIFT_L, "shift_r": VK_SHIFT_R,
    "ctrl": VK_CTRL_L, "ctrl_l": VK_CTRL_L, "ctrl_r": VK_CTRL_R,
    "alt": VK_ALT_L, "alt_l": VK_ALT_L, "alt_r": VK_ALT_R, "alt_gr": VK_ALT_R,
    "cmd": VK_WIN_L, "cmd_l": VK_WIN_L, "cmd_r": VK_WIN_R,
    "space": VK_SPACE, "enter": VK_ENTER, "backspace": VK_BACK,
    "tab": VK_TAB, "caps_lock": VK_CAPS, "esc": 0x1B, "menu": VK_MENU,
    "left": VK_LEFT, "up": VK_UP, "right": VK_RIGHT, "down": VK_DOWN,
}


def vk_of(key):
    """尽可能把 pynput 的按键对象解析成 Windows 虚拟键码。"""
    vk = getattr(key, "vk", None)
    if isinstance(vk, int) and vk > 0:
        return vk
    val = getattr(key, "value", None)
    vk = getattr(val, "vk", None)
    if isinstance(vk, int) and vk > 0:
        return vk
    name = getattr(key, "name", None) or ""
    if name in _KEYNAME_VK:
        return _KEYNAME_VK[name]
    ch = getattr(key, "char", None)
    if ch and len(ch) == 1 and ch.isalpha():
        return ord(ch.upper())
    return None


def start_hooks():
    from pynput import keyboard, mouse

    held = set()

    def on_press(key):
        vk = vk_of(key)
        if not vk:
            return
        held.add(vk)
        BRIDGE.key_down.emit(vk)
        # 全局快捷键：Ctrl+Alt+Q 退出，Ctrl+Alt+H 显示/隐藏
        alt_ctrl = bool(held & {VK_CTRL_L, VK_CTRL_R}) and bool(held & {VK_ALT_L, VK_ALT_R})
        if alt_ctrl:
            if vk == ord("Q"):
                BRIDGE.hotkey.emit("quit")
            elif vk == ord("H"):
                BRIDGE.hotkey.emit("toggle")

    def on_release(key):
        vk = vk_of(key)
        if not vk:
            return
        held.discard(vk)
        BRIDGE.key_up.emit(vk)

    def on_move(x, y):
        if on_move.px is None:
            on_move.px, on_move.py = x, y
            return
        dx, dy = x - on_move.px, y - on_move.py
        on_move.px, on_move.py = x, y
        if dx or dy:
            with BRIDGE.lock:
                BRIDGE.mdx += dx
                BRIDGE.mdy += dy

    on_move.px = on_move.py = None

    def on_click(x, y, button, pressed):
        if pressed:
            BRIDGE.click.emit(0)

    def on_scroll(x, y, dx, dy):
        BRIDGE.wheel.emit(1 if dy > 0 else -1)

    kl = keyboard.Listener(on_press=on_press, on_release=on_release)
    ml = mouse.Listener(on_move=on_move, on_click=on_click, on_scroll=on_scroll)
    kl.daemon = True
    ml.daemon = True
    kl.start()
    ml.start()
    return kl, ml


# ---------------------------------------------------------------- 主窗口


def lerp(a, b, t):
    return a + (b - a) * t


if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _dwmapi = ctypes.windll.dwmapi
    _gdi32 = ctypes.windll.gdi32
    _MSG = _wt.MSG

    # 句柄是 64 位指针，必须声明原型，否则 ctypes 会按 32 位 int 传参把句柄截断
    _gdi32.CreateDIBSection.restype = ctypes.c_void_p
    _gdi32.CreateDIBSection.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_uint32,
    ]
    _dwmapi.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                              ctypes.c_void_p, ctypes.c_uint32]
    _dwmapi.DwmSetIconicThumbnail.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                              ctypes.c_uint32]
    _dwmapi.DwmSetIconicLivePreviewBitmap.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
    ]
    _dwmapi.DwmSetIconicThumbnail.restype = ctypes.c_long
    _dwmapi.DwmSetIconicLivePreviewBitmap.restype = ctypes.c_long

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32),
            ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    DWMWA_FORCE_ICONIC_REPRESENTATION = 7
    DWMWA_HAS_ICONIC_BITMAP = 10
    WM_DWMSENDICONICTHUMBNAIL = 0x0323
    WM_DWMSENDICONICLIVEPREVIEWBITMAP = 0x0326

    def qimage_to_hbitmap(img):
        """QImage -> DIB 段的 HBITMAP（交给 DWM 后用不着我们自己释放）。"""
        img = img.convertToFormat(QImage.Format_ARGB32)
        w_, h_ = img.width(), img.height()
        bi = _BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.biWidth = w_
        bi.biHeight = -h_          # 负数 = 自上而下，正好和 QImage 行序一致
        bi.biPlanes = 1
        bi.biBitCount = 32
        bi.biCompression = 0       # BI_RGB
        bits = ctypes.c_void_p()
        hbm = _gdi32.CreateDIBSection(
            None, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0
        )
        if not hbm:
            return None
        stride = img.bytesPerLine()
        ctypes.memmove(bits, bytes(img.constBits()), min(stride * h_, stride * h_))
        return hbm

    def key_is_down(vk):
        return bool(_user32.GetAsyncKeyState(vk) & 0x8000)
else:
    def key_is_down(vk):
        return True


class TaskbarAnchor(QWidget):
    """任务栏上的占位按钮：一张猫脸小卡片，整个压在任务栏底下，被点一下就通知小猫回来。

    为什么要这么绕：猫窗口是透明分层窗口，直接最小化会被 DWM 把最后一帧糊在桌面上；
    真隐藏又会让任务栏按钮一起消失，所以按钮由一个看不见的小窗口来挂。

    不能显示给用户——窗口挪到屏幕外，画面由 DWM 的"图标化缩略图"接口提供
    （内容是一张实拍猫脸卡片），所以任务栏悬停预览、Alt+Tab 里都能看到猫脸。
    """

    clicked = Signal()
    # 卡片比例要跟任务栏预览框一致（实测约 1.64:1），否则 DWM 会把猫脸压扁
    CARD = 177
    CARD_H = 108
    ASPECT = CARD / CARD_H

    def __init__(self, face_pm):
        super().__init__(None, Qt.Window)
        self._face = face_pm
        self.setWindowTitle("桌面小猫")
        self.setWindowIcon(QIcon(face_pm))
        self.setFixedSize(self.CARD, self.CARD_H)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._place_under_taskbar()

    def _place_under_taskbar(self):
        """窗口不显示给用户看：挪到屏幕外。

        缩略图/Alt+Tab 里的画面不靠截屏，而是靠 Windows 的“图标化缩略图”接口
        （DwmSetWindowAttribute + WM_DWMSENDICONICTHUMBNAIL），所以即使窗口在
        屏幕外，DWM 也能拿到我们给的猫脸卡片。
        """
        self.setFixedSize(self.CARD, self.CARD_H)
        self.move(-30000, -30000)

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawImage(0, 0, self.render_card(self.width(), self.height()))

    def render_card(self, w_, h_):
        """画一张"深灰底 + 居中猫脸"的卡片，供窗口绘制和 DWM 缩略图共用。

        猫脸按比例缩放（不裁剪、不拉伸），卡片比例固定成任务栏预览那块区域的比例
        （约 1.64:1），这样 DWM 把图往预览框里放的时候不会把脸压扁。
        """
        w_, h_ = max(16, int(w_)), max(16, int(h_))
        img = QImage(w_, h_, QImage.Format_ARGB32)
        img.fill(QColor(36, 38, 44))
        p = QPainter(img)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self._face is not None and not self._face.isNull():
            pm = self._face.scaled(w_, h_, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap((w_ - pm.width()) // 2, (h_ - pm.height()) // 2, pm)
        p.end()
        return img

    def showEvent(self, ev):
        """窗口露面后告诉 DWM：这个窗口永远用我给的位置图，别去截我屏幕外的内容。"""
        super().showEvent(ev)
        if sys.platform != "win32":
            return
        hwnd = ctypes.c_void_p(int(self.winId()))
        one = ctypes.c_int(1)
        _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        for attr in (DWMWA_FORCE_ICONIC_REPRESENTATION, DWMWA_HAS_ICONIC_BITMAP):
            try:
                hr = _dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(one), ctypes.sizeof(one))
                self._dbg(f"attr {attr} hr={hr}")
            except Exception as exc:
                self._dbg(f"attr {attr} exc {exc!r}")
                pass

    def _dbg(self, text):
        if not os.environ.get("CATPET_DEBUG"):
            return
        try:
            with open(os.path.join(os.environ.get("TEMP", "."), "catpet_thumb.log"),
                      "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except Exception:
            pass

    def nativeEvent(self, etype, msg):
        """DWM 来要缩略图 / Peek 画面时，直接把猫脸卡片递过去。"""
        if sys.platform == "win32":
            m = None
            try:
                m = _MSG.from_address(int(msg))
            except Exception as exc:
                self._dbg(f"parse fail {exc!r}")
            if m is not None:
                self._dbg(f"msg=0x{m.message:04x} lparam={m.lParam}")
                if m.message in (WM_DWMSENDICONICTHUMBNAIL,
                                 WM_DWMSENDICONICLIVEPREVIEWBITMAP) and self._face is not None:
                    side_w, side_h = self.width(), self.height()
                    # lParam 是 DWM 允许的最大尺寸：低 16 位=宽，高 16 位=高。
                    # 超过这个尺寸交上去会直接被判 E_INVALIDARG（缩略图变黑块）。
                    bw = m.lParam & 0xFFFF
                    bh = (m.lParam >> 16) & 0xFFFF
                    if bw and bh:
                        # 在系统允许的范围内，按预览框比例出图，避免被拉伸变形
                        side_w = max(32, bw)
                        side_h = max(24, min(bh, int(round(side_w / self.ASPECT))))
                    card = self.render_card(side_w, side_h)
                    hbm = qimage_to_hbitmap(card)
                    if hbm:
                        hwnd = ctypes.c_void_p(int(self.winId()))
                        if m.message == WM_DWMSENDICONICTHUMBNAIL:
                            hr = _dwmapi.DwmSetIconicThumbnail(hwnd, hbm, 0)
                        else:
                            hr = _dwmapi.DwmSetIconicLivePreviewBitmap(
                                hwnd, hbm, None, 0)
                        self._dbg(f"  -> iconic {side_w}x{side_h} hbm={hbm} hr={hr}")
                    else:
                        self._dbg("  -> hbitmap failed")
                    return True, 0
        return super().nativeEvent(etype, msg)

    def event(self, ev):
        if ev.type() == QEvent.WindowActivate:
            self.clicked.emit()
        return super().event(ev)


class CatPet(QWidget):
    FRAME_MS = 25

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        # 收进任务栏时，任务栏按钮上显示这个名字
        self.setWindowTitle("桌面小猫")

        # 拖拽
        self._drag_from = None
        self._drag_win = None
        self._drag_moved = False
        # 是否处于"收进任务栏"状态
        self._taskbar_mode = False

        self.S = float(CFG.get("scale", 1.0))

        # 猫的四帧姿态：待机 / 左爪敲 / 右爪敲 / 伸爪搭鼠标
        self.pix = {}
        for name, fn in (("idle", "cat_idle_s.png"),
                         ("L", "cat_lift_l_s.png"),
                         ("R", "cat_lift_r_s.png"),
                         ("M", "cat_mouse_s.png")):
            p = os.path.join(ASSETS, fn)
            img = QPixmap(p)
            if img.isNull():
                raise RuntimeError("缺少素材：" + p + "\n请确认 assets 目录内四张猫图都在。")
            self.pix[name] = img

        # 任务栏 / 托盘 / 预览用的猫脸：裁到整张脸（耳朵到鼻头），0.42 只够眼睛，会看成"半个脸"
        face_src = self.pix["idle"].copy(
            0, 0, self.pix["idle"].width(), int(self.pix["idle"].height() * 0.66)
        )
        icon_pm = face_src.scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.setWindowIcon(QIcon(icon_pm))
        # 任务栏预览里那张猫脸（大一点，避免放大糊）
        self._face_pm = face_src.scaled(240, 240, Qt.KeepAspectRatio,
                                        Qt.SmoothTransformation)

        # 任务栏占位窗口（收进任务栏时用它挂按钮）
        self._anchor = TaskbarAnchor(self._face_pm)
        self._anchor.clicked.connect(lambda: QTimer.singleShot(0, self.restore_from_taskbar))

        # 前爪层（分层素材）：缺了就退回"整帧硬切"，不至于打不开
        self.paw = {}
        for pose, items in PAW_DRAW.items():
            lst = []
            for side, fn in items:
                pm = QPixmap(os.path.join(ASSETS, "layers", fn))
                if pm.isNull():
                    lst = []
                    break
                lst.append((side, pm))
            self.paw[pose] = lst

        # 身体层：优先用带下缘渐隐的 body_*.png，缺了就退回整帧
        for name in list(self.pix.keys()):
            bp = os.path.join(ASSETS, "layers", "body_%s.png" % name)
            bpm = QPixmap(bp)
            if not bpm.isNull():
                self.pix[name] = bpm

        self.cat_aspect = self.pix["idle"].height() / self.pix["idle"].width()

        # 键盘压在猫身上的接触阴影（离线生成，按姿态各一张）
        self.shadow = {}
        for pose in ("idle", "L", "R", "M"):
            pm = QPixmap(os.path.join(ASSETS, "layers", "shadow_%s.png" % pose))
            self.shadow[pose] = None if pm.isNull() else pm

        # 姿态（idle / L / R / M 四帧硬切）
        self.pose = "idle"
        self.cat_dx = 0.0      # 姿态附带的整体位移（伸爪抓鼠标时整体跟着走）
        self.cat_dy = 0.0
        self.mouse_active_until = 0.0

        # 动画状态
        self.lean = 0.0
        self.lean_target = 0.0
        self.breath = 1.0
        self.bob = 0.0
        self.energy = 0.0
        self.t0 = time.time()

        # 按键点亮状态
        self.lit = {}          # vk -> 释放后的到期时间；held 时为 None 表示按住
        self.lit_keys = {}     # vk -> 是否按住

        # 小鼠标
        self.mouse_dx = 0.0    # 小鼠标相对中心偏移
        self.mouse_dy = 0.0
        self.wheel_glow = 0.0
        self.click_pulse = 0.0

        # 敲击计时
        self.strike_until = 0.0
        self.strike_side = None

        self._layout()

        BRIDGE.key_down.connect(self.on_key_down)
        BRIDGE.key_up.connect(self.on_key_up)
        BRIDGE.click.connect(self.on_click)
        BRIDGE.wheel.connect(self.on_wheel)
        BRIDGE.hotkey.connect(self.on_hotkey)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(self.FRAME_MS)

        self.place_window()

    # ------------------------------------------------------------ 布局计算

    def _layout(self):
        S = self.S
        # 猫的框宽。素材是 660x673（含向左伸出的前腿）
        self.CAT_W = 330 * S
        self.CAT_H = self.CAT_W * self.cat_aspect

        self.KB_W = 345 * S
        self.KB_H = 148 * S
        self.pad_x = 10 * S
        self.pad_y = 9 * S
        self.gap = 3.2 * S

        self.CAT_TOP = 23 * S
        # 键盘后沿压在猫身下缘之上 30px：猫是坐在键盘后面的
        self.KB_Y = self.CAT_TOP + self.CAT_H - 30 * S
        self.KB_X = 116 * S
        self.CAT_X = 20 * S

        self.W = int(self.KB_X + self.KB_W + 12 * S)
        self.H = int(self.KB_Y + self.KB_H + 14 * S)

        # 键位矩形（供 180° 旋转后绘制；坐标仍是未旋转的正确布局）
        unit = (self.KB_W - 2 * self.pad_x) / 15.0
        row_h = (self.KB_H - 2 * self.pad_y - 4 * self.gap) / 5.0
        self.key_h = row_h
        row_start = 0
        for ri, row in enumerate(ROWS):
            x = self.KB_X + self.pad_x
            y = self.KB_Y + self.pad_y + ri * (row_h + self.gap)
            for j, (label, units, vk) in enumerate(row):
                key = KEYS[row_start + j]
                key.rect = QRectF(x + 0.6 * S, y, units * unit - 1.2 * S, row_h)
                key.font_size = min(row_h * 0.42, unit * 0.44)
                key.row = ri
                x += units * unit
            row_start += len(row)

        # 小鼠标：32x52，摆在小猫伸出去那只左爪的爪尖左前方
        self.mouse_w = 32 * S
        self.mouse_h = 52 * S
        paw_x = self.CAT_X + 0.184 * self.CAT_W
        paw_y = self.CAT_TOP + 0.916 * self.CAT_H
        self.mouse_x0 = paw_x + 1 * S       # 中心点 x
        self.mouse_y0 = paw_y + 17 * S      # 中心点 y
        self.mouse_home = (self.mouse_x0, self.mouse_y0)
        self.mouse_range_x = 16 * S
        self.mouse_range_y = 10 * S

        self.setFixedSize(self.W, self.H)
        self._cat_regions = {}
        self._mask_key = None
        self._rebuild_mask(force=True)

    def _build_cat_regions(self):
        """每种姿态一份"猫的轮廓"区域。

        要点：setMask 除了限制点击，还会裁剪绘制。而猫在倾斜（lean）时是绕
        (cx, KB_Y) 旋转的——头顶离旋转轴最远，6° 就能横移十几像素。
        所以这里把每个姿态在若干倾斜角下各渲染一遍，取并集，
        这样无论猫倾斜到哪个角度，都不会被这块区域削掉耳朵。
        只在启动/换缩放时算一次。
        """
        if self._cat_regions:
            return
        w, h = int(self.CAT_W), int(self.CAT_H)
        W, H = int(self.W), int(self.H)
        cx = self.CAT_X + w / 2
        for pose, pm in self.pix.items():
            acc = QRegion()
            for lean in (-9.0, -6.0, -3.0, 0.0, 3.0, 6.0, 9.0):
                img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
                img.fill(0)
                pi = QPainter(img)
                pi.setRenderHint(QPainter.Antialiasing, True)
                pi.setRenderHint(QPainter.SmoothPixmapTransform, True)
                pi.translate(cx, self.KB_Y)
                pi.rotate(lean)
                pi.translate(-cx, -self.KB_Y)
                pi.drawPixmap(
                    QRectF(self.CAT_X, self.CAT_TOP, w, h),
                    pm,
                    QRectF(pm.rect()),
                )
                pi.end()
                try:
                    acc += QRegion(QBitmap.fromImage(img.createAlphaMask()))
                except Exception:
                    pass
            if acc.isEmpty():
                acc = QRegion(QRectF(self.CAT_X, self.CAT_TOP, w, h).toRect())
            # 外扩 1px，别把毛边裁掉
            for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                acc += acc.translated(ddx, ddy)
            self._cat_regions[pose] = acc

    def _rebuild_mask(self, force=False):
        """窗口只在“看得见的像素”上接收鼠标：猫身 + 键盘 + 小鼠标。
        这样既能把小猫拖走，又能让周围空白处的点击照常落到桌面上。

        注意：setMask 同时会裁剪绘制，所以这块区域必须跟着姿态和晃动一起走，
        否则猫一动就会被旧轮廓“切”掉一块（表现为耳朵被削平）。"""
        S = self.S
        self._build_cat_regions()
        mx = int(self.cat_dx)
        my = int(self.bob + self.cat_dy)
        key = (self.pose, mx, my)
        if not force and key == self._mask_key:
            return
        self._mask_key = key

        region = QRegion()

        # 键盘（含一点阴影）
        region += QRegion(
            QRectF(
                self.KB_X - 6 * S,
                self.KB_Y - 6 * S,
                self.KB_W + 12 * S,
                self.KB_H + 14 * S,
            ).toRect()
        )
        # 小鼠标
        region += QRegion(
            QRectF(
                self.mouse_x0 - self.mouse_w * 1.4,
                self.mouse_y0 - self.mouse_h * 0.9,
                self.mouse_w * 2.8,
                self.mouse_h * 1.8,
            ).toRect()
        )
        # 猫身：按当前姿态的轮廓（已包含倾斜的最大范围），再平移到它此刻所在的位置
        cat_region = self._cat_regions.get(self.pose) or self._cat_regions["idle"]
        region += cat_region.translated(
            int(self.cat_dx), int(self.bob + self.cat_dy)
        )

        self._hit_region = region
        self.setMask(region)

    def place_window(self):
        scr = self.screen().availableGeometry() if self.screen() else QApplication.primaryScreen().availableGeometry()
        m = 12
        if CFG.get("corner") == "free" and CFG.get("x") is not None:
            x, y = int(CFG["x"]), int(CFG["y"])
        else:
            corner = CFG.get("corner", "br")
            x = scr.left() + (scr.width() - self.W - m if "r" in corner else m)
            y = scr.top() + (scr.height() - self.H - m if "b" in corner else m)
        # 别把窗口丢到屏幕外
        x = max(scr.left() - self.W // 3, min(x, scr.right() - self.W // 2))
        y = max(scr.top(), min(y, scr.bottom() - self.H // 3))
        self.move(int(x), int(y))

    # 拖拽 / 右键菜单 -------------------------------------------------

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self._drag_from = ev.globalPosition().toPoint()
            self._drag_win = self.pos()
            self._drag_moved = False
            ev.accept()
        else:
            ev.ignore()

    def mouseMoveEvent(self, ev):
        if self._drag_from is None:
            ev.ignore()
            return
        delta = ev.globalPosition().toPoint() - self._drag_from
        if not self._drag_moved and delta.manhattanLength() > 2:
            self._drag_moved = True
        self.move(self._drag_win + delta)
        ev.accept()

    def mouseReleaseEvent(self, ev):
        if self._drag_from is not None and self._drag_moved:
            CFG["corner"] = "free"
            CFG["x"], CFG["y"] = self.x(), self.y()
            save_cfg()
        self._drag_from = None
        self._drag_win = None
        ev.accept()

    def mouseDoubleClickEvent(self, ev):
        # 双击回到右下角
        CFG["corner"] = "br"
        CFG["x"] = CFG["y"] = None
        save_cfg()
        self.place_window()
        ev.accept()

    def contextMenuEvent(self, ev):
        menu = QMenu(self)
        if self._taskbar_mode:
            menu.addAction("从任务栏取回", self.restore_from_taskbar)
        else:
            menu.addAction("隐藏到任务栏", self.hide_to_taskbar)
        a_quit = menu.addAction("退出小猫")
        menu.addSeparator()
        size_menu = menu.addMenu("大小")
        for label, val in (("小（0.4）", 0.4), ("中（0.5）", 0.5), ("大（0.7）", 0.7), ("原尺寸（1.0）", 1.0)):
            a = size_menu.addAction(label)
            a.setCheckable(True)
            a.setChecked(abs(self.S - val) < 0.01)
            a.triggered.connect(lambda _=False, v=val: self.apply_scale(v))
        menu.addAction("回到右下角", lambda: (CFG.update({"corner": "br", "x": None, "y": None}), save_cfg(), self.place_window()))
        act = menu.exec(ev.globalPos())
        if act is a_quit:
            QApplication.quit()

    # ------------------------------------------------------------ 收进任务栏

    def hide_to_taskbar(self):
        """把小猫收进任务栏：界面真正藏起来，任务栏上由一个屏幕外的代理窗口挂按钮。

        注意不能直接 showMinimized()：猫窗口是 WA_TranslucentBackground 的分层窗口，
        最小化后 DWM 会把最后一帧糊在屏幕上（看起来就是"猫还在，只是不动了"）。
        """
        if self._taskbar_mode:
            return
        self._taskbar_mode = True
        self.timer.stop()          # 收起来就别再 40fps 刷了
        self.hide()                # 真隐藏，屏幕上一点痕迹都不留
        self._anchor.setWindowTitle("桌面小猫")
        self._anchor.setWindowIcon(self.windowIcon())
        self._anchor.show()
        self._anchor.raise_()

    def restore_from_taskbar(self):
        """从任务栏里取回小猫。"""
        if not self._taskbar_mode:
            return
        self._taskbar_mode = False
        self._anchor.hide()
        # 万一之前手贱最小化过，先把状态清掉
        if self.isMinimized():
            self.setWindowState(Qt.WindowNoState)
        self.show()
        self.raise_()
        self._rebuild_mask(force=True)
        self.update()
        self.timer.start(self.FRAME_MS)

    def apply_scale(self, v):
        CFG["scale"] = float(v)
        save_cfg()
        self.S = float(v)
        self._layout()
        if CFG.get("corner") != "free":
            self.place_window()

    # ------------------------------------------------------------ 事件

    def set_pose(self, name, hold=0.13):
        """敲击姿态只保持 hold 秒，之后由 tick 统一定姿态。"""
        if name != "idle":
            self.strike_side = name
            self.strike_until = time.time() + hold

    def on_key_down(self, vk):
        keys = KEYS_BY_VK.get(vk)
        dlog("key_down vk=0x%02X known=%s" % (vk, bool(keys)))
        if keys:
            self.lit_keys[vk] = True
            self.lit[vk] = None
            # 猫正按着鼠标时不打断它，只让按键亮（否则两只爪会来回抽）
            if time.time() >= self.mouse_active_until:
                # 按该键在小键盘上的横向位置决定用哪只爪
                cx = keys[0].rect.center().x()
                side = "L" if cx < self.KB_X + self.KB_W / 2 else "R"
                self.set_pose(side, 0.12)
                self.lean_target = (-1 if side == "L" else 1) * (3.5 + 3.0 * min(self.energy, 1.0))
        self.energy = min(1.6, self.energy + 0.55)
        self.update()

    def on_key_up(self, vk):
        if vk in self.lit_keys:
            self.lit_keys[vk] = False
            self.lit[vk] = time.time() + 0.12   # 保证快敲也看得见
        self.update()

    def on_click(self, _):
        self.click_pulse = 1.0
        self.wheel_glow = max(self.wheel_glow, 0.7)
        self.mouse_active_until = time.time() + 1.6
        self.lean_target = -6.0
        self.energy = min(1.6, self.energy + 0.3)
        self.update()

    def on_wheel(self, direction):
        self.wheel_glow = 1.0
        self.mouse_active_until = time.time() + 1.6
        self.energy = min(1.6, self.energy + 0.15)
        self.update()

    def on_hotkey(self, name):
        if name == "quit":
            QApplication.quit()
        elif name == "toggle":
            if self._taskbar_mode:
                self.restore_from_taskbar()
            elif self.isVisible():
                self.hide()
            else:
                self.show()
                self.raise_()

    # ------------------------------------------------------------ 每帧

    def tick(self):
        now = time.time()
        S = self.S

        # 真实鼠标位移 -> 小鼠标
        dx, dy = BRIDGE.take_move()
        if dx or dy:
            # 小猫与我们面对面：真实鼠标往右/往上，猫看到的是往左/往下，故两个轴都取反
            self.mouse_dx -= dx * 0.35 * self.S
            self.mouse_dy -= dy * 0.30 * self.S
            self.mouse_dx = max(-self.mouse_range_x, min(self.mouse_range_x, self.mouse_dx))
            self.mouse_dy = max(-self.mouse_range_y, min(self.mouse_range_y, self.mouse_dy))
            if abs(dx) + abs(dy) > 2:
                self.mouse_active_until = now + 1.1
                self.lean_target = -6.0
                self.energy = min(1.6, self.energy + 0.05)
        else:
            # 缓慢归位，避免小鼠标长期贴边
            self.mouse_dx *= 0.985
            self.mouse_dy *= 0.985

        # 定姿态：敲击 > 玩鼠标 > 待机
        if self.strike_until and now >= self.strike_until:
            self.strike_until = 0.0
        if self.strike_until:
            want = self.strike_side or "idle"
        elif now < self.mouse_active_until:
            want = "M"
        else:
            want = "idle"
        if want != self.pose:
            self.pose = want
            dlog("pose -> %s" % want)

        # 伸爪姿态下整只猫跟着鼠标走，让爪子一直搭在鼠标上
        if self.pose == "M":
            tdx, tdy = self.mouse_dx * 0.85, self.mouse_dy * 0.75
        else:
            tdx = tdy = 0.0
        self.cat_dx = lerp(self.cat_dx, tdx, 0.3)
        self.cat_dy = lerp(self.cat_dy, tdy, 0.3)

        # 倾斜、呼吸、能量衰减
        self.lean = lerp(self.lean, self.lean_target, 0.22)
        if now >= self.mouse_active_until and not self.strike_until:
            self.lean_target = lerp(self.lean_target, 0.0, 0.05)

        t = now - self.t0
        speed = 1.0 + 0.9 * min(self.energy, 1.0)
        self.breath = 1.0 + math.sin(t * 2.1 * speed) * 0.006
        self.bob = math.sin(t * 2.1 * speed + 0.6) * 1.2 * S

        self.energy = max(0.0, self.energy - 0.02)
        self.wheel_glow = max(0.0, self.wheel_glow - 0.05)
        self.click_pulse = max(0.0, self.click_pulse - 0.06)

        # 清理过期亮键
        for vk, exp in list(self.lit.items()):
            if exp is not None and now > exp:
                self.lit.pop(vk, None)
                self.lit_keys.pop(vk, None)
            elif exp is None and not key_is_down(vk):
                # 兜底：万一丢失了 keyup 事件，用系统键状态纠正
                self.lit_keys[vk] = False
                self.lit[vk] = now + 0.12

        # setMask 会同时裁剪绘制：姿态或位移一变就要跟着更新，否则猫会被旧轮廓削掉一块
        self._rebuild_mask()

        self.update()

    # ------------------------------------------------------------ 绘制

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        self.draw_cat(p)                 # 身体（下半截会被键盘盖住）
        self.draw_keyboard(p)            # 键盘压在猫身上：猫是坐在键盘后面的
        # 接触阴影先画：v1.2 的顺序是 猫 → 键盘 → 阴影 → 爪子 → 鼠标
        self.draw_cat_shadow(p)
        self.draw_paws(p)                # 前爪另起一层压在键盘上面
        self.draw_mouse(p)               # 小鼠标最后画
        p.end()

    # 键盘 --------------------------------------------------------
    def draw_keyboard(self, p):
        S = self.S
        body = QRectF(self.KB_X, self.KB_Y, self.KB_W, self.KB_H)

        # 柔和投影
        for i, a in ((10, 8), (7, 12), (4, 18)):
            sp = QPainterPath()
            sp.addRoundedRect(body.adjusted(-i * 0.5, -i * 0.3, i * 0.5, i * 0.9), 12 * S, 12 * S)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, a))
            p.drawPath(sp)

        # 键盘后沿压在小猫身上：接触阴影由 draw_cat_shadow 单独一层完成

        # 键盘是正对小猫的：整体旋转 180°
        # （所以从我们这边看，空格键那一排最靠近猫、在近处，键帽文字是倒的）
        p.save()
        c = body.center()
        p.translate(c)
        p.rotate(180.0)
        p.translate(-c)

        # 键盘外壳
        g = QLinearGradient(body.topLeft(), body.bottomLeft())
        g.setColorAt(0.0, QColor(58, 63, 73))
        g.setColorAt(0.5, QColor(40, 44, 52))
        g.setColorAt(1.0, QColor(26, 29, 35))
        p.setPen(QPen(QColor(120, 128, 142, 90), 1.2 * S))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(body, 11 * S, 11 * S)

        # 高光边
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(1.2 * S, 1.2 * S, -1.2 * S, -1.2 * S), 10 * S, 10 * S)

        now = time.time()
        for key in KEYS:
            lit = key.vk in self.lit
            self.draw_key(p, key, lit, now)

        p.restore()

    def draw_key(self, p, key, lit, now):
        S = self.S
        r = key.rect
        rad = 4.5 * S

        if lit:
            # 外发光
            for i, a in ((5.0, 26), (3.0, 46), (1.4, 80)):
                glow = QPainterPath()
                glow.addRoundedRect(
                    r.adjusted(-i * S, -i * S, i * S, i * S), rad + i * S, rad + i * S
                )
                p.setPen(QPen(QColor(255, 168, 56, a), 1.6 * S))
                p.setBrush(Qt.NoBrush)
                p.drawPath(glow)

            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0.0, QColor(255, 214, 130))
            g.setColorAt(0.55, QColor(255, 170, 62))
            g.setColorAt(1.0, QColor(240, 132, 40))
            p.setPen(QPen(QColor(255, 236, 190, 210), 1.0 * S))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(r, rad, rad)

            # 内部高光
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 70))
            p.drawRoundedRect(r.adjusted(1.6 * S, 1.2 * S, -1.6 * S, -r.height() * 0.62), rad * 0.7, rad * 0.7)
            text_color = QColor(84, 42, 6)
        else:
            # 键帽下沉边
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(16, 18, 22, 190))
            p.drawRoundedRect(r.adjusted(0, 1.8 * S, 0, 1.8 * S), rad, rad)

            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0.0, QColor(72, 78, 90))
            g.setColorAt(1.0, QColor(48, 53, 63))
            p.setPen(QPen(QColor(16, 18, 22, 160), 1.0 * S))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(r, rad, rad)

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawRoundedRect(r.adjusted(1.0 * S, 0.8 * S, -1.0 * S, -r.height() * 0.55), rad * 0.6, rad * 0.6)
            text_color = QColor(196, 202, 214)

        if key.label:
            f = QFont()
            f.setFamilies(["Microsoft YaHei UI", "Segoe UI", "Arial"])
            f.setPixelSize(max(5, int(round(key.font_size))))
            f.setBold(lit)
            p.setFont(f)
            p.setPen(QPen(text_color))
            p.drawText(r, Qt.AlignCenter, key.label)

    # 鼠标 --------------------------------------------------------
    def draw_mouse(self, p):
        S = self.S

        cx = self.mouse_x0 + self.mouse_dx
        cy = self.mouse_y0 + self.mouse_dy
        w, h = self.mouse_w, self.mouse_h
        body = QRectF(cx - w / 2, cy - h / 2, w, h)

        # 桌面上的接触阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 46))
        p.drawEllipse(QRectF(cx - w * 0.55, body.bottom() - 4 * S, w * 1.1, 9 * S))

        # 鼠标本体：中灰色塑料，朝上（按键端远离小猫）
        g = QLinearGradient(body.topLeft(), body.bottomRight())
        g.setColorAt(0.0, QColor(206, 209, 215))
        g.setColorAt(0.45, QColor(176, 181, 189))
        g.setColorAt(1.0, QColor(138, 144, 155))
        p.setPen(QPen(QColor(104, 110, 122), 1.2 * S))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(body, w / 2, w / 2)

        # 按键分隔线
        p.setPen(QPen(QColor(112, 118, 130, 210), 1.0 * S))
        p.drawLine(
            QPointF(cx, body.bottom() - h * 0.1),
            QPointF(cx, body.bottom() - h * 0.3),
        )

        # 滚轮（靠近小猫那一端）
        wheel = QRectF(cx - w * 0.1, body.bottom() - h * 0.26, w * 0.2, h * 0.13)
        if self.wheel_glow > 0.02:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 176, 60, int(120 * self.wheel_glow)))
            p.drawRoundedRect(wheel.adjusted(-2 * S, -2 * S, 2 * S, 2 * S), 4 * S, 4 * S)
        p.setPen(QPen(QColor(92, 98, 110), 0.8 * S))
        p.setBrush(QColor(120, 126, 138))
        p.drawRoundedRect(wheel, 2.5 * S, 2.5 * S)

        # 点击涟漪
        if self.click_pulse > 0.02:
            a = int(150 * self.click_pulse)
            rr = QRectF(body.center().x() - w * 0.8 * (1.2 - self.click_pulse),
                        body.center().y() - h * 0.8 * (1.2 - self.click_pulse),
                        w * 1.6 * (1.2 - self.click_pulse),
                        h * 1.6 * (1.2 - self.click_pulse))
            p.setPen(QPen(QColor(255, 190, 90, a), 2 * S))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rr)

    # 猫 ----------------------------------------------------------
    def draw_cat(self, p):
        S = self.S
        w, h = self.CAT_W, self.CAT_H
        cx = self.CAT_X + self.cat_dx + w / 2

        # 猫身下的柔和接触阴影（必须裁在键盘范围内——否则会飘在透明背景上，
# 在鼠标底下形成一团没有来由的灰雾）
        sh = QRectF(cx - w * 0.30, self.KB_Y - 4 * S, w * 0.60, 16 * S)
        rg = QRadialGradient(sh.center(), sh.width() / 2)
        rg.setColorAt(0.0, QColor(0, 0, 0, 70))
        rg.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.save()
        p.setClipRect(QRectF(self.KB_X, self.KB_Y, self.KB_W, self.KB_H))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(rg))
        p.drawEllipse(sh)
        p.restore()

        p.save()
        p.translate(cx, self.KB_Y)
        p.rotate(self.lean)
        p.scale(1.0, self.breath)
        p.translate(-cx, -self.KB_Y)

        target = QRectF(
            self.CAT_X + self.cat_dx,
            self.CAT_TOP + self.bob + self.cat_dy,
            w, h,
        )
        src = QRectF(self.pix["idle"].rect())
        # 直接硬切姿态帧：透明窗口里不能做透明度混合，否则整只猫会半透
        p.drawPixmap(target, self.pix[self.pose], src)

        # 下缘渐隐已经烘进 body_*.png 的 alpha 里（见 tools/build_layers.py）：
        # 这里不再做 DestinationIn，否则会把身体层的爪影削成半透明，
        # 叠上实心爪层后爪边会挂一圈鬼影
        p.restore()

    # 键盘压出来的接触阴影（只在猫的轮廓上，越靠近键盘越深）----
    def draw_cat_shadow(self, p):
        pm = self.shadow.get(self.pose)
        if pm is None:
            return
        w, h = self.CAT_W, self.CAT_H
        x0 = self.CAT_X + self.cat_dx
        y0 = self.CAT_TOP + self.bob + self.cat_dy
        cx = x0 + w / 2

        p.save()
        # 只画到键盘后沿为止：再往下本来就被键盘挡住了
        p.setClipRect(QRectF(0, 0, self.W, self.KB_Y + 1))
        p.translate(cx, self.KB_Y)
        p.rotate(self.lean)
        p.scale(1.0, self.breath)
        p.translate(-cx, -self.KB_Y)
        p.drawPixmap(QRectF(x0, y0, w, h), pm, QRectF(pm.rect()))
        p.restore()

    # 爪子（独立图层，画在键盘上面）--------------------------------
    def draw_paws(self, p):
        sprites = self.paw.get(self.pose)
        if not sprites:
            return
        S = self.S
        w, h = self.CAT_W, self.CAT_H
        x0 = self.CAT_X + self.cat_dx
        y0 = self.CAT_TOP + self.bob + self.cat_dy
        cx = x0 + w / 2

        boxes = PAW_BOX_IDLE if self.pose == "idle" else PAW_BOX

        p.save()
        # 接触阴影只能落在键盘上：不裁剪的话，爪子外侧那半圈阴影会飘在透明背景上，
        # 看上去像爪边挂了一团灰雾（左爪最明显，因为它离键盘左边界最近）
        p.setClipRect(QRectF(self.KB_X, self.KB_Y, self.KB_W, self.KB_H))
        p.translate(cx, self.KB_Y)
        p.rotate(self.lean)
        p.scale(1.0, self.breath)
        p.translate(-cx, -self.KB_Y)

        for side, pm in sprites:
            u0, v0, u1, v1 = boxes[side]
            target = QRectF(x0 + u0 * w, y0 + v0 * h, (u1 - u0) * w, (v1 - v0) * h)

            # 压在键帽上的接触阴影（落在爪子下缘外侧一点，才看得出“压着”）
            sh = QRectF(
                target.center().x() - target.width() * 0.60,
                target.bottom() - target.height() * 0.30,
                target.width() * 1.20,
                target.height() * 0.62,
            )
            rg = QRadialGradient(sh.center(), sh.width() / 2)
            rg.setColorAt(0.0, QColor(0, 0, 0, 80))
            rg.setColorAt(0.55, QColor(0, 0, 0, 44))
            rg.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(rg))
            p.drawEllipse(sh)

        p.restore()

        # 爪层本身不裁剪：爪子要完整地压在键帽上，边缘不能被键盘框切
        p.save()
        p.translate(cx, self.KB_Y)
        p.rotate(self.lean)
        p.scale(1.0, self.breath)
        p.translate(-cx, -self.KB_Y)

        for side, pm in sprites:
            u0, v0, u1, v1 = boxes[side]
            target = QRectF(x0 + u0 * w, y0 + v0 * h, (u1 - u0) * w, (v1 - v0) * h)
            p.drawPixmap(target, pm, QRectF(pm.rect()))

        p.restore()


# ---------------------------------------------------------------- 托盘 / 入口


def build_tray(app, pet):
    icon_pix = pet.pix["idle"].copy(
        0, 0, pet.pix["idle"].width(), int(pet.pix["idle"].height() * 0.42)
    ).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    icon = QIcon(icon_pix)

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("桌面小猫（键盘鼠标联动）")

    menu = QMenu()

    a_show = menu.addAction("显示小猫")
    a_show.setCheckable(True)
    a_show.setChecked(True)

    a_taskbar = menu.addAction("隐藏到任务栏")

    size_menu = menu.addMenu("大小")
    acts_size = {}
    for label, val in (("小 0.4", 0.4), ("中 0.5", 0.5), ("大 0.7", 0.7), ("原尺寸 1.0", 1.0)):
        a = size_menu.addAction(label)
        a.setCheckable(True)
        a.setChecked(abs(CFG["scale"] - val) < 0.01)
        acts_size[a] = val

    pos_menu = menu.addMenu("位置")
    acts_pos = {}
    for label, val in (("右下角", "br"), ("左下角", "bl"), ("右上角", "tr"), ("左上角", "tl")):
        a = pos_menu.addAction(label)
        a.setCheckable(True)
        a.setChecked(CFG.get("corner") == val)
        acts_pos[a] = val

    menu.addSeparator()
    a_quit = menu.addAction("退出")

    def apply_scale(v):
        CFG["scale"] = v
        save_cfg()
        pet.S = v
        pet._layout()
        pet.place_window()
        for a, val in acts_size.items():
            a.setChecked(abs(val - v) < 0.01)

    def apply_pos(v):
        CFG["corner"] = v
        CFG["x"] = CFG["y"] = None
        save_cfg()
        if pet._taskbar_mode:
            pet.restore_from_taskbar()
        pet.place_window()
        for a, val in acts_pos.items():
            a.setChecked(val == v)
        pet.show()
        pet.raise_()

    def toggle_show():
        if pet._taskbar_mode:
            pet.restore_from_taskbar()
            a_show.setChecked(True)
        elif a_show.isChecked():
            pet.show()
            pet.raise_()
        else:
            pet.hide()

    def go_taskbar():
        a_show.setChecked(False)
        pet.hide_to_taskbar()

    a_show.triggered.connect(toggle_show)
    a_taskbar.triggered.connect(go_taskbar)
    for a, v in acts_size.items():
        a.triggered.connect(lambda _=False, v=v: apply_scale(v))
    for a, v in acts_pos.items():
        a.triggered.connect(lambda _=False, v=v: apply_pos(v))
    a_quit.triggered.connect(app.quit)

    tray.setContextMenu(menu)
    tray.show()
    return tray


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    pet = CatPet()
    pet.show()

    tray = build_tray(app, pet)
    start_hooks()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
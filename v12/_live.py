import ctypes, time
from PIL import ImageGrab
u=ctypes.windll.user32
u.SetCursorPos(1000,200)
time.sleep(2.5)
img=ImageGrab.grab(bbox=(1435,529,1908,1020), all_screens=True)
img.save(r"C:\Users\Shu JM\Doubao\chats\2026-12-08\new-chat\catpet\build\v12_live.png")
print(img.size)

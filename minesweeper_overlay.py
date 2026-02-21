import sys
import time
import threading
import numpy as np
import mss
import keyboard

from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtGui import QPainter, QColor, QPen, QCursor
from PyQt6.QtCore import Qt, QRect


# ================= STATE =================
calibrated = False
board_rect = None
tile = None
rows = None
cols = None

safe_tiles = []
bomb_tiles = []

dragging = False
drag_start = None
drag_end = None


# ================= CLASSIFY =================
def classify(mean):
    r, g, b = mean

    # closed cyan
    if g > 140 and b > 140 and r < 120:
        return "closed"

    if b > 150 and g < 120 and r < 120: return 1
    if g > 140 and r < 120 and b < 120: return 2
    if r > 150 and g < 100 and b < 100: return 3
    if b > 120 and r < 80 and g < 120: return 4
    if r > 120 and g < 80 and b < 80: return 5
    if g > 130 and b > 130 and r < 80: return 6

    return 0


# ================= SOLVER =================
def solve(grid):
    global safe_tiles, bomb_tiles
    safe_tiles = []
    bomb_tiles = []

    for r in range(rows):
        for c in range(cols):
            v = grid[r][c]
            if not isinstance(v, int) or v == 0:
                continue

            closed = []
            flags = 0

            for rr in range(r-1, r+2):
                for cc in range(c-1, c+2):
                    if rr<0 or cc<0 or rr>=rows or cc>=cols: continue
                    if rr==r and cc==c: continue

                    if grid[rr][cc] == "closed":
                        closed.append((rr,cc))
                    if grid[rr][cc] == "bomb":
                        flags += 1

            if v - flags == len(closed) and closed:
                bomb_tiles.extend(closed)

            if flags == v:
                safe_tiles.extend(closed)


# ================= CAPTURE =================
def capture_loop():
    global tile, rows, cols

    sct = mss.mss()

    while True:
        if not calibrated:
            time.sleep(0.05)
            continue

        x,y,w,h = board_rect

        img = np.array(
            sct.grab({"left":x,"top":y,"width":w,"height":h})
        )[:,:,:3]

        if tile is None:
            gx = np.abs(np.diff(img.mean(axis=0).mean(axis=1)))
            guess = np.argmax(gx)
            tile = int(guess) if guess > 12 else 32

            rows = h // tile
            cols = w // tile

        grid = [[None]*cols for _ in range(rows)]

        for r in range(rows):
            for c in range(cols):
                y1 = r*tile
                x1 = c*tile

                cell = img[y1+tile//3:y1+2*tile//3,
                           x1+tile//3:x1+2*tile//3]

                if cell.size == 0:
                    continue

                grid[r][c] = classify(cell.mean(axis=(0,1)))

        solve(grid)
        time.sleep(0.07)


# ================= OVERLAY =================
class Overlay(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        geo = QApplication.primaryScreen().geometry()
        self.setGeometry(geo)
        self.show()

    def paintEvent(self, e):
        p = QPainter(self)

        # drag rect
        if dragging and drag_start and drag_end:
            p.setPen(QPen(QColor(0,255,0),2))
            p.drawRect(QRect(drag_start, drag_end))

        if not calibrated or tile is None:
            return

        # safe
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0,255,0,90))
        for r,c in safe_tiles:
            p.drawRect(board_rect[0]+c*tile,
                       board_rect[1]+r*tile,
                       tile, tile)

        # bombs
        p.setBrush(QColor(255,0,0,90))
        for r,c in bomb_tiles:
            p.drawRect(board_rect[0]+c*tile,
                       board_rect[1]+r*tile,
                       tile, tile)


# ================= HOTKEYS =================
def hotkeys(app, overlay):
    global dragging, drag_start, drag_end, calibrated, board_rect, tile

    last_f3 = 0

    while True:
        try:
            if keyboard.is_pressed("esc"):
                app.quit()
                return

            if keyboard.is_pressed("f3"):
                now = time.time()

                if now - last_f3 < 0.5:
                    dragging = True

                    drag_start = overlay.mapFromGlobal(QCursor.pos())

                    while keyboard.is_pressed("f3"):
                        drag_end = overlay.mapFromGlobal(QCursor.pos())
                        overlay.update()
                        time.sleep(0.01)

                    drag_end = overlay.mapFromGlobal(QCursor.pos())

                    x1,y1 = drag_start.x(), drag_start.y()
                    x2,y2 = drag_end.x(), drag_end.y()

                    board_rect = (
                        min(x1,x2),
                        min(y1,y2),
                        abs(x2-x1),
                        abs(y2-y1)
                    )

                    calibrated = True
                    tile = None
                    dragging = False
                    print("Calibrated ✔")

                last_f3 = now
                time.sleep(0.25)

            overlay.update()
            time.sleep(0.02)

        except Exception as e:
            print("Hotkey thread error:", e)
            time.sleep(0.5)


# ================= MAIN =================
def main():
    app = QApplication(sys.argv)
    overlay = Overlay()

    threading.Thread(target=capture_loop, daemon=True).start()
    threading.Thread(target=hotkeys, args=(app,overlay), daemon=True).start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
"""
ASCII Christmas Tree - cây thông Noel 3D xoay, vẽ hoàn toàn bằng ký tự ASCII.

Cài đặt :  pip install pygame numpy
Chạy    :  python christmas_tree.py
Phím    :  Space tạm dừng · R chạy lại · S chụp ảnh · G bật/tắt hiệu ứng phát sáng · Esc thoát
Nhạc    :  đặt file music.mp3 (hoặc .ogg/.wav/.flac) cạnh file này, hoặc dùng --music duong_dan
           Hết nhạc thì chương trình tự dừng. Không có file nhạc thì chạy im lặng.
Chụp thử:  python christmas_tree.py --snapshot 18 tree.png   (không mở cửa sổ)

Trình tự: cành mọc từ gốc lên ngọn -> dây kim tuyến -> quả châu bật ra -> đèn sáng dần
-> hộp quà rơi xuống -> ngôi sao lóe sáng -> dòng chữ MERRY CHRISTMAS 2026.
"""
import math
import os
import sys
import time

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if "--snapshot" in sys.argv:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

TAU = math.tau

# ------------------------------------------------------------------ màu sắc
WHITE = (0.95, 0.97, 1.00)
RED = (0.90, 0.10, 0.13)
GOLD = (1.00, 0.78, 0.26)
BAUBLE_GOLD = (1.00, 0.68, 0.14)
GREEN_BOX = (0.16, 0.68, 0.32)
BLUE = (0.20, 0.40, 1.00)
SILVER = (0.84, 0.88, 0.96)
PURPLE = (0.70, 0.30, 0.92)
WARM = (1.00, 0.80, 0.40)

# ------------------------------------------------------------- thế giới 3D
GROUND, Y0, Y1 = 0.0, 0.30, 2.35          # mặt đất / cành thấp nhất / ngọn cây
T_GROW = (0.2, 5.6)                        # cành mọc từ dưới lên
T_GARLAND = (5.4, 8.4)                     # dây kim tuyến chạy quanh cây
T_BALLS = (7.8, 10.6)                      # quả châu bật ra
T_LIGHTS = (9.6, 13.0)                     # 170 bóng đèn sáng dần
T_GIFTS = (11.0, 13.6)                     # hộp quà rơi xuống
T_STAR = 13.8                              # ngôi sao lóe sáng
T_MSG = 14.8                               # dòng chữ
T_FULL = 21.0                              # lúc cảnh đã hiện đầy đủ
ROT_SPEED = 17.8                           # độ / giây
N_LIGHTS = 170
MESSAGE = "M E R R Y   C H R I S T M A S   2 0 2 6"

NEEDLE, INNER, TRUNK, TINSEL, BALL, LIGHT, GIFT = range(7)
RAMP = np.array([ord(c) for c in ".-~^\"*=+xvo%&#W@"])

# ------------------------------------------------------------ cửa sổ / lưới
TITLE = "ASCII Christmas Tree"
CW, CH, FONT_PX = 9, 14, 15
COLS, ROWS = 88, 74
ASPECT = CH / CW
MONO = "consolas,menlo,dejavusansmono,couriernew,monospace"
HINT = "Space pause · R restart · S screenshot · G glow · Esc quit"
DIM, ACCENT, SIGN = (96, 104, 122), (255, 196, 90), (176, 168, 196)

# camera
CAM_D, PITCH = 9.0, math.radians(7)
KX = 31.0                                   # số cột cho 1 đơn vị thế giới
KY = KX / ASPECT
TARGET_Y, ROW0 = 1.2, 35.0
HORIZON = 39                                # hàng bắt đầu nền tuyết


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def fib_sphere(n):
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)


def envelope(y):
    """Bán kính tán cây theo độ cao."""
    u = np.clip((np.asarray(y) - Y0) / (Y1 - Y0), 0, 1)
    return 0.84 * (1 - u) ** 0.92 + 0.015


def grow_time(y):
    return T_GROW[0] + (T_GROW[1] - T_GROW[0]) * np.clip((np.asarray(y) - GROUND) / (Y1 - GROUND), 0, 1)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def ease_out_back(x):
    x = np.clip(x, 0, 1) - 1
    return 1 + 2.7 * x ** 3 + 1.7 * x ** 2


# ------------------------------------------------------------------ dựng cảnh
class Parts:
    def __init__(self):
        self.chunks = []

    def add(self, p, nrm, col, kind, t0, base=1.0, centre=None, phase=0.0, pop=False, drop=False):
        p = np.atleast_2d(np.asarray(p, float))
        n = len(p)
        bc = lambda v: np.broadcast_to(np.asarray(v, float), (n,)).copy()
        self.chunks.append(dict(
            p=p,
            n=unit(np.broadcast_to(np.asarray(nrm, float), (n, 3)).copy()),
            c=np.broadcast_to(np.asarray(col, float), (n, 3)).copy(),
            k=np.full(n, kind), t0=bc(t0), base=bc(base), ph=bc(phase),
            ctr=p.copy() if centre is None else np.broadcast_to(np.asarray(centre, float), (n, 3)).copy(),
            pop=np.full(n, pop), drop=np.full(n, drop)))

    def arrays(self):
        return {k: np.concatenate([c[k] for c in self.chunks]) for k in self.chunks[0]}


def build():
    rng = np.random.default_rng(7)
    q = Parts()
    tips = []

    # cành lá: các tầng cành rủ xuống, dày và dài hơn ở phía dưới
    for i, y in enumerate(np.linspace(Y0 + 0.02, Y1 - 0.06, 24)):
        u = (y - Y0) / (Y1 - Y0)
        R = envelope(y) + 0.05
        nb = int(6 + 12 * (1 - u))
        for b in range(nb):
            a = TAU * (b + 0.5 * rng.random()) / nb + i * 0.77
            L = R * rng.uniform(0.85, 1.08)
            n = int(25 + 270 * L)
            s = rng.random(n) ** 0.65                       # 0 sát thân .. 1 đầu cành
            d = np.array([np.cos(a), 0, np.sin(a)])
            side = np.array([-np.sin(a), 0, np.cos(a)])
            spread = (0.025 + 0.09 * s) * rng.normal(0, 1, n)
            sl = s * L
            p = d * sl[:, None] + side * spread[:, None]
            p[:, 1] = y + 0.06 * sl - 0.20 * sl ** 2 + 0.012 * rng.normal(0, 1, n)
            nrm = unit(d * 0.75 + np.array([0, 0.55, 0]) + 0.3 * rng.normal(0, 1, (n, 3)))
            ao = (0.30 + 0.70 * s ** 1.3) * rng.uniform(0.75, 1.1, n)
            snow = (s > 0.5) & (rng.random(n) < 0.06 * s) & (nrm[:, 1] > 0.5)
            green = np.array([0.10, 0.48, 0.18]) + np.array([0.12, 0.38, 0.14]) * rng.random((n, 1))
            q.add(p, nrm, np.where(snow[:, None], WHITE, green), NEEDLE,
                  grow_time(y) + 0.45 * s, base=np.where(snow, 0.8, ao))
            tl = 0.93 * L
            tips.append(d * tl + [0, y + 0.06 * tl - 0.20 * tl ** 2, 0])

    # lõi tối bên trong để không nhìn xuyên qua cành
    m = 6000
    y = Y0 + (Y1 - 0.1 - Y0) * rng.random(m)
    phi = rng.random(m) * TAU
    out = np.stack([np.cos(phi), np.full(m, 0.3), np.sin(phi)], 1)
    r = 0.6 * envelope(y)
    q.add(np.stack([np.cos(phi) * r, y, np.sin(phi) * r], 1), out, (0.10, 0.42, 0.16), INNER,
          grow_time(y) + 0.3, base=0.75)

    # thân cây
    m = 1500
    y, phi = GROUND + rng.random(m) * (Y0 + 0.1 - GROUND), rng.random(m) * TAU
    n = np.stack([np.cos(phi), np.zeros(m), np.sin(phi)], 1)
    bark = 0.75 + 0.25 * np.sign(np.sin(phi * 30 + y * 5))
    q.add(n * 0.08 + np.stack([np.zeros(m), y, np.zeros(m)], 1), n,
          np.array([0.45, 0.28, 0.14]) * bark[:, None], TRUNK, grow_time(y))

    # dây kim tuyến vàng: xoắn ốc võng xuống giữa các điểm treo
    u = np.linspace(0, 1, 2600)
    turns = 3.6
    yg = Y0 + 0.15 + (Y1 - Y0 - 0.45) * u
    ag = TAU * turns * u + 0.9
    swag = -0.07 * np.abs(np.sin(ag * 2.5))
    rg = envelope(yg) + 0.07
    line = np.stack([np.cos(ag) * rg, yg + swag, np.sin(ag) * rg], 1)
    for _ in range(4):
        nrm = np.stack([np.cos(ag), np.full_like(u, 0.3), np.sin(ag)], 1) + 0.6 * rng.normal(0, 1, line.shape)
        q.add(line + 0.016 * rng.normal(0, 1, line.shape), nrm, GOLD, TINSEL,
              T_GARLAND[0] + u * (T_GARLAND[1] - T_GARLAND[0]), phase=rng.random(len(u)))

    # quả châu: nửa đỏ, nửa vàng
    sphere = fib_sphere(160)
    for k in range(34):
        u = (k + rng.random()) / 34
        y = Y0 + 0.08 + u * (Y1 - Y0 - 0.38)
        a = k * 2.39996 + rng.random() * 0.4
        c = np.array([np.cos(a), 0, np.sin(a)]) * envelope(y) + [0, y - 0.03, 0]
        rad = 0.058 + 0.032 * (1 - u)
        col = RED if k % 2 == 0 else BAUBLE_GOLD
        q.add(c + sphere * rad, sphere, col, BALL,
              T_BALLS[0] + rng.random() * (T_BALLS[1] - T_BALLS[0]), centre=c, pop=True)

    # đèn ở đầu cành
    tips = np.array(tips)
    pick = rng.choice(len(tips), min(N_LIGHTS, len(tips)), replace=False)
    bulb = fib_sphere(16)
    light_t0 = T_LIGHTS[0] + rng.random(len(pick)) * (T_LIGHTS[1] - T_LIGHTS[0])
    for c, t0 in zip(tips[pick], light_t0):
        col = WARM if rng.random() < 0.8 else (1.0, 0.95, 0.85)
        q.add(c + bulb * 0.03, bulb, col, LIGHT, t0, centre=c, phase=rng.random())

    # hộp quà: ruy băng chéo + nơ trên nắp
    gifts = [(0.3, 1.12, 0.30, 0.24, 0.28, 0.4, RED, GOLD), (1.5, 1.18, 0.26, 0.32, 0.26, 0.9, BLUE, GOLD),
             (2.6, 1.10, 0.34, 0.18, 0.26, 1.0, GOLD, RED), (3.7, 1.18, 0.24, 0.28, 0.24, 0.6, PURPLE, SILVER),
             (4.7, 1.12, 0.30, 0.22, 0.30, 0.1, GREEN_BOX, RED), (5.6, 1.22, 0.22, 0.26, 0.22, 0.7, RED, SILVER)]
    loop = fib_sphere(80)
    for g, (a, dist, w, h, d, rot, body, rib) in enumerate(gifts):
        areas = np.array([w * d, h * d, h * d, h * w, h * w])
        m = int(5000 * areas.sum())
        face = rng.choice(5, m, p=areas / areas.sum())
        fa, fb = rng.random(m) - 0.5, rng.random(m) - 0.5
        lx = np.select([face == 0, face == 1, face == 2], [fa * w, np.full(m, w / 2), np.full(m, -w / 2)], fa * w)
        ly = np.where(face == 0, h, (fb + 0.5) * h)
        lz = np.select([face == 0, face <= 2, face == 3], [fb * d, fa * d, np.full(m, d / 2)], np.full(m, -d / 2))
        nl = np.array([[0, 1, 0], [1, 0, 0], [-1, 0, 0], [0, 0, 1], [0, 0, -1]], float)[face]
        ribbon = (np.abs(lx) < 0.03) | (np.abs(lz) < 0.03)
        col = np.where(ribbon[:, None], rib, body) * rng.uniform(0.9, 1.05, (m, 1))
        # nơ: hai vòng + nút thắt
        bow = []
        for sgn in (-1, 1):
            bow.append(loop * [0.05, 0.035, 0.022] + [sgn * 0.045, h + 0.03, 0])
        bow.append(loop[:30] * 0.02 + [0, h + 0.015, 0])
        bow = np.concatenate(bow)
        lx = np.concatenate([lx, bow[:, 0]])
        ly = np.concatenate([ly, bow[:, 1]])
        lz = np.concatenate([lz, bow[:, 2]])
        nl = np.concatenate([nl, unit(bow - [0, h, 0])])
        col = np.concatenate([col, np.tile(rib, (len(bow), 1))])
        cr, sr = math.cos(rot), math.sin(rot)
        cx, cz = math.cos(a) * dist, math.sin(a) * dist
        pos = np.stack([cx + lx * cr - lz * sr, GROUND + ly, cz + lx * sr + lz * cr], 1)
        nrm = np.stack([nl[:, 0] * cr - nl[:, 2] * sr, nl[:, 1], nl[:, 0] * sr + nl[:, 2] * cr], 1)
        t0 = T_GIFTS[0] + g * (T_GIFTS[1] - T_GIFTS[0]) / len(gifts)
        q.add(pos, nrm, col, GIFT, t0, centre=[cx, 0, cz], drop=True)

    return q.arrays(), np.sort(light_t0)


# ------------------------------------------------------------------- vẽ khung
class Scene:
    def __init__(self):
        self.a, self.light_t0 = build()
        rng = np.random.default_rng(11)
        self.dither = rng.uniform(-0.06, 0.06, len(self.a["p"]))
        # tuyết rơi
        nf = 190
        self.f_x = rng.uniform(0, COLS, nf)
        self.f_y = rng.uniform(0, ROWS, nf)
        self.f_v = rng.uniform(0.8, 2.6, nf)
        self.f_ph = rng.uniform(0, TAU, nf)
        self.f_size = rng.random(nf)
        self.f_front = rng.random(nf) < 0.18
        # nền tuyết tĩnh (hàng chấm / gạch như trong video)
        self.bg_char = np.zeros((ROWS, COLS), np.int32)
        self.bg_col = np.zeros((ROWS, COLS, 3))
        rr, cc = np.mgrid[0:ROWS, 0:COLS]
        k = np.clip((rr - HORIZON) / (ROWS - HORIZON), 0, 1)
        floor = rr >= HORIZON
        dash = floor & ((rr - HORIZON) % 2 == 0) & (cc % 2 == 0)
        dot = floor & ((rr - HORIZON) % 2 == 1)
        self.bg_char[dash] = ord("-")
        self.bg_char[dot] = ord(".")
        base = np.array([34, 40, 54]) + np.array([30, 32, 40]) * k[..., None]
        self.bg_col[floor] = base[floor]
        # khoảng cách tới gốc cây (dùng để hắt ánh đèn xuống nền)
        self.floor_d = np.hypot((cc - COLS / 2) / 30.0, (rr - 59) / 9.0)
        self.floor = floor

    def project(self, P, yaw):
        c, s = math.cos(yaw), math.sin(yaw)
        x = P[:, 0] * c - P[:, 2] * s
        z = P[:, 0] * s + P[:, 2] * c
        y = P[:, 1] - TARGET_Y
        cp, sp = math.cos(PITCH), math.sin(PITCH)
        y2 = y * cp - z * sp
        z2 = y * sp + z * cp
        depth = CAM_D - z2
        f = CAM_D / depth
        return COLS / 2 + x * f * KX, ROW0 - y2 * f * KY, depth

    def rotate(self, N, yaw):
        c, s = math.cos(yaw), math.sin(yaw)
        x = N[:, 0] * c - N[:, 2] * s
        z = N[:, 0] * s + N[:, 2] * c
        cp, sp = math.cos(PITCH), math.sin(PITCH)
        return np.stack([x, N[:, 1] * cp - z * sp, N[:, 1] * sp + z * cp], 1)

    def frame(self, t):
        a = self.a
        yaw = math.radians(t * ROT_SPEED)
        char = self.bg_char.copy()
        col = self.bg_col.copy()
        lights_on = int((t >= self.light_t0).sum())

        # nền tuyết hắt ánh đèn vàng ấm quanh gốc cây
        warm = np.array(WARM) * 255
        glow_floor = np.exp(-self.floor_d ** 2 * 1.6) * 0.55 * lights_on / N_LIGHTS
        col[self.floor] = col[self.floor] * (1 - glow_floor[self.floor, None]) + warm * glow_floor[self.floor, None]

        # tuyết rơi phía sau cây
        fy = (self.f_y + self.f_v * t) % ROWS
        fx = (self.f_x + 1.6 * np.sin(t * 0.6 + self.f_ph)) % COLS
        fr, fc = fy.astype(int), fx.astype(int)
        f_chr = np.where(self.f_size < 0.55, ord("+"), np.where(self.f_size < 0.85, ord("."), ord("*")))
        f_lum = 0.55 + 0.45 * np.sin(t * 2.0 + self.f_ph * 3) ** 2
        back = ~self.f_front
        char[fr[back], fc[back]] = f_chr[back]
        col[fr[back], fc[back]] = (np.array([215, 225, 245]) * f_lum[back, None])

        # các điểm 3D đã xuất hiện
        vis = np.nonzero(t >= a["t0"])[0]
        if len(vis):
            P = a["p"][vis].copy()
            dt = t - a["t0"][vis]
            pop = a["pop"][vis]
            if pop.any():
                s = ease_out_back(dt[pop] / 0.35)[:, None]
                P[pop] = a["ctr"][vis][pop] + (P[pop] - a["ctr"][vis][pop]) * s
            drop = a["drop"][vis]
            if drop.any():
                x = np.clip(dt[drop] / 0.5, 0, 1)
                bounce = 0.9 * (1 - x) ** 2 + 0.05 * np.sin(x * np.pi) * (x > 0.6)
                P[drop, 1] += bounce
            cx, cy, depth = self.project(P, yaw)
            ci, ri = np.floor(cx).astype(int), np.floor(cy).astype(int)
            ok = (ci >= 0) & (ci < COLS) & (ri >= 0) & (ri < ROWS)
            vis, ci, ri, depth, dt = vis[ok], ci[ok], ri[ok], depth[ok], dt[ok]
            cell = ri * COLS + ci
            order = np.argsort(-depth)                 # xa trước, gần sau -> gần thắng
            win = np.full(ROWS * COLS, -1)
            win[cell[order]] = order
            sel = win[win >= 0]
            w = vis[sel]
            cells = cell[sel]
            rr, cc = cells // COLS, cells % COLS
            k = a["k"][w]
            n = self.rotate(a["n"][w], yaw)
            L = unit(np.array([-0.45, 0.55, 0.70]))
            diff = np.clip(n @ L, 0, 1)
            rgb = a["c"][w].copy()
            lum = a["base"][w] * (0.26 + 0.74 * diff)
            age = np.clip(dt[sel] / 0.35, 0.35, 1)       # vừa mọc ra thì mờ
            lum *= age

            ti = k == TINSEL
            glint = np.maximum(0, np.sin(t * 5 + a["ph"][w][ti] * 40)) ** 16
            lum[ti] = 0.55 + 0.5 * diff[ti] + 0.45 * glint
            rgb[ti] = rgb[ti] + (1 - rgb[ti]) * glint[:, None] * 0.8

            bi = k == BALL
            H = unit(L + np.array([0, 0, 1.0]))
            spec = np.clip(n[bi] @ H, 0, 1) ** 24
            lum[bi] = 0.16 + 0.82 * diff[bi] + 0.9 * spec
            rgb[bi] = rgb[bi] * (1 - 0.8 * spec[:, None]) + 0.8 * spec[:, None]

            gi = k == GIFT
            lum[gi] = 0.30 + 0.75 * diff[gi]

            li = k == LIGHT
            ph = a["ph"][w][li]
            on = 0.55 + 0.45 * np.sin(t * 2.6 + ph * TAU)
            flash = np.clip(1 - dt[sel][li] / 0.4, 0, 1)
            lum[li] = 0.80 + 0.2 * on + flash

            idx = np.clip(((lum + self.dither[w]) * (len(RAMP) - 1)).astype(int), 0, len(RAMP) - 1)
            codes = RAMP[idx]
            codes[li] = np.where(on > 0.75, ord("@"), np.where(on > 0.35, ord("O"), ord("o")))
            out = np.clip(rgb * (0.30 + 0.95 * lum[:, None]), 0, 1) * 255
            out[li] = np.clip(rgb[li] * (0.75 + 0.35 * on[:, None] + flash[:, None]), 0, 1) * 255
            char[rr, cc] = codes
            col[rr, cc] = out
            solid = np.zeros((ROWS, COLS), bool)
            solid[rr, cc] = True

            # quầng sáng quanh các bóng đèn nhìn thấy được
            if li.any():
                g = np.zeros((ROWS, COLS))
                lr, lc = rr[li], cc[li]
                for dr, dc, wt in ((0, 1, .5), (0, -1, .5), (1, 0, .4), (-1, 0, .4), (0, 2, .2), (0, -2, .2),
                                   (1, 1, .22), (1, -1, .22), (-1, 1, .22), (-1, -1, .22)):
                    r2, c2 = lr + dr, lc + dc
                    m = (r2 >= 0) & (r2 < ROWS) & (c2 >= 0) & (c2 < COLS)
                    np.add.at(g, (r2[m], c2[m]), wt * on[m])
                g[lr, lc] = 0
                g = np.clip(g, 0, 0.75)
                gm = g > 0.02
                col[gm] = col[gm] * (1 - 0.3 * g[gm, None]) + warm * 0.3 * g[gm, None]
                empty = gm & ~solid & (g > 0.3)
                char[empty] = ord(".")
        else:
            solid = np.zeros((ROWS, COLS), bool)

        # tuyết rơi phía trước
        fr_, fc_ = fr[self.f_front], fc[self.f_front]
        char[fr_, fc_] = f_chr[self.f_front]
        col[fr_, fc_] = np.array([235, 240, 255]) * f_lum[self.f_front, None]

        # ngôi sao
        if t > T_STAR:
            on = float(smooth((t - T_STAR) / 0.3))
            flash = float(np.clip(1 - (t - T_STAR) / 1.0, 0, 1) ** 2)
            tx, ty, _ = self.project(np.array([[0, Y1 + 0.09, 0]]), yaw)
            star(char, col, solid, float(tx[0]), float(ty[0]),
                 (2.6 + 3.0 * on) * (1 + 0.05 * math.sin(t * 2.0)), t, on, flash)

        # dòng chữ
        if t > T_MSG:
            row, x0 = ROWS - 9, (COLS - len(MESSAGE)) // 2
            shown = min(len(MESSAGE), int((t - T_MSG) * 10))
            char[row - 1:row + 2, max(x0 - 3, 0):x0 + shown + 3] = 0
            for i, chx in enumerate(MESSAGE[:shown]):
                if chx != " ":
                    tint = (RED, GOLD, GREEN_BOX)[(i // 2 + int(t * 1.5)) % 3]
                    br = 0.85 + 0.25 * math.sin(t * 5 + i * 0.6)
                    char[row, x0 + i] = ord(chx)
                    col[row, x0 + i] = np.clip(np.array(tint) * br, 0, 1) * 255

        info = dict(rotation=(t * ROT_SPEED) % 360, lights=lights_on, letters=int((char > 0).sum()))
        return char, col, info


def star(char, col, solid, cx, cy, size, t, power, flash):
    """Tia sáng mảnh trước, rồi ngôi sao năm cánh đặc; lúc mới sáng thì lóe trắng."""
    tint = np.array(GOLD) + (1 - np.array(GOLD)) * flash
    power = power * (1 + 1.6 * flash)
    # tia đi theo từng ô: ngang '-', chéo '/' '\', dọc '|' (không có tia chĩa xuống thân cây)
    rays = ((1, 0, "-", 0.45), (1, -1, "/", 0.55), (0, -1, "|", 1.0), (-1, -1, "\\", 0.55), (-1, 0, "-", 0.45))
    x0, y0 = int(round(cx - 0.5)), int(round(cy - 0.5))
    for k, (dx, dy, glyph, f) in enumerate(rays):
        reach = size * (3.0 + 0.8 * math.sin(t * 3 + k * 1.3)) * f * (1 + flash)
        step_len = math.hypot(dx, dy * ASPECT)            # độ dài một bước tính theo cột
        i = max(1, int(size * (0.75 if dx else 0.55) / step_len))
        while i * step_len < reach:
            x, y = x0 + dx * i, y0 + dy * i
            if 0 <= x < COLS and 0 <= y < ROWS and not solid[y, x]:
                fade = 1 - i * step_len / reach
                char[y, x] = ord(glyph if fade > 0.2 else ".")
                col[y, x] = np.clip(tint * (0.18 + 0.7 * fade) * min(1.3, power), 0, 1) * 255
            i += 1
    # ngôi sao 5 cánh đặc
    poly = []
    for i in range(10):
        r = size if i % 2 == 0 else size * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        poly.append((r * math.cos(a), r * math.sin(a)))
    r0, r1 = int(cy - size / ASPECT) - 1, int(cy + size / ASPECT) + 2
    c0, c1 = int(cx - size) - 1, int(cx + size) + 2
    for y in range(max(r0, 0), min(r1, ROWS)):
        for x in range(max(c0, 0), min(c1, COLS)):
            px, py = x + 0.5 - cx, (y + 0.5 - cy) * ASPECT
            if inside(poly, px, py):
                dd = math.hypot(px, py) / size
                char[y, x] = ord("@" if dd < 0.32 else "#" if dd < 0.75 else "*")
                core = np.array([1.0, 0.97, 0.85])
                c = tint * (1 - 0.5 * (1 - dd)) + core * 0.5 * (1 - dd)
                col[y, x] = np.clip(c * (0.75 + 0.35 * power), 0, 1) * 255
                solid[y, x] = True


def inside(poly, px, py):
    res = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
            res = not res
    return res


# ------------------------------------------------------------------- cửa sổ
class Renderer:
    def __init__(self, scale=1.0):
        self.cw, self.ch = max(5, round(CW * scale)), max(8, round(CH * scale))
        self.w, self.h = COLS * self.cw, ROWS * self.ch
        self.font = pygame.font.SysFont(MONO, max(8, round(FONT_PX * scale)))
        self.hud = pygame.font.SysFont(MONO, max(8, round(13 * scale)))
        self.cache = {}
        self.glow = True

    def glyph(self, code, q):
        key = (code, q)
        s = self.cache.get(key)
        if s is None:
            rgb = ((q >> 10) << 3 | 4, ((q >> 5) & 31) << 3 | 4, (q & 31) << 3 | 4)
            s = self.font.render(chr(code), True, rgb)
            self.cache[key] = s
        return s

    def draw(self, surf, char, col, info, t, paused):
        surf.fill((5, 7, 12))
        rr, cc = np.nonzero(char)
        codes = char[rr, cc]
        c8 = np.clip(col[rr, cc], 0, 255).astype(int) >> 3
        q = (c8[:, 0] << 10) | (c8[:, 1] << 5) | c8[:, 2]
        cw, ch = self.cw, self.ch
        surf.blits([(self.glyph(int(a), int(b)), (int(x) * cw, int(y) * ch))
                    for a, b, x, y in zip(codes, q, cc, rr)], doreturn=False)
        if self.glow:                                   # bloom nhẹ cho đèn, sao, chữ
            small = pygame.transform.smoothscale(surf, (self.w // 6, self.h // 6))
            big = pygame.transform.smoothscale(small, (self.w, self.h))
            big.fill((120, 120, 120), special_flags=pygame.BLEND_RGB_MULT)
            surf.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        hud = self.hud
        lh = hud.get_linesize()
        y = self.h - 3 * lh - 8
        surf.blit(hud.render(TITLE, True, SIGN), (12, y))
        surf.blit(hud.render(f"rotation {info['rotation']:6.2f}°      lights · {info['lights']}", True, DIM),
                  (12, y + lh))
        surf.blit(hud.render(f"letters {info['letters']:,}", True, DIM), (12, y + 2 * lh))
        tag = hud.render(f"t {t:4.1f}" + ("  || paused" if paused else ""), True, ACCENT)
        surf.blit(tag, (self.w - tag.get_width() - 12, 8))
        if t < 6 or paused:
            hint = hud.render(HINT, True, DIM)
            surf.blit(hint, (self.w - hint.get_width() - 12, self.h - lh - 8))


def find_music():
    if "--music" in sys.argv:
        i = sys.argv.index("--music")
        if len(sys.argv) <= i + 1:
            sys.exit("--music cần đường dẫn file nhạc")
        return sys.argv[i + 1]
    here = os.path.dirname(os.path.abspath(__file__))
    for ext in ("mp3", "ogg", "wav", "flac"):
        path = os.path.join(here, "music." + ext)
        if os.path.exists(path):
            return path
    return None


def start_music():
    """Phát nhạc nền; trả về độ dài nhạc (giây), hoặc 0 nếu không có nhạc."""
    path = find_music()
    if path is None:
        print("Không thấy file music.mp3 cạnh chương trình -> chạy không có nhạc.")
        return 0
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        length = pygame.mixer.Sound(path).get_length()
        pygame.mixer.music.load(path)
        pygame.mixer.music.play()
        return max(length, 0.1)
    except pygame.error as e:
        print("Không phát được nhạc:", e)
        return 0


def main():
    pygame.init()
    scene = Scene()

    if "--snapshot" in sys.argv:
        i = sys.argv.index("--snapshot")
        t = float(sys.argv[i + 1]) if len(sys.argv) > i + 1 else 18.0
        out = sys.argv[i + 2] if len(sys.argv) > i + 2 else "tree.png"
        ren = Renderer()
        surf = pygame.Surface((ren.w, ren.h))
        char, col, info = scene.frame(t)
        ren.draw(surf, char, col, info, t, False)
        pygame.image.save(surf, out)
        print("saved", out)
        return

    info = pygame.display.Info()
    scale = min(1.0, (info.current_h - 90) / (ROWS * CH)) if info.current_h > 0 else 1.0
    ren = Renderer(scale)
    screen = pygame.display.set_mode((ren.w, ren.h))
    pygame.display.set_caption(TITLE)
    clock = pygame.time.Clock()
    t, paused = 0.0, False
    music = start_music()
    speed = max(1.0, T_FULL / music) if music else 1.0   # nhạc ngắn thì chạy nhanh hơn cho kịp hiện hết chữ
    while True:
        dt = clock.tick(30) / 1000.0
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                pygame.quit()
                return
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_SPACE:
                    paused = not paused
                    if music:
                        (pygame.mixer.music.pause if paused else pygame.mixer.music.unpause)()
                elif ev.key == pygame.K_r:
                    t, paused = 0.0, False
                    if music:
                        pygame.mixer.music.play()
                elif ev.key == pygame.K_g:
                    ren.glow = not ren.glow
                elif ev.key == pygame.K_s:
                    name = time.strftime("christmas_tree_%Y%m%d_%H%M%S.png")
                    pygame.image.save(screen, name)
                    print("saved", name)
        if music and not paused and not pygame.mixer.music.get_busy():
            pygame.quit()                              # hết nhạc -> dừng chương trình
            return
        if not paused:
            t += min(dt, 0.1) * speed
        char, col, inf = scene.frame(t)
        ren.draw(screen, char, col, inf, t, paused)
        pygame.display.flip()


if __name__ == "__main__":
    main()

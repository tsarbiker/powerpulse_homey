#!/usr/bin/env python3
"""Render the app and driver images (original illustration of the PowerPulse Gen 1 with its cable holder).

    python3 scripts/make_images.py
"""

import math
import os

from PIL import Image, ImageDraw, ImageFilter

_orig_rr = ImageDraw.ImageDraw.rounded_rectangle


def _safe_rounded_rectangle(self, xy, radius=0, *args, **kwargs):
    """Clamp the corner radius so tiny shapes at small image sizes don't fail."""
    (x0, y0, x1, y1) = (xy[0][0], xy[0][1], xy[1][0], xy[1][1]) if len(xy) == 2 else xy
    r = max(0, min(radius, (x1 - x0) / 2 - 1, (y1 - y0) / 2 - 1))
    return _orig_rr(self, xy, int(r), *args, **kwargs)


ImageDraw.ImageDraw.rounded_rectangle = _safe_rounded_rectangle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SS = 4  # supersampling factor

BODY_TOP = (246, 247, 249)
BODY_BOTTOM = (214, 218, 224)
PANEL = (28, 32, 38)
PANEL_EDGE = (52, 58, 66)
LED = (40, 230, 170)
CABLE = (36, 39, 45)
CABLE_HI = (70, 75, 84)
# background gradient: dark slate, top -> bottom (matches the EcoFlow app's device screen)
BG_TOP = (51, 55, 63)
BG_BOTTOM = (73, 77, 87)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))


def vertical_gradient(size, top, bottom):
    w, h = size
    g = Image.new("RGB", (1, h))
    for y in range(h):
        g.putpixel((0, y), lerp(top, bottom, y / max(1, h - 1)))
    return g.resize((w, h))


def rounded_mask(size, box, radius):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle(box, radius=radius, fill=255)
    return m


def bezier(p0, p1, p2, p3, n=120):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0]
        y = u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts


def stroke(draw, pts, width, color):
    r = width / 2
    for x, y in pts:
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color)


def ellipse_points(cx, cy, rx, ry, a0=0, a1=360, n=360, wobble=0.0, seed=0):
    """Ellipse; with wobble > 0 the radius varies smoothly, like a real hanging cable loop."""
    ph1, ph2 = seed * 1.7 + 0.4, seed * 2.9 + 1.1
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        k = 1 + wobble * (math.sin(2 * a + ph1) * 0.6 + math.sin(5 * a + ph2) * 0.4)
        # gravity: the bottom of a hanging loop sags slightly lower and flatter
        sag = 1 + wobble * 0.8 * max(0.0, math.sin(a)) ** 3
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * sag * math.sin(a)))
    return pts


def g(v):
    """Neutral grey (the real charger has no colour tint)."""
    return (v, v, v)


def draw_charger(img, cx, top, height):
    """PowerPulse Gen 1 style wallbox with its wall holster and coiled cable.
    Proportions and greys measured from a reference photo; `height` = whole composition."""
    u = height
    X = lambda f: cx + f * u  # noqa: E731
    Y = lambda f: top + f * u  # noqa: E731
    d = ImageDraw.Draw(img)
    cw = u * 0.0125
    CAB, CAB_HI = g(50), g(84)

    # ---------------- geometry
    bx0, bx1, by0, by1 = X(-0.088), X(0.088), Y(0.0), Y(0.30)
    split = Y(0.21)                      # silver front / dark band
    brad = u * 0.012
    hc = X(0.005)                        # holster centre
    cov = (hc - u * 0.046, Y(0.516), hc + u * 0.046, Y(0.600))
    back = (hc - u * 0.054, Y(0.548), hc + u * 0.054, Y(0.680))
    loops = [(X(-0.004), Y(0.752), u * 0.232, u * 0.250), (X(0.002), Y(0.748), u * 0.203, u * 0.233)]
    WOB = 0.035

    # ---------------- shadows
    sh = Image.new("L", img.size, 0)
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([bx0 + u * 0.01, by0 + u * 0.012, bx1 + u * 0.016, by1 + u * 0.016], radius=brad, fill=95)
    sd.rounded_rectangle([back[0] + u * 0.008, back[1] + u * 0.01, back[2] + u * 0.014, back[3] + u * 0.014], radius=u * 0.01, fill=80)
    for li, (lx, ly, rx, ry) in enumerate(loops):
        stroke(sd, [(x + u * 0.012, y + u * 0.016) for x, y in ellipse_points(lx, ly, rx, ry, 0, 360, 720, WOB, li)], cw * 1.1, 70)
    sh = sh.filter(ImageFilter.GaussianBlur(u * 0.014))
    img.paste(Image.new("RGBA", img.size, (0, 0, 0, 255)), (0, 0), sh)
    d = ImageDraw.Draw(img)

    # ---------------- cable loops (behind the holster)
    for li, (lx, ly, rx, ry) in enumerate(loops):
        stroke(d, ellipse_points(lx, ly, rx, ry, 0, 360, 720, WOB, li), cw, CAB)
        stroke(d, [(x - cw * 0.18, y - cw * 0.18) for x, y in ellipse_points(lx, ly, rx, ry, 150, 300, 300, WOB, li)], cw * 0.22, CAB_HI)

    # main cable: right gland -> down -> into the loops at the top right
    a = math.radians(-48)
    ex_, ey_ = ellipse_points(*loops[0], -48, -48, 1, WOB, 0)[0]
    tx, ty = -math.sin(a) * loops[0][2], math.cos(a) * loops[0][3]  # loop tangent
    k = 0.35
    stroke(d, bezier((X(0.05), Y(0.33)), (X(0.05), Y(0.44)), (ex_ + tx * k, ey_ + ty * k * -1 if False else ey_ - ty * k), (ex_, ey_)), cw, CAB)
    # pigtail with round cap (left gland)
    stroke(d, [(X(-0.04), Y(0.33) + i * u * 0.0008) for i in range(int(0.075 / 0.0008))], cw * 0.8, CAB)
    cr = u * 0.016
    d.ellipse([X(-0.04) - cr, Y(0.413) - cr, X(-0.04) + cr, Y(0.413) + cr], fill=g(44))
    d.ellipse([X(-0.04) - cr * 0.55, Y(0.413) - cr * 0.7, X(-0.04) + cr * 0.1, Y(0.413) - cr * 0.2], fill=g(70))

    # ---------------- glands with ribbed nuts
    for gx in (X(-0.04), X(0.05)):
        d.rounded_rectangle([gx - u * 0.016, by1 - u * 0.002, gx + u * 0.016, by1 + u * 0.016], radius=u * 0.003, fill=g(46))
        for k in range(4):
            xx = gx - u * 0.012 + k * u * 0.008
            d.line([(xx, by1 + u * 0.002), (xx, by1 + u * 0.014)], fill=g(30), width=max(1, int(u * 0.002)))
        d.rounded_rectangle([gx - u * 0.010, by1 + u * 0.014, gx + u * 0.010, by1 + u * 0.034], radius=u * 0.003, fill=g(38))

    # ---------------- housing
    front = vertical_gradient(img.size, g(212), g(176)).convert("RGBA")
    tex = Image.new("L", img.size, 0)
    td = ImageDraw.Draw(tex)
    rnd = __import__("random").Random(3)
    yy = by0
    while yy < split:
        td.line([(bx0, yy), (bx1, yy)], fill=rnd.randint(0, 16), width=max(1, int(u * 0.0012)))
        yy += u * 0.0024
    front.paste(Image.new("RGBA", img.size, (255, 255, 255, 255)), (0, 0), tex)
    fm = Image.new("L", img.size, 0)
    ImageDraw.Draw(fm).rounded_rectangle([bx0, by0, bx1, split + brad], radius=brad, fill=255)
    img.paste(front, (0, 0), fm)
    d = ImageDraw.Draw(img)
    # top edge highlight, side shading
    d.line([(bx0 + brad, by0 + u * 0.002), (bx1 - brad, by0 + u * 0.002)], fill=g(232), width=max(1, int(u * 0.003)))
    d.rectangle([bx0, by0 + brad, bx0 + u * 0.004, split], fill=g(200))
    d.rectangle([bx1 - u * 0.005, by0 + brad, bx1, split], fill=g(160))

    spec = Image.new("L", img.size, 0)
    ImageDraw.Draw(spec).polygon([(bx0, by0 + (split - by0) * 0.15), (bx0 + (bx1 - bx0) * 0.55, by0), (bx0 + (bx1 - bx0) * 0.85, by0), (bx0, by0 + (split - by0) * 0.75)], fill=46)
    spec = spec.filter(ImageFilter.GaussianBlur(u * 0.02))
    img.paste(Image.new("RGBA", img.size, (255, 255, 255, 255)), (0, 0), Image.composite(spec, Image.new("L", img.size, 0), fm))
    d = ImageDraw.Draw(img)
    # dark band
    band = vertical_gradient(img.size, g(72), g(60)).convert("RGBA")
    bm = Image.new("L", img.size, 0)
    ImageDraw.Draw(bm).rounded_rectangle([bx0, split - brad, bx1, by1], radius=brad, fill=255)
    ImageDraw.Draw(bm).rectangle([bx0, split - brad, bx1, split], fill=0)
    img.paste(band, (0, 0), bm)
    d = ImageDraw.Draw(img)
    # lip: the silver front overhangs the band (shadow line under it)
    d.rectangle([bx0, split, bx1, split + u * 0.009], fill=g(38))
    # light window centred under the lip
    d.rounded_rectangle([X(-0.035), split + u * 0.002, X(0.035), split + u * 0.011], radius=u * 0.004, fill=g(196))
    # subtle band edge highlights
    d.line([(bx0 + u * 0.004, split + u * 0.012), (bx0 + u * 0.004, by1 - brad)], fill=g(84), width=max(1, int(u * 0.002)))
    # tiny notch at the bottom centre
    d.rectangle([X(0.006), by1 - u * 0.006, X(0.022), by1], fill=g(46))

    # ---------------- holster back plate
    d.rounded_rectangle(back, radius=u * 0.008, fill=g(74))
    d.rounded_rectangle([back[0], back[1], back[0] + u * 0.004, back[3] - u * 0.008], radius=u * 0.002, fill=g(90))

    # cable segments passing over the back plate, under the cover
    for li, (lx, ly, rx, ry) in enumerate(loops):
        stroke(d, ellipse_points(lx, ly, rx, ry, 245, 295, 120, WOB, li), cw, CAB)

    # ---------------- cover (cup shape: wide flat top, sides tapering in)
    c0x, c0y, c1x, c1y = cov
    cup = [(c0x, c0y + u * 0.006), (c0x + u * 0.006, c0y), (c1x - u * 0.006, c0y), (c1x, c0y + u * 0.006),
           (c1x - u * 0.004, c1y - u * 0.03), (c1x - u * 0.016, c1y), (c0x + u * 0.016, c1y), (c0x + u * 0.004, c1y - u * 0.03)]
    cm = Image.new("L", img.size, 0)
    ImageDraw.Draw(cm).polygon(cup, fill=255)
    img.paste(vertical_gradient(img.size, g(118), g(96)).convert("RGBA"), (0, 0), cm)
    d = ImageDraw.Draw(img)
    d.line([(c0x + u * 0.006, c0y + u * 0.002), (c1x - u * 0.006, c0y + u * 0.002)], fill=g(146), width=max(1, int(u * 0.003)))
    # light latch strip under the cover
    d.rounded_rectangle([hc - u * 0.031, c1y - u * 0.004, hc + u * 0.031, c1y + u * 0.013], radius=u * 0.003, fill=g(122))

    # ---------------- Type 2 plug docked, pointing down
    pt = c1y + u * 0.013
    prof = [(0.000, 0.026), (0.010, 0.032), (0.035, 0.031), (0.060, 0.024), (0.100, 0.019),
            (0.150, 0.016), (0.185, 0.014), (0.200, 0.010)]
    right = [(hc + w * u, pt + t * u) for t, w in prof]
    left = [(hc - w * u, pt + t * u) for t, w in reversed(prof)]
    d.polygon(right + left, fill=g(44))
    # left highlight and grip ridges
    hl = [(hc - w * u * 0.55, pt + t * u) for t, w in prof[1:-1]]
    hl2 = [(hc - w * u * 0.8, pt + t * u) for t, w in reversed(prof[1:-1])]
    d.polygon(hl + hl2, fill=g(68))
    for k in range(5):
        ry_ = pt + u * (0.11 + k * 0.014)
        d.line([(hc - u * 0.014, ry_), (hc + u * 0.014, ry_)], fill=g(40), width=max(1, int(u * 0.0018)))
    # strain relief and cable down to the loops
    pb = pt + u * 0.200
    d.rounded_rectangle([hc - u * 0.009, pb - u * 0.002, hc + u * 0.009, pb + u * 0.03], radius=u * 0.004, fill=g(40))
    stroke(d, bezier((hc, pb + u * 0.03), (hc, Y(0.93)), (hc - u * 0.02, Y(0.975)), (X(-0.06), Y(0.998))), cw, CAB)


def sine_points(W, y, amp, cycles=5.5, n=8000):
    """AC sine wave across the full width, calmer behind the (centred) charger."""
    pts = []
    for i in range(n + 1):
        t = i / n
        env = 0.25 + 0.75 * min(1, abs(t - 0.5) * 3.0)
        pts.append((W * t, y - amp * env * math.sin(t * 2 * math.pi * cycles)))
    return pts


def stroke_dense(d, pts, width, color):
    """Stroke a polyline with overlapping circles (smooth at any steepness)."""
    r = width / 2
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        steps = max(1, int(math.hypot(x1 - x0, y1 - y0) / (r * 0.5)))
        for k in range(steps):
            x, y = x0 + (x1 - x0) * k / steps, y0 + (y1 - y0) * k / steps
            d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def app_image(w, h, path):
    """Lifestyle scene: the charger on an outside wall (anthracite wooden cladding) above a
    paved driveway, lit by a wall lamp. Charger centred: Homey crops the middle for the banner."""
    import random as _r
    W, H = w * SS, h * SS
    rnd = _r.Random(11)
    ground_y = H * 0.84
    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    d = ImageDraw.Draw(img)

    # --- wall: vertical anthracite boards with seams and faint grain
    bw = W / 26
    x = -rnd.uniform(0, bw)
    while x < W:
        v = rnd.randint(-5, 5)
        top, bot = (58 + v, 62 + v, 70 + v), (50 + v, 54 + v, 61 + v)
        board = vertical_gradient((int(bw) + 2, int(ground_y)), top, bot)
        img.paste(board, (int(x), 0))
        for _ in range(3):
            gx = x + rnd.uniform(bw * 0.1, bw * 0.9)
            d.line([(gx, rnd.uniform(0, ground_y * 0.3)), (gx + rnd.uniform(-2, 2) * SS, rnd.uniform(ground_y * 0.6, ground_y))],
                   fill=(61 + v, 65 + v, 73 + v), width=max(1, SS // 3))
        d.line([(x, 0), (x, ground_y)], fill=(28, 31, 36), width=max(2, int(W * 0.0025)))
        d.line([(x + W * 0.0028, 0), (x + W * 0.0028, ground_y)], fill=(78 + v, 82 + v, 90 + v), width=max(1, int(W * 0.0012)))
        d.line([(x + bw - W * 0.002, 0), (x + bw - W * 0.002, ground_y)], fill=(44 + v, 47 + v, 54 + v), width=max(1, int(W * 0.0012)))
        x += bw

    x = 0
    nail_rows = (H * 0.08, H * 0.45, H * 0.78)
    for i in range(30):
        bx_ = -bw + i * bw
        for ny in nail_rows:
            for nx in (bx_ + bw * 0.22, bx_ + bw * 0.78):
                jx, jy = nx + rnd.uniform(-1, 1) * SS, ny + rnd.uniform(-3, 3) * SS
                r = W * 0.0016
                d.ellipse([jx - r, jy - r, jx + r, jy + r], fill=(38, 41, 46))
                d.ellipse([jx - r * 0.5, jy - r * 0.7, jx + r * 0.2, jy - r * 0.1], fill=(92, 96, 104))
    weather = Image.effect_noise((W // 8, H // 8), 40).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(W * 0.004))
    wmask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(wmask).rectangle([0, 0, W, ground_y], fill=255)
    img.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), Image.composite(Image.eval(weather, lambda v: max(0, v - 128) // 3), Image.new("L", (W, H), 0), wmask))
    splash = vertical_gradient((W, H), (0, 0, 0), (0, 0, 0)).convert("L")
    sp = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sp).rectangle([0, ground_y - H * 0.09, W, ground_y], fill=1)
    grad = vertical_gradient((1, int(H * 0.09)), (0, 0, 0), (70, 70, 70)).convert("L").resize((W, int(H * 0.09)))
    spl = Image.new("L", (W, H), 0)
    spl.paste(grad, (0, int(ground_y - H * 0.09)))
    speck = Image.effect_noise((W, H), 70).point(lambda v: 255 if v > 205 else 0).filter(ImageFilter.GaussianBlur(SS * 0.6))
    spl = Image.composite(spl, Image.new("L", (W, H), 0), speck.point(lambda v: min(255, v * 2)))
    img.paste(Image.new("RGBA", (W, H), (40, 34, 28, 255)), (0, 0), Image.blend(spl, Image.eval(spl, lambda v: v // 2), 0.5))
    d = ImageDraw.Draw(img)

    # --- warm light from the wall lamp (left)
    lx, ly = W * 0.2, H * 0.2
    glow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(glow).polygon([(lx - W * 0.03, ly), (lx + W * 0.03, ly), (lx + W * 0.2, ground_y), (lx - W * 0.2, ground_y)], fill=120)
    ImageDraw.Draw(glow).ellipse([lx - W * 0.09, ly - H * 0.06, lx + W * 0.09, ly + H * 0.16], fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(W * 0.05))
    img.paste(Image.new("RGBA", (W, H), (255, 214, 160, 255)), (0, 0), Image.eval(glow, lambda v: int(v * 0.7)))
    cone = Image.new("L", (W, H), 0)
    ImageDraw.Draw(cone).polygon([(lx - W * 0.012, ly + H * 0.004), (lx + W * 0.012, ly + H * 0.004), (lx + W * 0.13, ground_y), (lx - W * 0.13, ground_y)], fill=110)
    cone = cone.filter(ImageFilter.GaussianBlur(W * 0.012))
    fade = vertical_gradient((W, H), (255, 255, 255), (60, 60, 60)).convert("L")
    cone = Image.composite(cone, Image.new("L", (W, H), 0), fade)
    img.paste(Image.new("RGBA", (W, H), (255, 220, 170, 255)), (0, 0), Image.eval(cone, lambda v: int(v * 0.6)))
    hot = Image.new("L", (W, H), 0)
    ImageDraw.Draw(hot).ellipse([lx - W * 0.03, ly - H * 0.01, lx + W * 0.03, ly + H * 0.07], fill=170)
    img.paste(Image.new("RGBA", (W, H), (255, 232, 196, 255)), (0, 0), hot.filter(ImageFilter.GaussianBlur(W * 0.015)))
    # soft overall light around the charger
    cl = Image.new("L", (W, H), 0)
    ImageDraw.Draw(cl).ellipse([W * 0.28, -H * 0.05, W * 0.72, H * 0.85], fill=62)
    img.paste(Image.new("RGBA", (W, H), (255, 255, 255, 255)), (0, 0), cl.filter(ImageFilter.GaussianBlur(W * 0.07)))
    d = ImageDraw.Draw(img)
    # lamp fixture
    d.rounded_rectangle([lx - W * 0.018, ly - H * 0.075, lx + W * 0.018, ly + H * 0.005], radius=W * 0.004, fill=(22, 24, 28))
    d.rectangle([lx - W * 0.012, ly - H * 0.004, lx + W * 0.012, ly + H * 0.004], fill=(255, 236, 200))

    # --- downpipe (right)
    px = W * 0.9
    d.rectangle([px - W * 0.011, 0, px + W * 0.011, ground_y], fill=(86, 90, 97))
    d.rectangle([px - W * 0.011, 0, px - W * 0.006, ground_y], fill=(112, 116, 123))
    for yy in (H * 0.12, H * 0.5):
        d.rectangle([px - W * 0.014, yy, px + W * 0.014, yy + H * 0.012], fill=(70, 74, 80))
    d.polygon([(px - W * 0.011, ground_y - H * 0.03), (px + W * 0.011, ground_y - H * 0.03), (px + W * 0.03, ground_y), (px + W * 0.005, ground_y)], fill=(86, 90, 97))

    # --- ground: paved driveway in perspective
    gr = vertical_gradient((W, int(H - ground_y) + 1), (118, 118, 116), (88, 88, 87)).convert("RGBA")
    img.paste(gr, (0, int(ground_y)))
    d = ImageDraw.Draw(img)
    vx = W * 0.5
    for k in range(-14, 15):
        x0 = vx + k * W * 0.045
        x1 = vx + k * W * 0.16
        d.line([(x0, ground_y), (x1, H)], fill=(78, 78, 77), width=max(2, int(W * 0.0018)))
    yy, step = ground_y + H * 0.015, H * 0.02
    while yy < H:
        d.line([(0, yy), (W, yy)], fill=(80, 80, 79), width=max(2, int(W * 0.0018)))
        yy += step
        step *= 1.45
    tone = Image.new("L", (W, H), 128)
    td2 = ImageDraw.Draw(tone)
    rows = []
    yy, step = ground_y + H * 0.015, H * 0.02
    prev = ground_y
    while prev < H:
        rows.append((prev, min(yy, H)))
        prev, yy, step = yy, yy + step, step * 1.45
    for (ya, yb) in rows:
        for k in range(-14, 14):
            def xat(kk, y):
                t = (y - ground_y) / (H - ground_y)
                return vx + kk * W * (0.045 + (0.16 - 0.045) * t)
            poly = [(xat(k, ya), ya), (xat(k + 1, ya), ya), (xat(k + 1, yb), yb), (xat(k, yb), yb)]
            td2.polygon(poly, fill=128 + rnd.randint(-10, 10))
    gmask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(gmask).rectangle([0, ground_y, W, H], fill=255)
    stone = Image.effect_noise((W, H), 22).filter(ImageFilter.GaussianBlur(SS * 0.4))
    tone = Image.blend(tone, stone, 0.35)
    dark = Image.eval(tone, lambda v: max(0, 128 - v) * 2)
    light = Image.eval(tone, lambda v: max(0, v - 128) * 2)
    img.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), Image.composite(dark, Image.new("L", (W, H), 0), gmask))
    img.paste(Image.new("RGBA", (W, H), (255, 255, 255, 255)), (0, 0), Image.composite(Image.eval(light, lambda v: v // 2), Image.new("L", (W, H), 0), gmask))
    d = ImageDraw.Draw(img)
    joints = Image.new("L", (W, H), 0)
    jd = ImageDraw.Draw(joints)
    for k in range(-14, 15):
        jd.line([(vx + k * W * 0.045, ground_y), (vx + k * W * 0.16, H)], fill=255, width=max(3, int(W * 0.004)))
    for (ya, yb) in rows:
        jd.line([(0, ya), (W, ya)], fill=255, width=max(3, int(W * 0.004)))
    moss = Image.effect_noise((W, H), 90).point(lambda v: 255 if v > 150 else 0)
    joints = Image.composite(joints, Image.new("L", (W, H), 0), moss).filter(ImageFilter.GaussianBlur(SS * 0.5))
    img.paste(Image.new("RGBA", (W, H), (52, 58, 40, 255)), (0, 0), Image.eval(joints, lambda v: int(v * 0.55)))
    d = ImageDraw.Draw(img)
    for _ in range(3):
        fx, fy = rnd.uniform(0.15, 0.85) * W, rnd.uniform(ground_y + H * 0.05, H * 0.95)
        size = rnd.uniform(0.008, 0.013) * W
        leaf = Image.new("L", (int(size * 3), int(size * 3)), 0)
        ImageDraw.Draw(leaf).ellipse([size * 0.6, size * 1.1, size * 2.4, size * 1.9], fill=200)
        leaf = leaf.rotate(rnd.uniform(0, 180), resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(SS * 0.4))
        col = rnd.choice([(120, 82, 40), (104, 76, 44), (132, 96, 48)])
        img.paste(Image.new("RGBA", leaf.size, col + (255,)), (int(fx), int(fy)), leaf)
    d = ImageDraw.Draw(img)
    # wall base: plinth + contact shadow
    d.rectangle([0, ground_y - H * 0.025, W, ground_y], fill=(44, 47, 52))
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle([0, ground_y, W, ground_y + H * 0.03], fill=120)
    img.paste(Image.new("RGBA", (W, H), (0, 0, 0, 255)), (0, 0), sh.filter(ImageFilter.GaussianBlur(H * 0.012)))
    # light pool on the ground under the lamp
    pool = Image.new("L", (W, H), 0)
    ImageDraw.Draw(pool).ellipse([lx - W * 0.22, ground_y - H * 0.02, lx + W * 0.22, H * 1.05], fill=80)
    img.paste(Image.new("RGBA", (W, H), (255, 214, 160, 255)), (0, 0), pool.filter(ImageFilter.GaussianBlur(W * 0.04)))

    # --- the charger
    draw_charger(img, W * 0.5, H * 0.07, H * 0.72)
    out = img.convert("RGB").resize((w, h), Image.LANCZOS)
    out = out.filter(ImageFilter.UnsharpMask(radius=1.1, percent=70, threshold=2))
    # vignette
    vig = Image.new("L", (w, h), 0)
    ImageDraw.Draw(vig).ellipse([-w * 0.25, -h * 0.35, w * 1.25, h * 1.35], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(w * 0.12))
    out = Image.composite(out, Image.blend(out, Image.new("RGB", (w, h), (0, 0, 0)), 0.45), vig)
    # fine photographic grain
    grain = Image.effect_noise((w, h), 18).convert("RGB")
    out = Image.blend(out, Image.merge("RGB", [Image.eval(c, lambda v: v) for c in grain.split()]), 0.035)
    out.save(path, optimize=True)


def driver_image(size, path):
    S = size * SS
    img = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    draw_charger(img, S * 0.5, S * 0.04, S * 0.92)
    img.convert("RGB").resize((size, size), Image.LANCZOS).save(path, optimize=True)


def main():
    for w, h, name in ((250, 175, "small"), (500, 350, "large"), (1000, 700, "xlarge")):
        app_image(w, h, os.path.join(ROOT, "assets", "images", f"{name}.png"))
    for s, name in ((75, "small"), (500, "large"), (1000, "xlarge")):
        driver_image(s, os.path.join(ROOT, "drivers", "powerpulse", "assets", "images", f"{name}.png"))


if __name__ == "__main__":
    main()

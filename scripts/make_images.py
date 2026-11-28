#!/usr/bin/env python3
"""Render the app and driver images (original illustration of the PowerPulse Gen 1 with its cable holder).

    python3 scripts/make_images.py
"""

import math
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SS = 4  # supersampling factor

BODY_TOP = (246, 247, 249)
BODY_BOTTOM = (214, 218, 224)
PANEL = (28, 32, 38)
PANEL_EDGE = (52, 58, 66)
LED = (40, 230, 170)
CABLE = (36, 39, 45)
CABLE_HI = (70, 75, 84)
BRAND_DARK = (12, 64, 48)
BRAND = (30, 127, 92)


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


def ellipse_points(cx, cy, rx, ry, a0=0, a1=360, n=360):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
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

    # ---------------- shadows
    sh = Image.new("L", img.size, 0)
    sd = ImageDraw.Draw(sh)
    sd.rounded_rectangle([bx0 + u * 0.01, by0 + u * 0.012, bx1 + u * 0.016, by1 + u * 0.016], radius=brad, fill=95)
    sd.rounded_rectangle([back[0] + u * 0.008, back[1] + u * 0.01, back[2] + u * 0.014, back[3] + u * 0.014], radius=u * 0.01, fill=80)
    sh = sh.filter(ImageFilter.GaussianBlur(u * 0.014))
    img.paste(Image.new("RGBA", img.size, (0, 0, 0, 255)), (0, 0), sh)
    d = ImageDraw.Draw(img)

    # ---------------- cable loops (behind the holster)
    for lx, ly, rx, ry in loops:
        stroke(d, ellipse_points(lx, ly, rx, ry, 0, 360, 720), cw, CAB)
        stroke(d, [(x - cw * 0.18, y - cw * 0.18) for x, y in ellipse_points(lx, ly, rx, ry, 150, 300, 300)], cw * 0.22, CAB_HI)

    # main cable: right gland -> down -> into the loops at the top right
    a = math.radians(-48)
    ex_, ey_ = loops[0][0] + loops[0][2] * math.cos(a), loops[0][1] + loops[0][3] * math.sin(a)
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
    for lx, ly, rx, ry in loops:
        stroke(d, ellipse_points(lx, ly, rx, ry, 245, 295, 120), cw, CAB)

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
    """Charger centred (Homey crops the middle of this image for the app page banner),
    with a glowing AC sine wave running across the full width behind it."""
    W, H = w * SS, h * SS
    img = vertical_gradient((W, H), BRAND, BRAND_DARK).convert("RGBA")
    light = Image.new("L", (W, H), 0)
    ImageDraw.Draw(light).ellipse([W * 0.2, -H * 0.3, W * 0.8, H * 0.8], fill=55)
    light = light.filter(ImageFilter.GaussianBlur(W * 0.08))
    img.paste(Image.new("RGBA", (W, H), (255, 255, 255, 255)), (0, 0), light)
    pts = sine_points(W, H * 0.42, H * 0.2)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    stroke_dense(ImageDraw.Draw(glow), pts, H * 0.03, LED + (255,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(H * 0.018)))
    stroke_dense(ImageDraw.Draw(img), pts, H * 0.012, (200, 255, 235, 255))
    draw_charger(img, W * 0.5, H * 0.06, H * 0.88)
    img.convert("RGB").resize((w, h), Image.LANCZOS).save(path, optimize=True)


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

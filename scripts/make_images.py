#!/usr/bin/env python3
"""Render the app and driver images (original illustration of a portrait wallbox).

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


def draw_charger(img, cx, top, height):
    """Draw the wallbox with cable and plug onto img (RGBA, supersampled coordinates)."""
    W, H = img.size
    h = height
    w = h * 0.63
    x0, y0 = cx - w / 2, top
    x1, y1 = cx + w / 2, top + h
    rad = w * 0.16

    # soft drop shadow
    sh = Image.new("L", img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle([x0 + w * 0.04, y0 + h * 0.05, x1 + w * 0.06, y1 + h * 0.05], radius=rad, fill=110)
    sh = sh.filter(ImageFilter.GaussianBlur(h * 0.045))
    img.paste(Image.new("RGBA", img.size, (0, 0, 0, 255)), (0, 0), sh)

    # cable (behind the plug, in front of the shadow): leaves the bottom, loops, ends in the plug
    d = ImageDraw.Draw(img)
    cw = w * 0.085
    start = (cx + w * 0.18, y1 - h * 0.02)
    loop_end = (cx + w * 0.78, y1 - h * 0.30)
    path = bezier(start, (cx + w * 0.2, y1 + h * 0.30), (cx + w * 1.05, y1 + h * 0.22), loop_end)
    stroke(d, path, cw, CABLE)
    stroke(d, [(x - cw * 0.12, y - cw * 0.12) for x, y in path], cw * 0.25, CABLE_HI)

    # housing with vertical gradient
    body = vertical_gradient(img.size, BODY_TOP, BODY_BOTTOM).convert("RGBA")
    img.paste(body, (0, 0), rounded_mask(img.size, [x0, y0, x1, y1], rad))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x1, y1], radius=rad, outline=(190, 195, 202), width=max(2, int(w * 0.012)))
    # top highlight
    hl = Image.new("L", img.size, 0)
    ImageDraw.Draw(hl).rounded_rectangle([x0 + w * 0.05, y0 + h * 0.015, x1 - w * 0.05, y0 + h * 0.06], radius=rad, fill=90)
    hl = hl.filter(ImageFilter.GaussianBlur(w * 0.02))
    img.paste(Image.new("RGBA", img.size, (255, 255, 255, 255)), (0, 0), hl)

    # dark front panel
    px0, py0, px1, py1 = x0 + w * 0.09, y0 + h * 0.07, x1 - w * 0.09, y1 - h * 0.17
    prad = rad * 0.7
    panel = vertical_gradient(img.size, (40, 45, 53), PANEL).convert("RGBA")
    img.paste(panel, (0, 0), rounded_mask(img.size, [px0, py0, px1, py1], prad))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([px0, py0, px1, py1], radius=prad, outline=PANEL_EDGE, width=max(2, int(w * 0.01)))
    # glass reflection
    gl = Image.new("L", img.size, 0)
    ImageDraw.Draw(gl).polygon([(px0, py0 + (py1 - py0) * 0.05), (px0 + (px1 - px0) * 0.55, py0), (px0 + (px1 - px0) * 0.2, py0), (px0, py0 + (py1 - py0) * 0.25)], fill=40)
    gl = gl.filter(ImageFilter.GaussianBlur(w * 0.01))
    img.paste(Image.new("RGBA", img.size, (255, 255, 255, 255)), (0, 0), Image.composite(gl, Image.new("L", img.size, 0), rounded_mask(img.size, [px0, py0, px1, py1], prad)))

    # LED status strip with glow
    lx0, lx1 = cx - w * 0.035, cx + w * 0.035
    ly0, ly1 = py0 + (py1 - py0) * 0.16, py0 + (py1 - py0) * 0.56
    glow = Image.new("L", img.size, 0)
    ImageDraw.Draw(glow).rounded_rectangle([lx0 - w * 0.03, ly0 - w * 0.03, lx1 + w * 0.03, ly1 + w * 0.03], radius=w * 0.06, fill=200)
    glow = glow.filter(ImageFilter.GaussianBlur(w * 0.06))
    img.paste(Image.new("RGBA", img.size, LED + (255,)), (0, 0), glow)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([lx0, ly0, lx1, ly1], radius=w * 0.035, fill=(170, 255, 225))

    # small bolt mark under the strip
    bs = w * 0.07
    bx, by = cx, py0 + (py1 - py0) * 0.75
    d.polygon([(bx + bs * 0.15, by - bs), (bx - bs * 0.55, by + bs * 0.12), (bx - bs * 0.02, by + bs * 0.12),
               (bx - bs * 0.15, by + bs), (bx + bs * 0.55, by - bs * 0.12), (bx + bs * 0.02, by - bs * 0.12)], fill=(120, 128, 140))

    # cable gland at the bottom
    d.rounded_rectangle([start[0] - cw * 0.8, y1 - h * 0.05, start[0] + cw * 0.8, y1 + h * 0.015], radius=cw * 0.3, fill=(60, 64, 72))

    # Type 2 plug at the end of the cable
    ang = math.radians(-35)
    pl, pw = w * 0.34, w * 0.2
    ex, ey = loop_end
    def rot(x, y):
        return (ex + x * math.cos(ang) - y * math.sin(ang), ey + x * math.sin(ang) + y * math.cos(ang))
    handle = [rot(-pl * 0.1, -pw * 0.38), rot(pl * 0.62, -pw * 0.45), rot(pl * 0.62, pw * 0.45), rot(-pl * 0.1, pw * 0.38)]
    d.polygon(handle, fill=(52, 56, 64))
    head_c = rot(pl * 0.78, 0)
    hr = pw * 0.62
    d.ellipse([head_c[0] - hr, head_c[1] - hr, head_c[0] + hr, head_c[1] + hr], fill=(60, 64, 72), outline=(95, 100, 110), width=max(2, int(w * 0.012)))
    fr = hr * 0.72
    d.ellipse([head_c[0] - fr, head_c[1] - fr, head_c[0] + fr, head_c[1] + fr], fill=(24, 26, 30))
    for k in range(7):
        if k == 6:
            px, py = head_c
        else:
            a = math.radians(k * 60 + 30)
            px, py = head_c[0] + math.cos(a) * fr * 0.55, head_c[1] + math.sin(a) * fr * 0.55
        pr = fr * 0.13
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(150, 156, 166))
    # LED ring on the plug
    d.arc([head_c[0] - hr * 1.02, head_c[1] - hr * 1.02, head_c[0] + hr * 1.02, head_c[1] + hr * 1.02], 200, 340, fill=LED, width=max(2, int(w * 0.018)))


def pulse_line(img, x0, x1, y, amp, width, color):
    d = ImageDraw.Draw(img)
    pts = []
    n = 1600
    for i in range(n + 1):
        t = i / n
        x = x0 + (x1 - x0) * t
        # flat - beat - flat - smaller beat - flat
        def beat(c, s, a):
            return a * math.exp(-((t - c) / s) ** 2) * math.sin((t - c) / s * 3.2)
        yv = y - amp * (beat(0.35, 0.045, 1.0) + beat(0.68, 0.035, 0.55))
        pts.append((x, yv))
    stroke(d, pts, width, color)


def app_image(w, h, path):
    W, H = w * SS, h * SS
    img = vertical_gradient((W, H), BRAND, BRAND_DARK).convert("RGBA")
    # subtle radial light
    light = Image.new("L", (W, H), 0)
    ImageDraw.Draw(light).ellipse([-W * 0.1, -H * 0.4, W * 0.7, H * 0.9], fill=60)
    light = light.filter(ImageFilter.GaussianBlur(W * 0.08))
    img.paste(Image.new("RGBA", (W, H), (255, 255, 255, 255)), (0, 0), light)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pulse_line(glow, W * 0.50, W * 0.98, H * 0.52, H * 0.22, int(H * 0.035), LED + (255,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(H * 0.02)))
    pulse_line(img, W * 0.50, W * 0.98, H * 0.52, H * 0.22, int(H * 0.018), (190, 255, 230, 255))
    draw_charger(img, W * 0.30, H * 0.12, H * 0.66)
    img.convert("RGB").resize((w, h), Image.LANCZOS).save(path, optimize=True)


def driver_image(size, path):
    S = size * SS
    img = Image.new("RGBA", (S, S), (255, 255, 255, 255))
    draw_charger(img, S * 0.44, S * 0.08, S * 0.68)
    img.convert("RGB").resize((size, size), Image.LANCZOS).save(path, optimize=True)


def main():
    for w, h, name in ((250, 175, "small"), (500, 350, "large"), (1000, 700, "xlarge")):
        app_image(w, h, os.path.join(ROOT, "assets", "images", f"{name}.png"))
    for s, name in ((75, "small"), (500, "large"), (1000, "xlarge")):
        driver_image(s, os.path.join(ROOT, "drivers", "powerpulse", "assets", "images", f"{name}.png"))


if __name__ == "__main__":
    main()

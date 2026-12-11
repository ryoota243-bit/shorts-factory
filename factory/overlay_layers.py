"""Diagram designs made for overlays on a cut video.

StackText / StackNumber: the parts (illustration, main caption, sub caption) are measured by their ink and
stacked with exactly equal gaps, so the spacing looks even. Each sets .box (ink area) for the panel.
TitleVS: an opening title in a warm, rounded, hand-drawn style (cream card, pastel drawings, rounded font).
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import visuals as V

FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


def round_font(size, weight="ExtraBold"):
    p = FONT_DIR / f"MPLUSRounded1c-{weight}.ttf"
    return ImageFont.truetype(str(p), size) if p.exists() else V.font(size)


def ink(img, thr=24):
    """Crop to what is actually drawn (text images carry empty margins above and below)."""
    bb = img.getchannel("A").point(lambda a: 255 if a > thr else 0).getbbox()
    return img.crop(bb) if bb else img


def rtext(s, size, fill, stroke=0, stroke_fill=(255, 255, 255), weight="ExtraBold"):
    f = round_font(size, weight)
    l, t, r, b = f.getbbox(s, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((4 - l, 4 - t), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return ink(im, 8)


def _stack(heights, gap):
    total = sum(heights) + gap * (len(heights) - 1)
    y, out = V.CONTENT_CY - total / 2, []
    for h in heights:
        out.append(y + h / 2)
        y += h + gap
    return out, total


class StackText(V.Layer):
    """emoji / main caption / sub caption, equal gaps between them."""

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        self.parts = []
        if spec.get("emoji"):
            self.parts.append(("emo", ink(V.emoji(spec["emoji"], spec.get("emoji_size", 180)))))
        self.parts.append(("main", ink(V.fit_text(spec.get("text", ""), spec.get("size", 110), 900, 420, min_size=64,
                                                  hi=self.accent, stroke=10, shadow=True))))
        if spec.get("sub"):
            self.parts.append(("sub", ink(V.rich_text(spec["sub"], spec.get("sub_size", 60), 900,
                                                      fill=(255, 255, 255), hi=self.accent, stroke=6))))
        gap = spec.get("gap", 44)
        self.ys, total = _stack([im.height for _, im in self.parts], gap)
        w = max(im.width for _, im in self.parts)
        top = V.CONTENT_CY - total / 2
        self.box = (int(V.W / 2 - w / 2), int(top), int(math.ceil(V.W / 2 + w / 2)), int(math.ceil(top + total)))

    def frame(self, t, dur):
        im = self.background(t, dur)
        for (kind, part), y in zip(self.parts, self.ys):
            if kind == "emo":
                V.place(im, part, V.W / 2, y, max(0.01, V.ease_back(t / 0.45)))
            elif kind == "main":
                p = (t - 0.15) / 0.4
                V.place(im, part, V.W / 2, y, 0.85 + 0.15 * V.ease_back(p), alpha=V.ease_out(p))
            else:
                p = V.ease_out((t - 0.4) / 0.3)
                V.place(im, part, V.W / 2, y + (1 - p) * 12, 1.0, alpha=p)
        return im


class StackNumber(V.NumberLayer):
    """label pill / number, equal gap; the number counts up when it is spoken (spec['delay'])."""

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        lab = ink(self.label)
        self.pill_img = V.rounded((lab.width + 70, lab.height + 44), 40, (255, 255, 255, 240))
        self.pill_img.alpha_composite(lab, (35, 22))
        final = self.num_img(self.fmt(self.value) if isinstance(self.value, (int, float)) else str(self.value))
        bb = final.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
        self.num_off = (bb[1] + bb[3]) / 2 - final.height / 2   # ink centre vs image centre
        u = V.scaled(self.unit, max(0.6, self.scale())) if self.unit else None
        row_w = final.width + (u.width - 6 if u else 0)
        gap = spec.get("gap", 44)
        (self.pill_y, self.num_y), total = _stack([self.pill_img.height, bb[3] - bb[1]], gap)
        w = max(self.pill_img.width, row_w)
        top = V.CONTENT_CY - total / 2
        self.box = (int(V.W / 2 - w / 2), int(top), int(math.ceil(V.W / 2 + w / 2)), int(math.ceil(top + total)))

    def frame(self, t, dur):
        im = self.background(t, dur)
        V.paste_center(im, self.pill_img, V.W / 2, self.pill_y, alpha=V.ease_out(t / 0.3))
        v, t = self.value, t - self.delay
        cy = self.num_y - self.num_off
        if t < 0:
            q = V.fit_text("？", 300, 400, 400, stroke=14, fill=self.accent, shadow=True)
            V.paste_center(im, q, V.W / 2, self.num_y, alpha=0.85)
            return im
        if isinstance(v, (int, float)):
            s = self.fmt(v * V.ease_out((t - 0.1) / 0.9) if self.count else v)
        else:
            s = str(v)
        n = self.num_img(s)
        u = V.scaled(self.unit, max(0.6, self.scale())) if self.unit else None
        total = n.width + (u.width - 6 if u else 0)
        left = V.W / 2 - total / 2
        V.paste_center(im, n, left + n.width / 2, cy)
        if u:
            base = cy + n.height / 2 - 0.16 * n.height
            V.paste_center(im, u, left + n.width - 6 + u.width / 2, base - u.height / 2 + 0.12 * u.height,
                           alpha=V.ease_out((t - 0.1) / 0.3))
        return im


# ---------- warm opening title ----------

CREAM, BROWN = (255, 248, 234), (110, 84, 62)
SS = 2  # drawings are made at 2x and scaled down for smooth edges


def _canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def _done(im):
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


def draw_school(w=250, h=230):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    s, ol = SS, 6 * SS
    # tower with clock
    d.rounded_rectangle((95 * s, 22 * s, 155 * s, 110 * s), 8 * s, fill=(255, 233, 199), outline=BROWN, width=ol)
    d.polygon([(85 * s, 30 * s), (125 * s, -2 * s + 6 * s), (165 * s, 30 * s)], fill=(127, 179, 230), outline=BROWN)
    d.line([(85 * s, 30 * s), (125 * s, 4 * s), (165 * s, 30 * s)], fill=BROWN, width=ol, joint="curve")
    d.ellipse((108 * s, 44 * s, 142 * s, 78 * s), fill=(255, 255, 255), outline=BROWN, width=4 * s)
    d.line([(125 * s, 61 * s), (125 * s, 50 * s)], fill=BROWN, width=3 * s)
    d.line([(125 * s, 61 * s), (134 * s, 61 * s)], fill=BROWN, width=3 * s)
    # main building
    d.rounded_rectangle((12 * s, 95 * s, 238 * s, 222 * s), 14 * s, fill=(255, 233, 199), outline=BROWN, width=ol)
    d.rounded_rectangle((6 * s, 86 * s, 244 * s, 108 * s), 10 * s, fill=(127, 179, 230), outline=BROWN, width=ol)
    for row in range(2):
        for col in range(4):
            if row == 1 and col in (1, 2):
                continue
            x, y = 30 + col * 52, 122 + row * 48
            d.rounded_rectangle((x * s, y * s, (x + 34) * s, (y + 30) * s), 6 * s, fill=(191, 227, 247),
                                outline=BROWN, width=4 * s)
    d.rounded_rectangle((100 * s, 165 * s, 150 * s, 222 * s), 8 * s, fill=(201, 150, 110), outline=BROWN, width=ol)
    return _done(im)


def draw_house(w=230, h=230):
    im = _canvas(w, h)
    d = ImageDraw.Draw(im)
    s, ol = SS, 6 * SS
    d.rounded_rectangle((160 * s, 30 * s, 190 * s, 90 * s), 6 * s, fill=(201, 150, 110), outline=BROWN, width=ol)
    d.rounded_rectangle((30 * s, 105 * s, 200 * s, 222 * s), 14 * s, fill=(255, 227, 227), outline=BROWN, width=ol)
    roof = [(10 * s, 115 * s), (115 * s, 20 * s), (220 * s, 115 * s)]
    d.polygon(roof, fill=(242, 139, 130))
    d.line(roof + [roof[0]], fill=BROWN, width=ol, joint="curve")
    d.rounded_rectangle((52 * s, 135 * s, 98 * s, 178 * s), 6 * s, fill=(191, 227, 247), outline=BROWN, width=4 * s)
    d.line([(75 * s, 135 * s), (75 * s, 178 * s)], fill=BROWN, width=3 * s)
    d.rounded_rectangle((128 * s, 150 * s, 172 * s, 222 * s), 8 * s, fill=(201, 150, 110), outline=BROWN, width=ol)
    d.ellipse((160 * s, 184 * s, 166 * s, 190 * s), fill=BROWN)
    return _done(im)


def bolt(size=70, color=(255, 196, 0)):
    im = _canvas(size, size)
    s = SS * size / 100
    pts = [(55, 0), (20, 55), (45, 55), (30, 100), (80, 38), (54, 38), (70, 0)]
    pts = [(x * s, y * s) for x, y in pts]
    d = ImageDraw.Draw(im)
    d.polygon(pts, fill=color)
    d.line(pts + [pts[0]], fill=BROWN, width=int(5 * SS), joint="curve")
    return _done(im)


def sparkle(size=46, color=(255, 214, 90)):
    im = _canvas(size, size)
    c, r, q = size * SS / 2, size * SS / 2, size * SS * 0.12
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2
        rr = r if i % 2 == 0 else q
        pts.append((c + rr * math.cos(a), c + rr * math.sin(a)))
    ImageDraw.Draw(im).polygon(pts, fill=color)
    return _done(im)


def warm_card(cw, ch):
    """Cream card with a soft shadow, peach border, stitched inner line and a few dots (40 px margin)."""
    card = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((40, 54, 40 + cw, 54 + ch), 64, fill=(60, 40, 20, 110))
    card.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((40, 40, 40 + cw, 40 + ch), 64, fill=CREAM + (255,), outline=(246, 182, 160), width=10)
    x0, y0, x1, y1 = 40 + 26, 40 + 26, 40 + cw - 26, 40 + ch - 26
    for x in range(x0 + 40, x1 - 40, 34):   # stitched line, like a felt board
        d.line([(x, y0), (x + 16, y0)], fill=(246, 205, 160), width=5)
        d.line([(x, y1), (x + 16, y1)], fill=(246, 205, 160), width=5)
    for y in range(y0 + 40, y1 - 40, 34):
        d.line([(x0, y), (x0, y + 16)], fill=(246, 205, 160), width=5)
        d.line([(x1, y), (x1, y + 16)], fill=(246, 205, 160), width=5)
    for (x, y, r, c) in [(120, 120, 9, (255, 214, 90)), (cw - 40, 130, 7, (127, 179, 230)),
                         (110, ch - 40, 7, (142, 209, 181)), (cw - 25, ch - 30, 9, (242, 139, 130))]:
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    return card


def badge(text=None, size=150, color=(255, 201, 77)):
    """Round connector badge: a word ('でも') or, for text '→', a drawn arrow."""
    im = _canvas(size, size)
    d = ImageDraw.Draw(im)
    S = size * SS
    d.ellipse((4 * SS, 4 * SS, S - 4 * SS, S - 4 * SS), fill=color, outline=(255, 255, 255), width=8 * SS)
    if text in ("→", "arrow"):
        u = S / 100
        pts = [(24, 41), (54, 41), (54, 26), (80, 50), (54, 74), (54, 59), (24, 59)]
        d.polygon([(x * u, y * u) for x, y in pts], fill=(255, 255, 255))
        return _done(im)
    im = _done(im)
    t = rtext(text, int(size * 0.36), (255, 255, 255))
    im.alpha_composite(t, ((size - t.width) // 2, (size - t.height) // 2))
    return im


def rich_rtext(text, size, fill=BROWN, hi=(234, 84, 85), max_w=None, weight="ExtraBold", marker=False):
    """One line of rounded text; [marked] parts in the highlight colour. Shrinks to max_w."""
    import re
    while True:
        segs = [(m, i % 2 == 1) for i, m in enumerate(re.split(r"\[|\]", text)) if m]
        f = round_font(size, weight)
        w = sum(f.getlength(t) for t, _ in segs)
        if not max_w or w <= max_w or size <= 30:
            break
        size = int(size * max_w / w) - 1
    asc, desc = f.getmetrics()
    im = Image.new("RGBA", (int(w) + 8, asc + desc + 8), (0, 0, 0, 0))
    d, x = ImageDraw.Draw(im), 4
    if marker:   # yellow highlighter under the marked words, drawn first
        for t, h in segs:
            w_ = f.getlength(t)
            if h:
                d.rounded_rectangle((x - 6, 4 + asc * 0.62, x + w_ + 6, 4 + asc * 1.08), int(asc * 0.2),
                                    fill=(255, 226, 120, 235))
            x += w_
        x = 4
    for t, h in segs:
        d.text((x, 4), t, font=f, fill=hi if h else fill)
        x += f.getlength(t)
    return ink(im, 8)


class TitleVS(V.Layer):
    """'<left label> <left word>  (でも / →)  <right label> <right word>' (+ a question), warm rounded style.
    spec: left/right {label, word, face, fx}, delays [left, right], connector ('でも' or '→'),
    question (null for none), question_at. fx: sparkle (calm, shining) / sweat (tense) / storm (shaking)."""
    CW = 1000

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        self.own_card = True
        L, R = spec["left"], spec["right"]
        self.d = spec.get("delays", [0.0, 1.25])
        self.q_at = spec.get("question_at", 2.5)
        qtext = spec.get("question", "これって何でしょう？")
        self.CH = 770 if qtext else 640
        self.card = warm_card(self.CW, self.CH)
        self.top = V.CONTENT_CY - self.CH / 2
        self.xl, self.xr = V.W / 2 - 245, V.W / 2 + 245
        self.ill = [draw_school() if L.get("place", "school") == "school" else draw_house(),
                    draw_house() if R.get("place", "house") == "house" else draw_school()]
        self.face = [V.emoji(L.get("face", "😊"), 92), V.emoji(R.get("face", "😭"), 92)]
        self.fx = [L.get("fx", "sparkle"), R.get("fx", "storm")]
        self.simple = spec.get("anim") == "simple"   # pop in once, then stay still
        self.anger = V.emoji("💢", 70)
        self.sweat = V.emoji("💦", 64)
        self.bolt = bolt()
        self.spark = sparkle()
        cols = [V.hex2rgb(L.get("color", "#3e88d6")), V.hex2rgb(R.get("color", "#ea5455"))]
        self.lab = [rtext(L["label"], 58, BROWN), rtext(R["label"], 58, BROWN)]
        self.word = [rtext(L["word"], 136, cols[0], stroke=12), rtext(R["word"], 136, cols[1], stroke=12)]
        self.marked = L.get("marker", self.fx[0] == "sparkle")
        # yellow marker behind the good word, like a highlighter on a handout
        mk = Image.new("RGBA", (self.word[0].width + 20, 44), (0, 0, 0, 0))
        ImageDraw.Draw(mk).rounded_rectangle((0, 0, mk.width - 1, 43), 22, fill=(255, 226, 120, 230))
        self.marker = mk
        conn = spec.get("connector", "でも")
        self.conn = badge(conn, color=(255, 170, 90) if conn in ("→", "arrow") else (255, 201, 77))
        self.qpill = None
        if qtext:
            q = rtext(qtext, 62, (255, 255, 255))
            self.qpill = V.rounded((q.width + 90, q.height + 46), (q.height + 46) // 2, (111, 191, 156, 255))
            self.qpill.alpha_composite(q, (45, 23))

    def _side(self, im, i, tl, t, ill_y, lab_y, word_y):
        x, fx = (self.xl, self.xr)[i], self.fx[i]
        shake = math.sin(tl * 38) * 7 * max(0.25, 1 - tl / 1.2) if fx == "storm" else 0
        if fx == "sweat":   # small tense tremble
            shake = math.sin(tl * 60) * 2.5
        if self.simple:
            shake = 0
        V.place(im, self.ill[i], x + shake, ill_y, max(0.01, V.ease_back(tl / 0.45)), rot=shake * 0.5)
        fside = 1 if i == 0 else -1
        V.place(im, self.face[i], x + 105 * fside, ill_y + 70, max(0.01, V.ease_back((tl - 0.15) / 0.4)))
        if fx == "sparkle":
            for j, (dx, dy) in enumerate([(-130, -80), (120, -110), (-120, 60)]):
                tw = 1.0 if self.simple else 0.6 + 0.4 * math.sin(t * 5 + j * 2)
                V.place(im, self.spark, x + dx * fside, ill_y + dy,
                        max(0.01, V.ease_back((tl - 0.3 - j * 0.1) / 0.4)) * tw)
        elif fx == "storm":
            pulse = 1.0 if self.simple else 1 + 0.12 * math.sin(tl * 10)
            V.place(im, self.anger, x + 100, ill_y - 95, max(0.01, V.ease_back((tl - 0.25) / 0.4)) * pulse)
            fl = 1.0 if self.simple or math.sin(tl * 14) > -0.3 else 0.35
            V.place(im, self.bolt, x - 115, ill_y - 90, max(0.01, V.ease_back((tl - 0.3) / 0.4)), rot=-12, alpha=fl)
        elif fx == "sweat":
            for j, (dx, dy) in enumerate([(-125, -85), (118, -100)]):
                drip = 0.0 if self.simple else (tl * 0.9 + j * 0.5) % 1.0
                V.place(im, self.sweat, x + dx, ill_y + dy + drip * 24, max(0.01, V.ease_back((tl - 0.3 - j * 0.15) / 0.4)),
                        alpha=1 - 0.6 * drip)
        V.place(im, self.lab[i], x, lab_y, 1.0, alpha=V.ease_out((tl - 0.1) / 0.3))
        if i == 0 and self.marked:
            pw = V.ease_out((tl - 0.45) / 0.35)
            if pw > 0:
                m = self.marker.crop((0, 0, max(1, int(self.marker.width * pw)), self.marker.height))
                im.paste(m, (int(x - self.marker.width / 2), int(word_y + self.word[0].height / 2 - 34)), m)
        wshake = math.sin(tl * 45) * 6 * max(0.3, 1 - tl / 1.0) if fx == "storm" and not self.simple else 0
        V.place(im, self.word[i], x + wshake, word_y, max(0.01, 0.6 + 0.4 * V.ease_back((tl - 0.2) / 0.4)),
                alpha=V.ease_out((tl - 0.2) / 0.25))

    def frame(self, t, dur):
        im = self.background(t, dur)
        V.paste_center(im, self.card, V.W / 2, V.CONTENT_CY)
        top = self.top
        ill_y, lab_y, word_y = top + 175, top + 357, top + 468
        for i in (0, 1):
            tl = t - self.d[i]
            if tl > 0:
                self._side(im, i, tl, t, ill_y, lab_y, word_y)
        V.place(im, self.conn, V.W / 2, ill_y + 40, max(0.01, V.ease_back((t - self.d[1] + 0.25) / 0.4)))
        tq = t - self.q_at
        if self.qpill is not None and tq > 0:
            V.place(im, self.qpill, V.W / 2, top + self.CH - 100 + (1 - V.ease_out(tq / 0.35)) * 30,
                    max(0.01, 0.8 + 0.2 * V.ease_back(tq / 0.4)), alpha=V.ease_out(tq / 0.25))
        return im


class WarmList(V.Layer):
    """Heading + pastel rows (emoji in a white circle, rounded text, [marked] words in coral), each row
    appearing when it is spoken (spec['delays']). Same card as TitleVS; rows are evenly spaced."""
    CW, ROW_W, ROW_H, GAP, PAD = 1000, 880, 136, 30, 64
    FILLS = [((227, 241, 251), (150, 195, 230)), ((255, 241, 201), (240, 200, 110)), ((226, 245, 234), (140, 205, 170)),
             ((253, 228, 228), (240, 160, 160)), ((238, 230, 250), (185, 165, 225))]

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        self.own_card = True
        items = spec["items"][:5]
        self.delays = spec.get("delays") or [0.3 + i * 0.6 for i in range(len(items))]
        self.head = None
        if spec.get("title"):
            h = rtext(spec["title"], 60, (255, 255, 255))
            self.head = V.rounded((h.width + 90, h.height + 44), (h.height + 44) // 2, (246, 150, 120, 255))
            self.head.alpha_composite(h, (45, 22))
        self.rows = []
        for j, it in enumerate(items):
            fill, edge = self.FILLS[j % len(self.FILLS)]
            row = _canvas(self.ROW_W, self.ROW_H)
            ImageDraw.Draw(row).rounded_rectangle((0, 0, self.ROW_W * SS - 1, self.ROW_H * SS - 1), self.ROW_H * SS // 2,
                                                  fill=fill, outline=edge, width=6 * SS)
            ImageDraw.Draw(row).ellipse((18 * SS, 16 * SS, 122 * SS, 120 * SS), fill=(255, 255, 255), outline=edge,
                                        width=5 * SS)
            row = _done(row)
            if it.get("emoji"):
                e = ink(V.emoji(it["emoji"], 70))
                row.alpha_composite(e, (70 - e.width // 2, self.ROW_H // 2 - e.height // 2))
            txt = rich_rtext(it.get("text", ""), 60, max_w=self.ROW_W - 190)
            row.alpha_composite(txt, (150, self.ROW_H // 2 - txt.height // 2))
            self.rows.append(row)
        head_h = self.head.height + self.GAP + 6 if self.head else 0
        self.CH = self.PAD * 2 + head_h + len(self.rows) * self.ROW_H + (len(self.rows) - 1) * self.GAP
        self.card = warm_card(self.CW, self.CH)
        self.top = V.CONTENT_CY - self.CH / 2
        self.head_y = self.top + self.PAD + (self.head.height / 2 if self.head else 0)
        self.row0 = self.top + self.PAD + head_h + self.ROW_H / 2

    def frame(self, t, dur):
        im = self.background(t, dur)
        V.paste_center(im, self.card, V.W / 2, V.CONTENT_CY)
        if self.head is not None:
            V.place(im, self.head, V.W / 2, self.head_y, max(0.01, V.ease_back(t / 0.4)))
        for j, row in enumerate(self.rows):
            p = (t - self.delays[j]) / 0.4
            if p <= 0:
                continue
            k = 0.9 + 0.1 * V.ease_back(p)
            V.place(im, row, V.W / 2 + (1 - V.ease_out(p)) * 120, self.row0 + j * (self.ROW_H + self.GAP), k,
                    alpha=V.ease_out(p))
        return im


CORAL, GREEN = (234, 84, 85), (111, 191, 156)


def _lines(text, size, max_w, marker=True):
    """Multi-line rounded text at one common size (shrunk so the widest line fits)."""
    lines = [l for l in text.split("\n") if l.strip()]
    f = round_font(size)
    import re
    widest = max(f.getlength(re.sub(r"[\[\]]", "", l)) for l in lines)
    if widest > max_w:
        size = int(size * max_w / widest)
    imgs = [rich_rtext(l, size, marker=marker) for l in lines]
    gap = int(size * 0.18)
    w, h = max(i.width for i in imgs), sum(i.height for i in imgs) + gap * (len(imgs) - 1)
    out, y = Image.new("RGBA", (w, h), (0, 0, 0, 0)), 0
    for im in imgs:
        out.alpha_composite(im, ((w - im.width) // 2, y))
        y += im.height + gap
    return out


def _pill(text, size, color=GREEN):
    t = rtext(text, size, (255, 255, 255))
    p = V.rounded((t.width + 80, t.height + 40), (t.height + 40) // 2, color + (255,))
    p.alpha_composite(t, (40, 20))
    return p


def _emoji_disc(e, size=130):
    d = _canvas(size + 64, size + 64)
    S = (size + 64) * SS
    ImageDraw.Draw(d).ellipse((3 * SS, 3 * SS, S - 3 * SS, S - 3 * SS), fill=(255, 241, 201), outline=(246, 182, 160),
                              width=6 * SS)
    d = _done(d)
    em = ink(V.emoji(e, size))
    d.alpha_composite(em, ((d.width - em.width) // 2, (d.height - em.height) // 2))
    return d


class _WarmStack(V.Layer):
    """Parts stacked with equal gaps on the cream card; card padding is the same on every side."""
    PAD, GAP, MIN_W, MAX_W = 64, 40, 640, 1000

    def _build(self, parts):
        self.own_card = True
        self.parts = parts
        w = max(im.width for _, im in parts)
        self.CW = int(min(self.MAX_W, max(self.MIN_W, w + 2 * self.PAD)))
        self.CH = int(sum(im.height for _, im in parts) + self.GAP * (len(parts) - 1) + 2 * self.PAD)
        self.card = warm_card(self.CW, self.CH)
        self.ys, _ = _stack([im.height for _, im in parts], self.GAP)

    def draw_card(self, im):
        V.paste_center(im, self.card, V.W / 2, V.CONTENT_CY)


class WarmText(_WarmStack):
    """emoji (in a disc) / main text (rounded, [marked] in coral on a yellow marker) / sub (green pill)."""

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        parts = []
        if spec.get("emoji"):
            parts.append(("emo", _emoji_disc(spec["emoji"], spec.get("emoji_size", 120))))
        parts.append(("main", _lines(spec.get("text", ""), spec.get("size", 104), self.MAX_W - 2 * self.PAD - 40)))
        if spec.get("sub"):
            parts.append(("sub", _pill(spec["sub"], spec.get("sub_size", 50))))
        self._build(parts)

    def frame(self, t, dur):
        im = self.background(t, dur)
        self.draw_card(im)
        for n, ((kind, part), y) in enumerate(zip(self.parts, self.ys)):
            p = (t - 0.12 * n) / 0.4
            if p > 0:
                V.place(im, part, V.W / 2, y, 0.8 + 0.2 * V.ease_back(p), alpha=V.ease_out(p))
        return im


class WarmNumber(_WarmStack):
    """label (peach pill) / big coral number that counts up when spoken (spec['delay']) + unit."""

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        self.value, self.delay = spec["value"], spec.get("delay", 0.0)
        self.unit = rtext(spec["unit"], 110, BROWN) if spec.get("unit") else None
        self.cache = {}
        final = self._num(self._fmt(self.value))
        row_w = final.width + (self.unit.width + 16 if self.unit else 0)
        row = Image.new("RGBA", (row_w, final.height), (0, 0, 0, 0))
        self._build([("label", _pill(spec.get("label", ""), 52, (246, 150, 120))), ("num", row)])
        self.row_w, self.num_h = row_w, final.height

    def _fmt(self, v):
        return f"{v:.0f}" if float(self.value).is_integer() else f"{v:.1f}"

    def _num(self, s):
        if s not in self.cache:
            self.cache[s] = rtext(s, 250, CORAL, stroke=10)
        return self.cache[s]

    def frame(self, t, dur):
        im = self.background(t, dur)
        self.draw_card(im)
        (_, label), (_, _) = self.parts
        p = t / 0.4
        V.place(im, label, V.W / 2, self.ys[0], 0.8 + 0.2 * V.ease_back(p), alpha=V.ease_out(p))
        tn = t - self.delay
        y = self.ys[1]
        if tn < 0:
            q = rtext("？", 250, CORAL, stroke=10)
            V.place(im, q, V.W / 2, y, 0.8 + 0.2 * V.ease_back((t - 0.15) / 0.4), alpha=V.ease_out((t - 0.15) / 0.4))
            return im
        v = self.value
        s = self._fmt(v * V.ease_out(tn / 0.8)) if isinstance(v, (int, float)) else str(v)
        n = self._num(s)
        left = V.W / 2 - self.row_w / 2
        bottom = y + self.num_h / 2
        im.paste(n, (int(left + (self._num(self._fmt(v)).width - n.width)), int(bottom - n.height)), n)
        if self.unit is not None:
            a = V.ease_out((tn - 0.6) / 0.3)
            if a > 0:
                V.paste_center(im, self.unit, left + self.row_w - self.unit.width / 2, bottom - self.unit.height / 2,
                               alpha=a)
        return im


LAYERS = {"text": StackText, "number": StackNumber, "title_vs": TitleVS, "warm_list": WarmList,
          "warm_text": WarmText, "warm_number": WarmNumber}

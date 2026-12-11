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


class TitleVS(V.Layer):
    """'<left label> <left word>  でも  <right label> <right word>' + a question, warm rounded style.
    spec: left/right {label, word}, delays [left, right], question, question_at, connector."""
    CW, CH = 1000, 770

    def __init__(self, spec, theme, seed=0):
        super().__init__(spec, theme, seed)
        L, R = spec["left"], spec["right"]
        self.d = spec.get("delays", [0.0, 1.25])
        self.q_at = spec.get("question_at", 2.5)
        cw, ch = self.CW, self.CH
        # card: cream, soft shadow, peach border, stitched inner line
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
        for (x, y, r, c) in [(120, 120, 9, (255, 214, 90)), (960, 130, 7, (127, 179, 230)),
                             (110, 690, 7, (142, 209, 181)), (975, 700, 9, (242, 139, 130))]:
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)
        self.card = card
        self.top = V.CONTENT_CY - ch / 2
        self.xl, self.xr = V.W / 2 - 245, V.W / 2 + 245
        self.school, self.house = draw_school(), draw_house()
        self.happy = V.emoji("😊", 92)
        self.angry = V.emoji("😭", 92)
        self.anger = V.emoji("💢", 70)
        self.bolt = bolt()
        self.spark = sparkle()
        blue, red = (62, 136, 214), (234, 84, 85)
        self.lab = [rtext(L["label"], 58, BROWN), rtext(R["label"], 58, BROWN)]
        self.word = [rtext(L["word"], 136, blue, stroke=12), rtext(R["word"], 136, red, stroke=12)]
        # yellow marker behind the good word, like a highlighter on a handout
        mk = Image.new("RGBA", (self.word[0].width + 20, 44), (0, 0, 0, 0))
        ImageDraw.Draw(mk).rounded_rectangle((0, 0, mk.width - 1, 43), 22, fill=(255, 226, 120, 230))
        self.marker = mk
        conn = spec.get("connector", "でも")
        b = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        ImageDraw.Draw(b).ellipse((4, 4, 146, 146), fill=(255, 201, 77), outline=(255, 255, 255), width=8)
        t = rtext(conn, 54, (255, 255, 255), stroke=0)
        b.alpha_composite(t, ((150 - t.width) // 2, (150 - t.height) // 2))
        self.conn = b
        q = rtext(spec.get("question", "これって何でしょう？"), 62, (255, 255, 255))
        pill = V.rounded((q.width + 90, q.height + 46), (q.height + 46) // 2, (111, 191, 156, 255))
        pill.alpha_composite(q, (45, 23))
        self.qpill = pill

    def frame(self, t, dur):
        im = self.background(t, dur)
        V.paste_center(im, self.card, V.W / 2, V.CONTENT_CY)
        top = self.top
        ill_y, lab_y, word_y = top + 175, top + 357, top + 468
        # left: school, calm and shining
        tl = t - self.d[0]
        k = V.ease_back(tl / 0.45)
        V.place(im, self.school, self.xl, ill_y, max(0.01, k))
        V.place(im, self.happy, self.xl + 105, ill_y + 70, max(0.01, V.ease_back((tl - 0.2) / 0.4)))
        for i, (dx, dy) in enumerate([(-130, -80), (120, -110), (-120, 60)]):
            tw = 0.6 + 0.4 * math.sin(t * 5 + i * 2)
            V.place(im, self.spark, self.xl + dx, ill_y + dy, max(0.01, V.ease_back((tl - 0.3 - i * 0.1) / 0.4)) * tw)
        V.place(im, self.lab[0], self.xl, lab_y, 1.0, alpha=V.ease_out((tl - 0.1) / 0.3))
        pw = V.ease_out((tl - 0.45) / 0.35)
        if pw > 0:
            m = self.marker.crop((0, 0, max(1, int(self.marker.width * pw)), self.marker.height))
            im.paste(m, (int(self.xl - self.marker.width / 2), int(word_y + self.word[0].height / 2 - 34)), m)
        V.place(im, self.word[0], self.xl, word_y, max(0.01, 0.6 + 0.4 * V.ease_back((tl - 0.2) / 0.4)),
                alpha=V.ease_out((tl - 0.2) / 0.25))
        # connector
        V.place(im, self.conn, V.W / 2, ill_y + 40, max(0.01, V.ease_back((t - self.d[1] + 0.25) / 0.4)))
        # right: house, shaking
        tr = t - self.d[1]
        if tr > 0:
            shake = math.sin(tr * 38) * 7 * max(0.25, 1 - tr / 1.2)
            V.place(im, self.house, self.xr + shake, ill_y, max(0.01, V.ease_back(tr / 0.45)), rot=shake * 0.5)
            V.place(im, self.angry, self.xr - 100, ill_y + 72, max(0.01, V.ease_back((tr - 0.15) / 0.4)))
            pulse = 1 + 0.12 * math.sin(tr * 10)
            V.place(im, self.anger, self.xr + 100, ill_y - 95, max(0.01, V.ease_back((tr - 0.25) / 0.4)) * pulse)
            fl = 1.0 if math.sin(tr * 14) > -0.3 else 0.35
            V.place(im, self.bolt, self.xr - 115, ill_y - 90, max(0.01, V.ease_back((tr - 0.3) / 0.4)), rot=-12,
                    alpha=fl)
            V.place(im, self.lab[1], self.xr, lab_y, 1.0, alpha=V.ease_out((tr - 0.1) / 0.3))
            wshake = math.sin(tr * 45) * 6 * max(0.3, 1 - tr / 1.0)
            V.place(im, self.word[1], self.xr + wshake, word_y, max(0.01, 0.6 + 0.4 * V.ease_back((tr - 0.2) / 0.4)),
                    alpha=V.ease_out((tr - 0.2) / 0.25))
        # question
        tq = t - self.q_at
        if tq > 0:
            V.place(im, self.qpill, V.W / 2, top + self.CH - 100 + (1 - V.ease_out(tq / 0.35)) * 30,
                    max(0.01, 0.8 + 0.2 * V.ease_back(tq / 0.4)), alpha=V.ease_out(tq / 0.25))
        return im


LAYERS = {"text": StackText, "number": StackNumber, "title_vs": TitleVS}

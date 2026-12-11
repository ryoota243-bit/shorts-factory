"""Put diagrams on top of a video that is already cut.

The cut, the voice, music and captions are left alone: only graphics are added.
Input: the video + placements.json (where and which diagram). Output:
  graphics/NN_type.mov   transparent QuickTime Animation (or ProRes 4444), full frame, one per diagram
  timeline.xml           FCP7 XML for Premiere Pro (V1 = the video, V2 = diagrams, markers)
  preview.mp4            the diagrams burned in, to check quickly
"""
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

import numpy as np
from PIL import Image, ImageDraw

from . import overlay_layers as OL
from . import visuals as V

DEFAULT_REGION = {"cy": 1260, "max_w": 900, "max_h": 640, "pad": 44, "outline": "accent",
                  "panel": "#141826", "panel_alpha": 0.78, "radius": 44}
FADE_OUT = 0.25  # seconds


# ---------- video info ----------

def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height,r_frame_rate,channels,sample_rate:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    fps = Fraction(v["r_frame_rate"])
    dur = float(j["format"]["duration"])
    return {"w": v["width"], "h": v["height"], "fps": fps, "duration": dur,
            "frames": int(round(dur * fps)),
            "channels": int(a["channels"]) if a else 0, "rate": int(a["sample_rate"]) if a else 48000}


def to_frame(sec, fps):
    return int(round(sec * fps))


# ---------- graphics ----------

class _Flat:
    """Mixin: a plain background colour instead of the gradient, so alpha can be recovered."""
    bg_color = (0, 0, 0)

    def background(self, t, dur):
        return Image.new("RGB", (V.W, V.H), self.bg_color)


def _timed(cls):
    """Layer whose parts appear when they are spoken: spec['delays'] = seconds per part."""
    class Timed(_Flat, cls):
        pass

    if cls is V.ListLayer:
        def frame(self, t, dur):
            im = self.background(t, dur)
            n, gap = len(self.rows), 24
            total = n * self.rh + (n - 1) * gap
            y0 = V.CONTENT_CY - total / 2 + self.rh / 2
            delays = self.spec.get("delays") or [i * 0.6 for i in range(n)]
            for i, row in enumerate(self.rows):
                p = V.ease_out((t - delays[i]) / 0.35)
                if p > 0:
                    V.paste_center(im, row, V.W / 2 + (1 - p) * 300, y0 + i * (self.rh + gap), alpha=p)
            return im
        Timed.frame = frame
    elif cls is V.CompareLayer:
        def frame(self, t, dur):
            im = self.background(t, dur)
            delays = self.spec.get("delays") or [0, 0.25]
            for i, card in enumerate(self.cols):
                k = V.ease_back((t - delays[i]) / 0.45)
                x = V.W / 2 + (-1 if i == 0 else 1) * 245
                V.paste_center(im, V.scaled(card, max(0.01, k)), x, V.CONTENT_CY)
            if self.vs is not None:
                k = V.ease_back((t - delays[-1] - 0.2) / 0.4)
                V.paste_center(im, V.scaled(self.vs, max(0.01, k)), V.W / 2, V.CONTENT_CY - self.CH / 2 + 210)
            return im
        Timed.frame = frame
    return Timed


def make_layer(visual, theme, seed):
    cls = OL.LAYERS.get(visual["type"]) or V.LAYERS[visual["type"]]
    layer = _timed(cls)(visual, theme, seed)
    if visual["type"] == "number":
        layer.delay = visual.get("delay", 0.0)
    return layer


def rgba_frame(layer, t, dur):
    """Exact RGBA of the layer: draw it on black and on white, the difference is the alpha."""
    layer.bg_color = (0, 0, 0)
    b = np.asarray(layer.frame(t, dur).convert("RGB"), np.float32)
    layer.bg_color = (255, 255, 255)
    w = np.asarray(layer.frame(t, dur).convert("RGB"), np.float32)
    a = np.clip(1 - (w - b).mean(axis=2) / 255, 0, 1)
    rgb = np.where(a[..., None] > 1e-3, b / np.maximum(a[..., None], 1e-3), 0)
    return np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8)


CODECS = {  # both keep transparency and open in Premiere Pro
    "animation": ["-c:v", "qtrle", "-pix_fmt", "argb"],  # lossless, small when most of the frame is empty
    "prores4444": ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"],
}


def render_graphic(item, theme, region, fps, size, out_path, seed=0, codec="animation"):
    """One diagram -> transparent full-frame .mov (QuickTime Animation or ProRes 4444). Returns its length in frames."""
    reg = {**DEFAULT_REGION, **(region or {}), **(item.get("region") or {})}
    vw, vh = size
    n = to_frame(item["end"], fps) - to_frame(item["start"], fps)
    dur = n / float(fps)
    layer = make_layer(item["visual"], theme, seed)
    if getattr(layer, "own_card", False):  # the design draws its own card: no panel, no border
        reg.update(pad=0, panel_alpha=0, outline=None)

    # where the drawing is: union of alpha over a few moments (parts arrive at different times)
    box = getattr(layer, "box", None)  # measured layouts know their own area
    for t in ([] if box else np.linspace(0, dur, 8)):
        bb = Image.fromarray(rgba_frame(layer, t, dur)[..., 3]).point(lambda v: 255 if v > 8 else 0).getbbox()
        if bb:
            box = bb if box is None else (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3]))
    if box is None:
        raise ValueError(f"diagram draws nothing: {item}")
    pad = reg["pad"]
    cw, ch = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    k = min(1.0, reg["max_w"] * vw / 1080 / cw, reg["max_h"] * vh / 1920 / ch)
    pw, ph = int(cw * k), int(ch * k)
    px, py = int(vw / 2 - pw / 2), int(reg["cy"] * vh / 1920 - ph / 2)
    panel = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    col = V.hex2rgb(reg["panel"])
    ImageDraw.Draw(panel).rounded_rectangle((0, 0, cw - 1, ch - 1), reg["radius"],
                                            fill=col + (int(255 * reg["panel_alpha"]),))
    if reg.get("outline"):
        oc = V.hex2rgb(theme.get("accent", "#ffd600") if reg["outline"] == "accent" else reg["outline"])
        ImageDraw.Draw(panel).rounded_rectangle((0, 0, cw - 1, ch - 1), reg["radius"], outline=oc + (255,), width=6)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{vw}x{vh}",
           "-r", str(fps), "-i", "-", *CODECS[codec], str(out_path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        t = i / float(fps)
        fr = Image.fromarray(rgba_frame(layer, t, dur)).crop((box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad))
        card = panel.copy()
        card.alpha_composite(fr)
        if k != 1.0:
            card = card.resize((pw, ph), Image.LANCZOS)
        # the panel pops in with the first 0.25 s and fades out over the last FADE_OUT s
        a_in = V.ease_out(t / 0.25)
        a_out = V.clamp((dur - t) / FADE_OUT)
        alpha = min(a_in, a_out)
        s = 0.92 + 0.08 * V.ease_back(t / 0.3)
        if alpha < 1:
            card.putalpha(card.getchannel("A").point(lambda v: int(v * alpha)))
        canvas = Image.new("RGBA", (vw, vh), (0, 0, 0, 0))
        if s < 0.999:
            sc = card.resize((max(1, int(pw * s)), max(1, int(ph * s))), Image.BILINEAR)
            canvas.alpha_composite(sc, (px + (pw - sc.width) // 2, py + (ph - sc.height) // 2))
        else:
            canvas.alpha_composite(card, (px, py))
        p.stdin.write(canvas.tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg failed for {out_path}")
    return n


# ---------- Premiere timeline (FCP7 XML) ----------

def _rate(fps):
    ntsc = fps.denominator == 1001
    return f"<rate><timebase>{round(fps)}</timebase><ntsc>{'TRUE' if ntsc else 'FALSE'}</ntsc></rate>"


def _pathurl(rel, media_root):
    if media_root:
        p = (media_root.rstrip("/\\") + "/" + rel).replace("\\", "/")
        if not p.startswith("/"):
            p = "/" + p  # Windows: file://localhost/C:/...
        return "file://localhost" + quote(p, safe="/:")
    return quote(rel, safe="/")


def _file(fid, name, rel, frames, fps, w, h, media_root, audio=None):
    a = ""
    if audio:
        a = (f"<audio><samplecharacteristics><depth>16</depth><samplerate>{audio['rate']}</samplerate>"
             f"</samplecharacteristics><channelcount>{audio['channels']}</channelcount></audio>")
    return (f'<file id="{fid}"><name>{escape(name)}</name><pathurl>{_pathurl(rel, media_root)}</pathurl>'
            f"{_rate(fps)}<duration>{frames}</duration><media><video><samplecharacteristics>{_rate(fps)}"
            f"<width>{w}</width><height>{h}</height></samplecharacteristics></video>{a}</media></file>")


def build_xml(name, video_rel, info, items, media_root=None):
    fps, W_, H_, N = info["fps"], info["w"], info["h"], info["frames"]
    r = _rate(fps)
    src = _file("file-src", Path(video_rel).name, video_rel, N, fps, W_, H_, media_root,
                audio=info if info["channels"] else None)

    def clip(cid, nm, start, end, inp, file_xml, extra=""):
        return (f'<clipitem id="{cid}"><name>{escape(nm)}</name><enabled>TRUE</enabled><duration>{end - start}</duration>'
                f"{r}<start>{start}</start><end>{end}</end><in>{inp}</in><out>{inp + end - start}</out>"
                f"{file_xml}{extra}</clipitem>")

    v1 = clip("clip-v1", Path(video_rel).name, 0, N, 0, src)
    v2 = []
    for i, it in enumerate(items):
        s, e = it["frame_start"], it["frame_end"]
        f = _file(f"file-g{i}", Path(it["file"]).name, it["file"], e - s, fps, W_, H_, media_root)
        v2.append(clip(f"clip-g{i}", f"{i + 1:02d} {it['visual']['type']}", s, e, 0, f))
    audio_tracks = ""
    if info["channels"]:
        tracks = []
        for ch in range(1, min(info["channels"], 2) + 1):
            link = (f"<sourcetrack><mediatype>audio</mediatype><trackindex>{ch}</trackindex></sourcetrack>")
            ref = '<file id="file-src"/>'
            tracks.append(f"<track>{clip(f'clip-a{ch}', Path(video_rel).name, 0, N, 0, ref, link)}</track>")
        audio_tracks = (f"<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics>"
                        f"<depth>16</depth><samplerate>{info['rate']}</samplerate></samplecharacteristics></format>"
                        f"{''.join(tracks)}</audio>")
    markers = "".join(
        f"<marker><name>{i + 1:02d} {escape(it['visual']['type'])}</name><comment>{escape(it.get('say', ''))}</comment>"
        f"<in>{it['frame_start']}</in><out>-1</out></marker>" for i, it in enumerate(items))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">'
            f'<sequence id="seq-1"><name>{escape(name)}</name><duration>{N}</duration>{r}'
            f"<timecode>{r}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>"
            f"<media><video><format><samplecharacteristics>{r}<width>{W_}</width><height>{H_}</height>"
            f"<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>"
            f"<track>{v1}</track><track>{''.join(v2)}</track></video>{audio_tracks}</media>"
            f"{markers}</sequence></xmeml>\n")


TICKS_PER_SECOND = 254016000000  # Premiere Pro's time unit


def write_premiere_items(out_dir, name, info, items):
    """premiere_items.json: what the Premiere panel (premiere_plugin/) places, with exact times in ticks."""
    fps = info["fps"]
    tick = lambda f: str(f * TICKS_PER_SECOND * fps.denominator // fps.numerator)  # exact for 23.976/29.97/30/...
    data = {"name": name, "fps": float(fps), "items": [
        {"file": it["file"], "name": f"{i + 1:02d} {it['visual']['type']}", "say": it.get("say", ""),
         "start_ticks": tick(it["frame_start"]), "end_ticks": tick(it["frame_end"]),
         "start": it["frame_start"] / float(fps), "end": it["frame_end"] / float(fps)}
        for i, it in enumerate(items)]}
    (out_dir / "premiere_items.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- preview ----------

def preview(video, items, out_dir, out_path, height=1280):
    """Burn the diagrams in (smaller size, for checking only)."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(video)]
    for it in items:
        cmd += ["-itsoffset", f"{it['start']:.4f}", "-i", str(out_dir / it["file"])]
    chain, last = [], "[0:v]"
    for i, it in enumerate(items, 1):
        chain.append(f"{last}[{i}:v]overlay=eof_action=pass[v{i}]")
        last = f"[v{i}]"
    chain.append(f"{last}scale=-2:{height}[out]")
    cmd += ["-filter_complex", ";".join(chain), "-map", "[out]", "-map", "0:a?", "-c:v", "libx264",
            "-crf", "23", "-preset", "veryfast", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_path)]
    subprocess.run(cmd, check=True)


# ---------- all of it ----------

def run(video, placements, out_dir, media_root=None, make_preview=True, only=None):
    """only: diagram numbers (1-based) to re-render; the others are reused if already there."""
    video, out_dir = Path(video), Path(out_dir)
    info = probe(video)
    plan = json.loads(Path(placements).read_text(encoding="utf-8"))
    theme = {"bg": ["#000000", "#000000"], "accent": "#ffd600", **plan.get("theme", {})}
    items = sorted(plan["items"], key=lambda x: x["start"])
    for a, b in zip(items, items[1:]):
        if a["end"] > b["start"]:
            raise ValueError(f"diagrams overlap: {a['start']}-{a['end']} and {b['start']}-{b['end']}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for i, it in enumerate(items):
        it["end"] = min(it["end"], info["duration"])
        it["frame_start"] = to_frame(it["start"], info["fps"])
        it["file"] = f"graphics/{i + 1:02d}_{it['visual']['type']}.mov"
        n = to_frame(it["end"], info["fps"]) - it["frame_start"]
        if only and (i + 1) not in only and (out_dir / it["file"]).exists():
            it["frame_end"] = it["frame_start"] + n
            continue
        n = render_graphic(it, theme, plan.get("region"), info["fps"], (info["w"], info["h"]),
                           out_dir / it["file"], seed=i, codec=plan.get("codec", "animation"))
        it["frame_end"] = it["frame_start"] + n
        print(f"  {i + 1:02d} {it['start']:7.2f}-{it['end']:7.2f}s {it['visual']['type']:<12} {it.get('say', '')[:30]}")
    video_rel = plan.get("video_name") or video.name
    (out_dir / "timeline.xml").write_text(build_xml(plan.get("name", video.stem), video_rel, info, items, media_root),
                                          encoding="utf-8")
    (out_dir / "placements.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    write_premiere_items(out_dir, plan.get("name", video.stem), info, items)
    if make_preview:
        preview(video, items, out_dir, out_dir / "preview.mp4")
    return info, items

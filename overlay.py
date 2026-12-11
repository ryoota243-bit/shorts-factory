"""Add diagrams to a video that is already cut, for editing in Premiere Pro.

  python overlay.py 動画.mp4 placements.json [-o 出力フォルダ] [--media-root パス] [--no-preview] [--only 2,5]

placements.json says where and which diagram (see README「カット済み動画に図解を入れる」).
Output: graphics/*.mov (transparent), timeline.xml (Premiere), preview.mp4, placements.json.
"""
import argparse
from pathlib import Path

from factory import overlay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("placements")
    ap.add_argument("-o", "--out", help="output folder (default: output/<video name>_overlay)")
    ap.add_argument("--media-root", help="folder the output will be in on the editing PC, "
                                         "e.g. C:/Users/me/Videos/clip_overlay (default: relative paths)")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--only", help="re-render only these diagrams, e.g. 2,5 (the others are reused)")
    a = ap.parse_args()
    out = Path(a.out or Path("output") / f"{Path(a.video).stem}_overlay")
    info, items = overlay.run(a.video, a.placements, out, a.media_root, not a.no_preview,
                              {int(x) for x in a.only.split(",")} if a.only else None)
    print(f"{len(items)} diagrams, {info['w']}x{info['h']} {float(info['fps']):.3f}fps -> {out}")


if __name__ == "__main__":
    main()

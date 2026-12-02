"""Look of the scene images: "standard" (stock photos + realistic AI images, the original setup) or
"3d_anime" (every picture is an AI image in a stylized 3D-animation look, with the same original
mascot character in each scene).

config.json -> "visual_style" (the VISUAL_STYLE environment variable overrides "mode"):
  mode:          "standard" | "3d_anime"
  character:     English description of the mascot (an original character)
  character_ref: reference image of the mascot. Made once by Gemini when missing and kept in the
                 repository, so every video shows the same character. Replace it with your own
                 picture to change the character.
  style_prompt:  English description of the 3D look
"""
import functools
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = {
    "mode": "standard",
    "character": ("a small, chubby, mint-green baby dragon mascot with big round sparkly eyes, tiny soft wings, "
                  "a short round tail and a yellow explorer scarf"),
    "character_ref": "assets/characters/mascot_3d.png",
    "style_prompt": ("Stylized 3D cartoon render in the style of a high-quality animated feature film: "
                     "soft global illumination, rounded simple shapes, clean materials, miniature diorama feel, "
                     "warm saturated colors, shallow depth of field"),
}

# Added to the script prompt in 3d_anime mode
SCRIPT_GUIDE = """
# 今回の映像スタイル：3D アニメ風
- 写真の代わりに、すべて AI が描く 3D アニメ風の画像を使う。photo ではなく ai を使い、ai と図解系で構成する
  （ai を全体の5〜6割、図解系 number/compare/list/pie を2つ以上）。
- ai の場面には毎回、同じマスコットキャラクター（小さなドラゴン。名前は出さない）が登場し、ナレーションの内容を
  体で表す（例: 地面の断面図の中でシェルターに入る、巨大な心臓の模型の前で驚く、ミニチュアの街を見下ろす）。
- ai_prompt は英語で、場面・キャラクターの動作・カメラの向き（断面図、俯瞰、ミニチュア風、アップなど）を具体的に書く。
  写実的な写真風にはしない。画風の指定・キャラクターの見た目の説明・「文字を入れない」は自動で付け足すので書かない。
- 1場面に描くものは1つの状況にしぼり、キャラクターは1体だけにする。実在の人物・ロゴ・文字は描かない。
- thumb_prompt にもマスコットを主役として大きく入れる。
"""


def _file_cfg():
    try:
        return json.loads((ROOT / "config.json").read_text(encoding="utf-8")).get("visual_style", {})
    except Exception:
        return {}


def settings(cfg=None):
    s = {**DEFAULTS, **((cfg or {}).get("visual_style") or _file_cfg())}
    env = (os.environ.get("VISUAL_STYLE") or "").strip().lower()
    if env:
        s["mode"] = env
    return s


def is_3d(cfg=None):
    return settings(cfg)["mode"] == "3d_anime"


def script_guide(cfg=None):
    return SCRIPT_GUIDE if is_3d(cfg) else ""


def reference(cfg=None):
    """Path of the mascot reference image, made with Gemini the first time. None if unavailable."""
    s = settings(cfg)
    path = ROOT / s["character_ref"]
    if path.exists():
        return path
    return _make_reference(str(path), s["character"], s["style_prompt"])


@functools.lru_cache(None)
def _make_reference(path, character, style_prompt):
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    from . import gemini
    prompt = (f"{style_prompt}. Character reference sheet of an original mascot: {character}. "
              "One full-body front view, standing, friendly pose, centered, plain light-gray background, "
              "even lighting. No text, letters, logos or watermarks.")
    try:
        data = gemini.generate_image(prompt, aspect="1:1")
    except Exception as e:
        print(f"  [style] could not make the character reference: {e}")
        return None
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    print(f"  [style] character reference saved: {p.relative_to(ROOT)}")
    return p


def scene_prompt(prompt, cfg=None):
    """(full prompt, reference image path or None, cache tag) for an AI scene image."""
    s = settings(cfg)
    ref = reference(cfg)
    who = ("The main character is the mascot shown in the reference image: keep exactly the same design, "
           "colors and proportions." if ref else f"The main character is {s['character']}.")
    full = f"{s['style_prompt']}. {who} Scene: {prompt}"
    tag = "3d|" + (hashlib.sha1(ref.read_bytes()).hexdigest()[:12] if ref else s["character"])
    return full, ref, tag

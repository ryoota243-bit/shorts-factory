"""Ask Claude (or Gemini with ai_backend "gemini") whether an image fits the scene before it goes
into the video."""
import base64
import json
import io
import subprocess

from PIL import Image
from pydantic import BaseModel

from . import llm

MODEL = "claude-opus-5-5"


class Verdict(BaseModel):
    ok: bool
    reason: str


PROMPT = """日本語の雑学ショート動画の1場面に、この画像を背景として使う予定です。
動画のテーマ: {topic}
ナレーション: {narration}
画像に求める内容: {want}

視聴者に誤解を与えないかを判定してください。次のどれかに当たれば ok=false:
- ナレーションで話している具体的な物・場所・生き物と、明らかに別のものが写っている
  （例: 国際宇宙ステーションの話なのにソユーズ宇宙船、フランス領ギアナの話なのにイグアスの滝、
   ボールペンの話なのに万年筆）
- 場面と無関係で、何の画像か分からない
- ナレーションが特定の部分・特徴（例: 表面のつぶつぶ、断面、模様、大きさの比較）を指しているのに、
  それが画像で見えない（例: イチゴのつぶつぶの話なのに、イチゴタルトを上から撮った写真）
- 日本の事柄の話なのに、外国の通貨（紙幣・硬貨）・外国語の看板や文字・外国の国旗や建物など、
  別の国のものだと分かる要素が写っている（例: 日本の紙幣の話なのに米ドル札）
- 実在の紙幣・硬貨の図柄がはっきり写っている（どの国のものでも、誤解や複製の懸念があるため）
- 実在の有名人の顔、または実在の人物が主役として写り顔が判別できる写真（特定の職業の本人など）、
  目立つ文字・ロゴ・透かし、不快・不適切な内容
雰囲気が合っていて誤解を招かない一般的な画像なら ok=true。reason は短く日本語で。"""


def _thumb(path):
    p = str(path)
    if p.lower().endswith((".mp4", ".mov", ".webm")):
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", "1", "-i", p, "-frames:v", "1",
                              "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
        img = Image.open(io.BytesIO(raw))
    else:
        img = Image.open(p)
    img = img.convert("RGB")
    img.thumbnail((640, 640))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return base64.standard_b64encode(buf.getvalue()).decode()


def _cache_file():
    from pathlib import Path
    return Path(__file__).resolve().parent.parent / "cache" / "verdicts.json"


def _load():
    try:
        return json.loads(_cache_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


STYLE_NOTE = """
この動画は 3D アニメ風の画風で、毎場面に同じマスコットキャラクター（小さなドラゴン）が登場します。
実写でないこと・キャラクターが写っていることは問題にしません。描かれている物や状況がナレーションと合っているかで判定してください。"""


def check(path, narration, want, topic=""):
    """Return (ok, reason). Without an API key every image passes. Verdicts are cached per
    (image bytes, narration, topic) so re-renders do not pay for the same check twice."""
    if not llm.available() or not narration:
        return True, ""
    import hashlib
    from pathlib import Path
    # the backend is part of the key only for Gemini, so the Claude verdicts already cached stay valid
    from . import style
    tag = ("|gemini" if llm.backend() == "gemini" else "") + ("|3d" if style.is_3d() else "")
    key = hashlib.sha1(Path(path).read_bytes() + f"|{narration}|{want}|{topic}|{PROMPT}{tag}".encode()).hexdigest()
    cache = _load()
    if key in cache:
        return tuple(cache[key])
    ok, why = _check(path, narration, want, topic)
    cache[key] = [ok, why]
    _cache_file().parent.mkdir(exist_ok=True)
    _cache_file().write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return ok, why


def _check(path, narration, want, topic):
    from . import style
    text = PROMPT.format(narration=narration, want=want, topic=topic or "（不明）") + (STYLE_NOTE if style.is_3d() else "")
    if llm.backend() == "gemini":
        from . import gemini
        v = gemini.ask_json([{"inline_data": {"mime_type": "image/jpeg", "data": _thumb(path)}}, {"text": text}],
                            Verdict, task="verify")
        return v.ok, v.reason
    import anthropic
    res = anthropic.Anthropic().messages.parse(
        model=llm.model("verify"), max_tokens=2000, output_format=Verdict, output_config={"effort": "low"},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _thumb(path)}},
            {"type": "text", "text": text}]}])
    llm.record("verify", res)
    v = res.parsed_output
    if v is None:
        return True, ""
    return v.ok, v.reason

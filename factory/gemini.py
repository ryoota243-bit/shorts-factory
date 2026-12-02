"""Gemini API (REST): script writing with Google Search grounding, image generation, and
(with ai_backend "gemini") fact-check / reading / QA / image checks.

Model names change often, so "auto" picks the newest available model of each kind.
Override with config.json -> gemini.text_model / gemini.image_model / gemini.check_model.
check_model ("auto" = newest "pro") is used for the fact-check; if it is unavailable or out of
quota, the text model is used instead.
"""
import base64
import functools
import json
import os
import re
import urllib.error
import urllib.request

from pydantic import ValidationError

BASE = "https://generativelanguage.googleapis.com/v1beta"
DISABLED = {}  # model -> reason, set after a quota error so one run does not keep hitting it
CONFIG = {"text_model": "auto", "image_model": "auto", "check_model": "auto"}


def configure(cfg):
    CONFIG.update(cfg.get("gemini", {}))


def _req(path, body=None, timeout=300):
    req = urllib.request.Request(
        f"{BASE}/{path}", data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            msg = json.loads(raw)["error"]["message"]
        except Exception:
            msg = raw[:1500]
        err = RuntimeError(f"Gemini API {e.code}: {msg}")
        err.quota = e.code == 429 and "quota" in msg.lower()
        raise err from None


@functools.lru_cache(None)
def _models():
    out, tok = [], ""
    while True:
        r = _req("models?pageSize=1000" + (f"&pageToken={tok}" if tok else ""))
        out += r.get("models", [])
        tok = r.get("nextPageToken")
        if not tok:
            return out


def _version(name):
    m = re.match(r"gemini-(\d+(?:\.\d+)?)", name)
    return float(m.group(1)) if m else 0.0


@functools.lru_cache(None)
def pick(kind):
    """Newest 'flash' text model, newest 'pro' text model (kind "check"), or newest 'flash'
    image-generation model."""
    want = CONFIG.get(f"{kind}_model", "auto")
    if want != "auto":
        return want
    skip = ("tts", "live", "audio", "embedding", "lite", "thinking", "computer", "robotics", "exp", "learnlm")
    cands = []
    for m in _models():
        n = m["name"].split("/")[-1]
        if not n.startswith("gemini-") or "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if any(s in n for s in skip):
            continue
        if kind == "image" and "image" not in n:
            continue
        if kind == "text" and ("image" in n or "flash" not in n):
            continue
        if kind == "check" and ("image" in n or "pro" not in n):
            continue
        # images: prefer the cheaper "flash" image models over "pro"
        cheap = "flash" in n if kind == "image" else True
        cands.append(((cheap, _version(n), "preview" not in n, -len(n)), n))
    if not cands:
        raise RuntimeError(f"no Gemini {kind} model available")
    name = max(cands)[1]
    print(f"  [gemini] {kind} model: {name}")
    return name


def _generate(model, body, timeout=300, task=None):
    if model in DISABLED:
        raise RuntimeError(f"Gemini {model} skipped for this run: {DISABLED[model]}")
    try:
        res = _req(f"models/{model}:generateContent", body, timeout)
    except RuntimeError as e:
        if getattr(e, "quota", False):
            DISABLED[model] = f"quota exceeded ({str(e)[:200]})"
        raise
    if task:
        from . import llm
        llm.record_gemini(task, model, res)
    return res


def _text(res):
    cands = res.get("candidates") or []
    if not cands:
        raise RuntimeError(f"Gemini returned no answer: {res.get('promptFeedback', '')}")
    return "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", [])
                   if not p.get("thought"))


def check_model():
    """Model for the fact-check: check_model (default newest "pro"), else the text model."""
    try:
        m = pick("check")
        if m not in DISABLED:
            return m
    except Exception as e:
        print(f"  [gemini] no check model ({e}); using the text model")
    return pick("text")


def research(prompt, model=None, task="write"):
    """Answer a prompt with Google Search grounding; the pages used are appended to the text.
    If the model is out of quota, the text model is tried instead."""
    model = model or pick("text")
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    try:
        res = _generate(model, body, task=task)
    except RuntimeError as e:
        if model == pick("text"):
            raise
        print(f"  [gemini] {model} failed ({str(e)[:120]}); retrying with {pick('text')}")
        res = _generate(pick("text"), body, task=task)
    draft = _text(res)
    chunks = res["candidates"][0].get("groundingMetadata", {}).get("groundingChunks", [])
    refs = [f"- {c['web'].get('title', '')} {c['web']['uri']}" for c in chunks if c.get("web")]
    if refs:
        draft += "\n\n# 検索で参照したページ\n" + "\n".join(refs)
    return draft


def ask_json(parts, schema_cls, model=None, task=None, tries=3):
    """Structured answer: parts are Gemini content parts ({"text"} or {"inline_data"}).
    The JSON schema is given in the prompt and the answer is validated (and retried) with pydantic."""
    model = model or pick("text")
    schema = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False)
    tail = "\n\nすべての項目を必ず含めた JSON オブジェクト1つだけを出力してください。\n# JSON Schema\n" + schema
    contents = [{"role": "user", "parts": list(parts) + [{"text": tail}]}]
    for _ in range(tries):
        res = _generate(model, {"contents": contents,
                                "generationConfig": {"responseMimeType": "application/json"}}, task=task)
        out = _text(res)
        try:
            return schema_cls.model_validate_json(out)
        except ValidationError as e:
            contents += [{"role": "model", "parts": [{"text": out}]},
                         {"role": "user", "parts": [{"text": f"スキーマに合いません。修正して JSON 全体を出し直してください:\n{e}"}]}]
    raise RuntimeError("Gemini did not return valid JSON")


def write_script(prompt, format_prompt, schema_cls):
    # 1) research + draft with Google Search grounding, 2) convert to JSON matching the schema
    draft = research(prompt, task="write")
    return ask_json([{"text": format_prompt.format(draft=draft)}], schema_cls, task="convert")


def generate_image(prompt, aspect="9:16", refs=()):
    """refs: reference image paths (e.g. the mascot) shown to the model before the prompt."""
    parts = []
    for r in refs:
        r = str(r)
        mime = "image/png" if r.lower().endswith(".png") else "image/jpeg"
        with open(r, "rb") as f:
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(f.read()).decode()}})
    body = {"contents": [{"parts": parts + [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    res = _generate(pick("image"), body, timeout=180, task="image")
    for p in res["candidates"][0]["content"]["parts"]:
        if "inlineData" in p:
            return base64.b64decode(p["inlineData"]["data"])
    raise RuntimeError("no image in Gemini response")

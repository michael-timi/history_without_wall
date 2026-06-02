#!/usr/bin/env python3
"""
make_history_video.py — full History Without Walls episode assembler.

Pipeline:
  1. Parse scripts/NN_topic.md → ordered narration + VISUAL anchor cues
  2. ElevenLabs Daniel → out/NN_topic/narration.mp3 + alignment.json
  3. Sidecar captions → out/NN_topic/captions.srt
  4. Gemini Flash Lite → scenes.json (~100 scenes; cues honoured verbatim, 4 hero beats flagged)
  5. Flux 1.1 Pro → stills/scene_NNN.png
  6. Veo 3.1 (image-to-video) → hero/scene_NNN.mp4 (only for hero scenes)
  7. ffmpeg → NN_topic.mp4 (1920×1080 H.264 + AAC, +faststart)

Usage:
  python3 make_history_video.py scripts/01_carthage.md
  python3 make_history_video.py scripts/01_carthage.md --gate narration
  python3 make_history_video.py scripts/01_carthage.md --gate stills_preview
  python3 make_history_video.py scripts/01_carthage.md --skip-veo
  python3 make_history_video.py scripts/01_carthage.md --use-flux-schnell
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

ROOT = pathlib.Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env.local"

ASPECT = os.environ.get("ASPECT", "16:9")
RES_W, RES_H = (1080, 1920) if ASPECT == "9:16" else (1920, 1080)

FLUX_PRO_MODEL = "fal-ai/flux-pro/v1.1"
FLUX_SCHNELL_MODEL = "fal-ai/flux/schnell"
VEO_MODEL = os.environ.get("VEO_MODEL", "veo-3.1-fast-generate-preview")
VEO_CLIP_SECONDS = int(os.environ.get("VEO_CLIP_SECONDS", "6"))
VEO_POLL_INTERVAL = 12

TARGET_SCENE_COUNT = int(os.environ.get("TARGET_SCENE_COUNT", "100"))
HERO_KEYWORDS = [
    "burning Mediterranean port",
    "panoramic shot of the Alps",
    "aerial reconstruction of the Battle of Cannae",
    "library on fire",
]

STYLE_STING = (
    "cinematic 35mm photograph, oil-painting realism, golden hour, "
    "volumetric haze, soft rim light, muted oxblood-and-cream palette, "
    "deep negative space, atmospheric perspective, painterly brushwork, "
    "no text, no watermark, no people facing camera"
)
NEGATIVE_PROMPT = (
    "no modern objects, no cars, no plastic, no neon, no text, no logos, "
    "no watermarks, no extra fingers, no warped architecture, no smiling people"
)


@dataclass
class ScriptChunk:
    kind: str  # "narration" | "visual"
    text: str
    section: str = ""


@dataclass
class Scene:
    index: int
    start_s: float
    end_s: float
    prompt: str
    ken_burns: str = "zoom_in"
    is_hero: bool = False
    source: str = "anchor"  # "anchor" (from VISUAL cue) | "fill" (Gemini-generated)


def step(label: str) -> None:
    print(f"\n=== {label} ===")


def ssl_context() -> ssl.SSLContext:
    try:
        import certifi  # type: ignore
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def load_env() -> None:
    if not ENV_PATH.exists():
        raise SystemExit(f"FATAL: missing {ENV_PATH}")
    for raw in ENV_PATH.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split("#", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"FATAL: {name} is not set in {ENV_PATH}")
    return value


def redact_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    redacted = [(k, "REDACTED" if k.lower() == "key" else v) for k, v in pairs]
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(redacted), parsed.fragment)
    )


def http_request(
    url: str,
    *,
    method: str = "GET",
    body: Optional[dict] = None,
    headers: Optional[dict] = None,
    timeout: int = 300,
) -> bytes:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"HTTP {exc.code} from {redact_url(url)}: {detail}") from exc


def request_json(url: str, *, body: Optional[dict] = None, headers: Optional[dict] = None, timeout: int = 300) -> dict:
    raw = http_request(
        url,
        method="POST" if body is not None else "GET",
        body=body,
        headers=headers,
        timeout=timeout,
    )
    return json.loads(raw.decode("utf-8"))


def parse_script(path: pathlib.Path) -> list[ScriptChunk]:
    """
    Walk the markdown and return ordered narration + visual chunks.
    Skips frontmatter metadata, Sources, Chapter markers, and Production notes.
    """
    text = path.read_text()
    skip_sections = {"sources", "chapter markers", "production notes"}
    chunks: list[ScriptChunk] = []
    current_section = "Cold open"
    in_skip = False
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        if not paragraph:
            return
        joined = " ".join(paragraph).strip()
        paragraph.clear()
        if not joined or in_skip:
            return
        if joined.startswith("**") or joined.startswith(">"):
            return
        chunks.append(ScriptChunk(kind="narration", text=joined, section=current_section))

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()

        if stripped.startswith("## "):
            flush_paragraph()
            heading = stripped[3:].strip().lower()
            in_skip = any(heading.startswith(s) for s in skip_sections)
            current_section = stripped[3:].split("—")[0].strip()
            continue
        if stripped.startswith("# "):
            flush_paragraph()
            continue
        if stripped.startswith("---"):
            flush_paragraph()
            continue
        if in_skip:
            continue
        if stripped.startswith("**"):
            flush_paragraph()
            continue

        match = re.match(r"^>\s*\[VISUAL:\s*(.+)\]\s*$", stripped)
        if match:
            flush_paragraph()
            visual_prompt = match.group(1).strip()
            chunks.append(ScriptChunk(kind="visual", text=visual_prompt, section=current_section))
            continue

        if stripped == "":
            flush_paragraph()
            continue

        paragraph.append(stripped)

    flush_paragraph()
    return [c for c in chunks if c.text]


def script_to_narration(chunks: list[ScriptChunk]) -> str:
    return "\n\n".join(c.text for c in chunks if c.kind == "narration")


def episode_slug(script_path: pathlib.Path) -> str:
    return script_path.stem


def ensure_dir(p: pathlib.Path) -> pathlib.Path:
    p.mkdir(parents=True, exist_ok=True)
    return p


def ffprobe_duration(path: pathlib.Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    )
    return float(out.strip())


# ---------- ElevenLabs ----------

ELEVENLABS_MAX_CHARS = 9000  # API limit is 10k; leave headroom


def chunk_narration(text: str, max_chars: int = ELEVENLABS_MAX_CHARS) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for para in paragraphs:
        para_len = len(para) + 2
        if current and current_len + para_len > max_chars:
            chunks.append("\n\n".join(current))
            current, current_len = [para], len(para)
        else:
            current.append(para)
            current_len += para_len
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _elevenlabs_render(text: str, audio_path: pathlib.Path, alignment_path: pathlib.Path) -> None:
    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9")
    response = request_json(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps",
        body={
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.42,
                "similarity_boost": 0.78,
                "style": 0.10,
                "use_speaker_boost": True,
            },
        },
        headers={
            "xi-api-key": require_env("ELEVENLABS_API_KEY"),
            "Content-Type": "application/json",
        },
        timeout=600,
    )
    audio_b64 = response.get("audio_base64") or response.get("audio")
    if not audio_b64:
        raise RuntimeError(f"ElevenLabs response missing audio: {list(response)[:6]}")
    audio_path.write_bytes(base64.b64decode(audio_b64))
    alignment = response.get("alignment") or response.get("normalized_alignment") or {}
    alignment_path.write_text(json.dumps(alignment, indent=2))


def render_narration(text: str, audio_path: pathlib.Path, alignment_path: pathlib.Path) -> None:
    step("1/6 ElevenLabs narration")
    if audio_path.exists() and audio_path.stat().st_size > 1024 and alignment_path.exists():
        print(f"cached: {audio_path}")
        return

    parts = chunk_narration(text)
    print(f"splitting into {len(parts)} chunks (max {ELEVENLABS_MAX_CHARS} chars each)")

    tmp_dir = audio_path.parent / "_narration_chunks"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    chunk_files: list[pathlib.Path] = []
    merged = {
        "characters": [],
        "character_start_times_seconds": [],
        "character_end_times_seconds": [],
    }
    cumulative = 0.0
    for i, chunk_text in enumerate(parts):
        chunk_audio = tmp_dir / f"chunk_{i:02d}.mp3"
        chunk_align = tmp_dir / f"chunk_{i:02d}.json"
        if not (chunk_audio.exists() and chunk_align.exists() and chunk_audio.stat().st_size > 1024):
            print(f"  rendering chunk {i+1}/{len(parts)} ({len(chunk_text)} chars)")
            _elevenlabs_render(chunk_text, chunk_audio, chunk_align)
        else:
            print(f"  cached chunk {i+1}/{len(parts)}")
        chunk_files.append(chunk_audio)

        align = json.loads(chunk_align.read_text())
        chars = align.get("characters") or []
        starts = align.get("character_start_times_seconds") or []
        ends = align.get("character_end_times_seconds") or []
        for ch, st, et in zip(chars, starts, ends):
            merged["characters"].append(ch)
            merged["character_start_times_seconds"].append(st + cumulative)
            merged["character_end_times_seconds"].append(et + cumulative)
        cumulative += ffprobe_duration(chunk_audio)

    concat_list = tmp_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in chunk_files)
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(audio_path),
        ],
        check=True,
    )
    alignment_path.write_text(json.dumps(merged, indent=2))
    print(f"wrote: {audio_path} ({audio_path.stat().st_size // 1024} KB total)")


# ---------- captions.srt ----------

def srt_timestamp(seconds: float) -> str:
    millis = max(0, int(round(seconds * 1000)))
    h, rem = divmod(millis, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(alignment_path: pathlib.Path, narration_text: str, narration_duration: float, srt_path: pathlib.Path) -> None:
    step("2/6 captions")
    if srt_path.exists() and srt_path.stat().st_size > 0:
        print(f"cached: {srt_path}")
        return

    alignment = json.loads(alignment_path.read_text()) if alignment_path.exists() else {}
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []

    if chars and starts and ends and len(chars) == len(starts) == len(ends):
        words = []
        buf = []
        buf_start = None
        for ch, st, et in zip(chars, starts, ends):
            if ch.isspace():
                if buf:
                    words.append((buf_start, et, "".join(buf)))
                    buf, buf_start = [], None
                continue
            if not buf:
                buf_start = st
            buf.append(ch)
        if buf:
            words.append((buf_start, ends[-1], "".join(buf)))
    else:
        # Fall back to proportional timing from text
        tokens = narration_text.split()
        total_len = sum(len(t) for t in tokens) or 1
        cursor = 0.0
        words = []
        for t in tokens:
            seg = narration_duration * (len(t) / total_len)
            words.append((cursor, cursor + seg, t))
            cursor += seg

    lines: list[str] = []
    chunk_seconds = 4.0
    chunk_words = 10
    block_start = None
    block_end = None
    block_text: list[str] = []
    counter = 1
    for word_start, word_end, w in words:
        if block_start is None:
            block_start = word_start
        block_end = word_end
        block_text.append(w)
        if len(block_text) >= chunk_words or (block_end - block_start) >= chunk_seconds:
            lines.append(f"{counter}\n{srt_timestamp(block_start)} --> {srt_timestamp(block_end)}\n{' '.join(block_text)}\n")
            counter += 1
            block_start, block_end, block_text = None, None, []
    if block_text:
        lines.append(f"{counter}\n{srt_timestamp(block_start or 0)} --> {srt_timestamp(block_end or narration_duration)}\n{' '.join(block_text)}\n")

    srt_path.write_text("\n".join(lines))
    print(f"wrote: {srt_path} ({counter} blocks)")


# ---------- storyboard ----------

def compute_anchor_times(chunks: list[ScriptChunk], narration_duration: float) -> list[tuple[int, float, str, str]]:
    """For each visual cue in the script, estimate the time it should appear, in order."""
    narration_chars = sum(len(c.text) for c in chunks if c.kind == "narration") or 1
    cumulative_chars = 0
    anchors: list[tuple[int, float, str, str]] = []
    visual_index = 0
    for chunk in chunks:
        if chunk.kind == "visual":
            visual_index += 1
            t = (cumulative_chars / narration_chars) * narration_duration
            anchors.append((visual_index, t, chunk.text, chunk.section))
        else:
            cumulative_chars += len(chunk.text)
    return anchors


def parse_gemini_json(raw_text: str) -> list[dict]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).rstrip("`").strip()
    return json.loads(cleaned)


def storyboard(
    chunks: list[ScriptChunk],
    narration_duration: float,
    scenes_path: pathlib.Path,
) -> list[Scene]:
    step("3/6 Gemini storyboard")
    if scenes_path.exists() and scenes_path.stat().st_size > 10:
        raw = json.loads(scenes_path.read_text())
        scenes = [Scene(**s) for s in raw]
        print(f"cached: {scenes_path} ({len(scenes)} scenes; hero={sum(1 for s in scenes if s.is_hero)})")
        return scenes

    anchors = compute_anchor_times(chunks, narration_duration)
    narration_text = script_to_narration(chunks)

    # Identify hero anchor indices by keyword
    hero_indices: list[int] = []
    for idx, _, prompt, _ in anchors:
        for kw in HERO_KEYWORDS:
            if kw.lower() in prompt.lower() and idx not in hero_indices:
                hero_indices.append(idx)
                break
    hero_indices = hero_indices[:4]

    anchor_payload = [
        {
            "anchor_index": idx,
            "approx_start_s": round(t, 2),
            "prompt": prompt,
            "section": section,
            "is_hero": idx in hero_indices,
        }
        for idx, t, prompt, section in anchors
    ]

    model = os.environ.get("GEMINI_MODEL_STORYBOARD", "gemini-2.5-flash-lite")
    prompt_text = f"""
You are storyboarding a faceless AI-reconstruction documentary about Carthage.
The narration has been recorded; total duration is {narration_duration:.1f} seconds.

Your job: produce exactly {TARGET_SCENE_COUNT} scenes covering 0 to {narration_duration:.1f} seconds with no overlaps and no gaps.

You MUST keep every "anchor" scene below verbatim (same prompt text, marked as source="anchor").
- Place each anchor scene at approximately its approx_start_s.
- An anchor marked is_hero=true MUST stay is_hero=true in your output.
- Between anchors, insert additional "fill" scenes (source="fill") with new vivid prompts that match the narration at that timestamp.
- Fill prompts must be single-subject, period-accurate, painterly, no text, no modern objects, no people facing camera.
- Distribute fill scenes so average scene duration is 10-14 seconds; hero scenes should be exactly 6 seconds.
- Output JSON only: an array of objects with keys: index (int, 1..N), start_s (float), end_s (float), prompt (str), ken_burns ("zoom_in"|"zoom_out"|"pan_left"|"pan_right"), is_hero (bool), source ("anchor"|"fill").
- Order strictly by start_s. end_s of scene i must equal start_s of scene i+1. Last scene end_s = {narration_duration:.1f}.

Anchors (in order):
{json.dumps(anchor_payload, indent=2)}

Narration (for context — do not include in prompts):
\"\"\"{narration_text[:7000]}{'... [truncated]' if len(narration_text) > 7000 else ''}\"\"\"
""".strip()

    query = urllib.parse.urlencode({"key": require_env("GEMINI_API_KEY")})
    response = request_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?{query}",
        body={
            "contents": [{"parts": [{"text": prompt_text}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
        },
        headers={"Content-Type": "application/json"},
        timeout=600,
    )
    parts = response["candidates"][0]["content"]["parts"]
    raw = parse_gemini_json(parts[0]["text"])

    scenes: list[Scene] = []
    for i, item in enumerate(raw, start=1):
        scenes.append(
            Scene(
                index=int(item.get("index", i)),
                start_s=float(item["start_s"]),
                end_s=float(item["end_s"]),
                prompt=str(item["prompt"]).strip(),
                ken_burns=str(item.get("ken_burns", "zoom_in")),
                is_hero=bool(item.get("is_hero", False)),
                source=str(item.get("source", "fill")),
            )
        )

    scenes = _enforce_anchors_and_heroes(scenes, anchors)
    scenes = _downsample_scenes(scenes, TARGET_SCENE_COUNT, narration_duration)

    scenes_path.write_text(json.dumps([s.__dict__ for s in scenes], indent=2))
    hero_count = sum(1 for s in scenes if s.is_hero)
    print(f"wrote: {scenes_path} ({len(scenes)} scenes; {hero_count} hero)")
    return scenes


def _normalize_for_match(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())[:70]


def _enforce_anchors_and_heroes(
    scenes: list[Scene],
    anchors: list[tuple[int, float, str, str]],
) -> list[Scene]:
    """Insert any anchor cue Gemini dropped; force is_hero on keyword-matching scenes."""
    existing = {_normalize_for_match(s.prompt) for s in scenes}
    added = 0
    for _, t, prompt, _section in anchors:
        if _normalize_for_match(prompt) not in existing:
            scenes.append(
                Scene(
                    index=0,
                    start_s=t,
                    end_s=t + 6.0,
                    prompt=prompt,
                    ken_burns="zoom_in",
                    is_hero=False,
                    source="anchor",
                )
            )
            added += 1
    if added:
        print(f"  re-injected {added} dropped anchors")

    for s in scenes:
        if any(kw.lower() in s.prompt.lower() for kw in HERO_KEYWORDS):
            s.is_hero = True
            s.source = "anchor"

    scenes.sort(key=lambda s: s.start_s)
    return scenes


def _downsample_scenes(scenes: list[Scene], target: int, narration_duration: float) -> list[Scene]:
    """
    Keep all anchors + hero scenes. Greedily drop the fill whose removal
    causes the smallest gap expansion in its neighbours (minimises long-static scenes).
    """
    scenes = sorted(scenes, key=lambda s: s.start_s)
    # Re-close gaps initially
    for i in range(len(scenes) - 1):
        scenes[i].end_s = scenes[i + 1].start_s
    if scenes:
        scenes[-1].end_s = narration_duration

    while len(scenes) > target:
        candidates: list[tuple[float, int]] = []
        for i in range(len(scenes)):
            s = scenes[i]
            if s.source == "anchor" or s.is_hero:
                continue
            if i == 0 or i == len(scenes) - 1:
                continue
            new_prev_dur = scenes[i + 1].start_s - scenes[i - 1].start_s
            candidates.append((new_prev_dur, i))
        if not candidates:
            break
        candidates.sort()
        drop_idx = candidates[0][1]
        scenes.pop(drop_idx)
        for i in range(len(scenes) - 1):
            scenes[i].end_s = scenes[i + 1].start_s

    return _renumber_and_clamp(scenes, narration_duration)


def _renumber_and_clamp(scenes: list[Scene], narration_duration: float, min_scene_s: float = 1.0) -> list[Scene]:
    if not scenes:
        return scenes
    scenes = sorted(scenes, key=lambda s: s.start_s)
    # Clamp end_s of last scene to narration; if it underflows, give it an outro hold.
    if scenes[-1].start_s >= narration_duration - 0.5:
        scenes[-1].start_s = max(0.0, narration_duration - 3.0)
        if len(scenes) >= 2:
            scenes[-2].end_s = scenes[-1].start_s
    scenes[-1].end_s = max(scenes[-1].start_s + min_scene_s, narration_duration)
    # Drop any zero/negative-duration leftovers
    scenes = [s for s in scenes if (s.end_s - s.start_s) > 0.2]
    # Re-pin hero scenes to exactly VEO_CLIP_SECONDS by stealing from the next scene
    for i, s in enumerate(scenes):
        if s.is_hero and i + 1 < len(scenes):
            target_end = s.start_s + VEO_CLIP_SECONDS
            if target_end < scenes[i + 1].end_s - min_scene_s:
                scenes[i + 1].start_s = target_end
                s.end_s = target_end
    for i, s in enumerate(scenes, start=1):
        s.index = i
    return scenes


# ---------- Flux stills ----------

def render_still(prompt: str, path: pathlib.Path, model: str) -> None:
    image_size = "portrait_16_9" if ASPECT == "9:16" else "landscape_16_9"
    response = request_json(
        f"https://fal.run/{model}",
        body={
            "prompt": f"{STYLE_STING}. {prompt}",
            "image_size": image_size,
            "num_images": 1,
            "enable_safety_checker": True,
        },
        headers={
            "Authorization": f"Key {require_env('FAL_KEY')}",
            "Content-Type": "application/json",
        },
        timeout=300,
    )
    images = response.get("images") or []
    if not images:
        raise RuntimeError(f"fal.ai returned no images: {response}")
    url = images[0]["url"]
    raw = http_request(url, timeout=180)
    path.write_bytes(raw)


def render_stills(scenes: list[Scene], stills_dir: pathlib.Path, *, use_pro: bool, preview_only: int = 0) -> None:
    label = "Flux 1.1 Pro" if use_pro else "Flux Schnell"
    suffix = f" (preview {preview_only})" if preview_only else ""
    step(f"4/6 fal.ai stills{suffix} — {label}")
    ensure_dir(stills_dir)
    model = FLUX_PRO_MODEL if use_pro else FLUX_SCHNELL_MODEL
    target = scenes[:preview_only] if preview_only else scenes
    for scene in target:
        path = stills_dir / f"scene_{scene.index:03d}.png"
        if path.exists() and path.stat().st_size > 1024:
            print(f"cached: scene {scene.index:03d}")
            continue
        print(f"rendering scene {scene.index:03d}/{len(scenes)} {'[HERO]' if scene.is_hero else ''}")
        render_still(scene.prompt, path, model=model)


# ---------- Veo motion clips ----------

def render_veo_clip(prompt: str, image_path: pathlib.Path, out_path: pathlib.Path) -> None:
    img_b64 = base64.b64encode(image_path.read_bytes()).decode()
    api_key = require_env("GEMINI_API_KEY")
    start = request_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{VEO_MODEL}:predictLongRunning?key={api_key}",
        body={
            "instances": [
                {
                    "prompt": prompt,
                    "image": {"bytesBase64Encoded": img_b64, "mimeType": "image/png"},
                }
            ],
            "parameters": {
                "aspectRatio": ASPECT,
                "durationSeconds": VEO_CLIP_SECONDS,
                "sampleCount": 1,
                "resolution": "1080p",
            },
        },
        headers={"Content-Type": "application/json"},
        timeout=180,
    )
    operation_name = start.get("name")
    if not operation_name:
        raise RuntimeError(f"Veo did not return an operation name: {start}")
    elapsed = 0
    while True:
        time.sleep(VEO_POLL_INTERVAL)
        elapsed += VEO_POLL_INTERVAL
        status = request_json(
            f"https://generativelanguage.googleapis.com/v1beta/{operation_name}?key={api_key}",
            timeout=120,
        )
        if status.get("done"):
            break
        if elapsed > 600:
            raise RuntimeError(f"Veo operation {operation_name} timed out after 10 min")
        print(f"  polling Veo ({elapsed}s)")
    error = status.get("error")
    if error:
        raise RuntimeError(f"Veo failed: {error}")
    samples = (
        status.get("response", {}).get("generateVideoResponse", {}).get("generatedSamples")
        or status.get("response", {}).get("videos")
        or status.get("response", {}).get("generatedVideos")
        or []
    )
    if not samples:
        raise RuntimeError(f"Veo returned no video samples: {json.dumps(status)[:400]}")
    first = samples[0]
    video_uri = (
        first.get("video", {}).get("uri")
        or first.get("uri")
        or first.get("videoUri")
    )
    inline_bytes = (
        first.get("video", {}).get("bytesBase64Encoded")
        or first.get("bytesBase64Encoded")
    )
    if inline_bytes:
        out_path.write_bytes(base64.b64decode(inline_bytes))
        return
    if not video_uri:
        raise RuntimeError(f"Veo sample missing both uri and inline bytes: {first}")
    sep = "&" if "?" in video_uri else "?"
    download_url = f"{video_uri}{sep}key={api_key}"
    out_path.write_bytes(http_request(download_url, timeout=300))


def render_hero_clips(scenes: list[Scene], stills_dir: pathlib.Path, hero_dir: pathlib.Path) -> None:
    step("5/6 Veo hero clips")
    heroes = [s for s in scenes if s.is_hero]
    if not heroes:
        print("no hero scenes flagged; skipping Veo")
        return
    ensure_dir(hero_dir)
    for scene in heroes:
        still = stills_dir / f"scene_{scene.index:03d}.png"
        if not still.exists():
            raise RuntimeError(f"missing still for hero scene {scene.index}: {still}")
        out = hero_dir / f"scene_{scene.index:03d}.mp4"
        if out.exists() and out.stat().st_size > 10_000:
            print(f"cached: hero {scene.index:03d}")
            continue
        print(f"rendering Veo clip for scene {scene.index:03d} (~{VEO_CLIP_SECONDS}s)")
        render_veo_clip(scene.prompt, still, out)


# ---------- ffmpeg assembly ----------

def zoompan_filter(scene: Scene, frames: int) -> str:
    motion = scene.ken_burns or "zoom_in"
    if motion == "zoom_out":
        z = "if(eq(on,0),1.18,max(1.18-0.0008*on,1.0))"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "pan_left":
        z = "1.12"
        x = f"(iw-(iw/zoom))*(1-on/{frames})"
        y = "ih/2-(ih/zoom/2)"
    elif motion == "pan_right":
        z = "1.12"
        x = f"(iw-(iw/zoom))*on/{frames}"
        y = "ih/2-(ih/zoom/2)"
    else:
        z = "min(zoom+0.0008,1.18)"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    return f"zoompan=z='{z}':d={frames}:x='{x}':y='{y}':s={RES_W}x{RES_H}:fps=30"


def assemble(
    scenes: list[Scene],
    stills_dir: pathlib.Path,
    hero_dir: pathlib.Path,
    narration_path: pathlib.Path,
    final_path: pathlib.Path,
    *,
    skip_veo: bool,
) -> None:
    step("6/6 ffmpeg assembly")
    inputs: list[str] = []
    filters: list[str] = []
    for i, scene in enumerate(scenes):
        duration = max(0.5, scene.end_s - scene.start_s)
        hero_clip = hero_dir / f"scene_{scene.index:03d}.mp4" if not skip_veo else None
        if hero_clip and hero_clip.exists() and hero_clip.stat().st_size > 10_000:
            inputs.extend(["-i", str(hero_clip)])
            filters.append(
                f"[{i}:v]trim=duration={duration:.2f},setpts=PTS-STARTPTS,"
                f"scale={RES_W}:{RES_H}:force_original_aspect_ratio=increase,"
                f"crop={RES_W}:{RES_H},format=yuv420p,fps=30,setsar=1[v{i}]"
            )
        else:
            still = stills_dir / f"scene_{scene.index:03d}.png"
            frames = max(1, int(duration * 30))
            inputs.extend(["-loop", "1", "-t", f"{duration:.2f}", "-i", str(still)])
            filters.append(f"[{i}:v]{zoompan_filter(scene, frames)},format=yuv420p,setsar=1[v{i}]")

    xfade = 0.30
    chain: list[str] = []
    prev = "v0"
    offset = max(0.1, (scenes[0].end_s - scenes[0].start_s) - xfade)
    for i in range(1, len(scenes)):
        out_lbl = f"x{i}"
        chain.append(
            f"[{prev}][v{i}]xfade=transition=fade:duration={xfade}:offset={offset:.2f}[{out_lbl}]"
        )
        offset += max(0.5, (scenes[i].end_s - scenes[i].start_s) - xfade)
        prev = out_lbl

    filter_complex = ";".join(filters + chain)
    command = [
        "ffmpeg",
        "-y",
        *inputs,
        "-i",
        str(narration_path),
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{prev}]",
        "-map",
        f"{len(scenes)}:a",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-r",
        "30",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        "-movflags",
        "+faststart",
        str(final_path),
    ]
    subprocess.run(command, check=True)
    print(f"wrote: {final_path}")


# ---------- main ----------

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("script", type=pathlib.Path, help="Path to scripts/NN_topic.md")
    parser.add_argument(
        "--gate",
        choices=["narration", "captions", "storyboard", "stills_preview", "stills", "veo", "assemble"],
        default="assemble",
        help="Stop after the named gate (for QA checkpoints)",
    )
    parser.add_argument("--skip-veo", action="store_true", help="Skip Veo hero clips, use stills only")
    parser.add_argument("--use-flux-schnell", action="store_true", help="Use Flux Schnell instead of Pro (cheap dry-run)")
    parser.add_argument("--clean", action="store_true", help="Wipe existing out/<slug> before running")
    args = parser.parse_args()

    load_env()
    if not args.script.exists():
        raise SystemExit(f"FATAL: script not found: {args.script}")

    slug = episode_slug(args.script)
    out_dir = ROOT / "out" / slug
    if args.clean and out_dir.exists():
        shutil.rmtree(out_dir)
    ensure_dir(out_dir)
    stills_dir = ensure_dir(out_dir / "stills")
    hero_dir = ensure_dir(out_dir / "hero")
    narration_path = out_dir / "narration.mp3"
    alignment_path = out_dir / "alignment.json"
    srt_path = out_dir / "captions.srt"
    scenes_path = out_dir / "scenes.json"
    final_path = out_dir / f"{slug}.mp4"

    chunks = parse_script(args.script)
    visuals = sum(1 for c in chunks if c.kind == "visual")
    narration_text = script_to_narration(chunks)
    word_count = len(narration_text.split())
    char_count = len(narration_text)
    print(f"script: {args.script} ({word_count} words, {char_count} chars, {visuals} visual cues)")
    print(f"output: {out_dir}  resolution: {RES_W}x{RES_H}")

    render_narration(narration_text, narration_path, alignment_path)
    if args.gate == "narration":
        print("\nGate reached: narration. Listen to out/<slug>/narration.mp3 before continuing.")
        return

    narration_duration = ffprobe_duration(narration_path)
    print(f"narration duration: {narration_duration:.1f}s ({narration_duration/60:.1f} min)")

    write_srt(alignment_path, narration_text, narration_duration, srt_path)
    if args.gate == "captions":
        print("\nGate reached: captions.")
        return

    scenes = storyboard(chunks, narration_duration, scenes_path)
    if args.gate == "storyboard":
        print("\nGate reached: storyboard. Review out/<slug>/scenes.json before continuing.")
        return

    use_pro = not args.use_flux_schnell
    if args.gate == "stills_preview":
        render_stills(scenes, stills_dir, use_pro=use_pro, preview_only=10)
        print("\nGate reached: stills_preview. Eyeball brand look on the first 10 stills.")
        return

    render_stills(scenes, stills_dir, use_pro=use_pro)
    if args.gate == "stills":
        print("\nGate reached: stills. Review out/<slug>/stills/ before continuing.")
        return

    if not args.skip_veo:
        render_hero_clips(scenes, stills_dir, hero_dir)
    if args.gate == "veo":
        print("\nGate reached: veo. Review hero clips before final assembly.")
        return

    assemble(scenes, stills_dir, hero_dir, narration_path, final_path, skip_veo=args.skip_veo)
    print(f"\nDONE. Open: {final_path}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nInterrupted.")

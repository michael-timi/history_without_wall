#!/usr/bin/env python3
"""
Create a small end-to-end History Without Walls test render.

The script uses only the Python standard library plus the local ffmpeg binary:
  1. ElevenLabs renders narration from scripts/test_short.md
  2. Gemini creates a short scene list
  3. fal.ai renders stills with Flux
  4. ffmpeg assembles a vertical Short or horizontal video

Examples:
  python3 make_test_short.py
  ASPECT=16:9 python3 make_test_short.py
  USE_FLUX_PRO=0 python3 make_test_short.py
  CLEAN=1 python3 make_test_short.py
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env.local"
SCRIPT_PATH = ROOT / "scripts" / "test_short.md"
OUT_DIR = ROOT / "out" / "test_short"
STILLS_DIR = OUT_DIR / "stills"
STILLS_MODEL = OUT_DIR / "stills_model.txt"
NARRATION = OUT_DIR / "narration.mp3"
SCENES_JSON = OUT_DIR / "scenes.json"
FINAL_MP4 = OUT_DIR / "test_short.mp4"

ASPECT = os.environ.get("ASPECT", "9:16")
RES_W, RES_H = (1080, 1920) if ASPECT == "9:16" else (1920, 1080)
USE_FLUX_PRO = os.environ.get("USE_FLUX_PRO", "1") == "1"
FLUX_MODEL_NAME = "flux-pro-v1.1" if USE_FLUX_PRO else "flux-schnell"

STYLE_STING = (
    "cinematic 35mm photograph, oil-painting realism, golden hour, "
    "volumetric haze, soft rim light, muted oxblood-and-cream palette, "
    "deep negative space, atmospheric perspective, painterly brushwork, "
    "no text, no watermark, no people facing camera"
)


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


def step(label: str) -> None:
    print(f"\n=== {label} ===")


def redact_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    query = urllib.parse.urlencode(
        [(key, "REDACTED" if key.lower() == "key" else value) for key, value in pairs]
    )
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, parsed.fragment))


def request_json(url: str, *, body: dict | None = None, headers: dict | None = None, timeout: int = 180) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers or {},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {redact_url(url)}: {detail}") from exc


def request_bytes(url: str, *, body: dict, headers: dict, timeout: int = 180) -> bytes:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def download(url: str, path: pathlib.Path) -> None:
    with urllib.request.urlopen(url, timeout=180, context=ssl_context()) as response:
        path.write_bytes(response.read())


def run(cmd: list[str]) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def ffprobe_duration(path: pathlib.Path) -> float:
    return float(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ]
        )
    )


def render_narration(text: str) -> None:
    step("1/4 ElevenLabs narration")
    if NARRATION.exists() and NARRATION.stat().st_size > 1024:
        print(f"cached: {NARRATION}")
        return

    voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9")
    audio = request_bytes(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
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
            "Accept": "audio/mpeg",
        },
    )
    NARRATION.write_bytes(audio)
    print(f"wrote: {NARRATION} ({len(audio) // 1024} KB)")


def parse_gemini_json(text: str) -> list[dict]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    return json.loads(cleaned)


def storyboard(text: str, duration: float) -> list[dict]:
    step("2/4 Gemini storyboard")
    if SCENES_JSON.exists() and SCENES_JSON.stat().st_size > 10:
        scenes = json.loads(SCENES_JSON.read_text())
        print(f"cached: {SCENES_JSON} ({len(scenes)} scenes)")
        return scenes

    scene_count = max(8, min(24, round(duration / 6.0)))
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    query = urllib.parse.urlencode({"key": require_env("GEMINI_API_KEY")})
    prompt = f"""
You are storyboarding a faceless AI-reconstruction history YouTube Short.

Return JSON only: an array of exactly {scene_count} scene objects.
Each scene object must have:
- start_s: number
- end_s: number
- prompt: one vivid, single-subject image prompt for a period-accurate historical still
- ken_burns: one of "zoom_in", "zoom_out", "pan_left", "pan_right"

Rules:
- cover the entire narration from 0.0 to {duration:.1f} seconds
- no gaps, no overlaps, ascending order
- no text in images, no modern objects, no people facing camera
- focus on Carthage, Rome, burning manuscripts, maps, ports, walls, smoke, sea, ash

Narration:
\"\"\"{text}\"\"\"
""".strip()

    response = request_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?{query}",
        body={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        headers={"Content-Type": "application/json"},
    )
    parts = response["candidates"][0]["content"]["parts"]
    scenes = parse_gemini_json(parts[0]["text"])
    SCENES_JSON.write_text(json.dumps(scenes, indent=2))
    print(f"wrote: {SCENES_JSON} ({len(scenes)} scenes)")
    return scenes


def render_still(prompt: str, path: pathlib.Path) -> None:
    model = "fal-ai/flux-pro/v1.1" if USE_FLUX_PRO else "fal-ai/flux/schnell"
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
    download(images[0]["url"], path)


def render_stills(scenes: list[dict]) -> None:
    step(f"3/4 fal.ai stills ({'Flux 1.1 Pro' if USE_FLUX_PRO else 'Flux Schnell'})")
    if STILLS_MODEL.exists() and STILLS_MODEL.read_text().strip() != FLUX_MODEL_NAME and STILLS_DIR.exists():
        print(f"model changed ({STILLS_MODEL.read_text().strip()} -> {FLUX_MODEL_NAME}); regenerating stills")
        shutil.rmtree(STILLS_DIR)
    STILLS_DIR.mkdir(parents=True, exist_ok=True)
    for index, scene in enumerate(scenes, 1):
        path = STILLS_DIR / f"scene_{index:03d}.png"
        if path.exists() and path.stat().st_size > 1024:
            print(f"cached: scene {index:03d}")
            continue
        print(f"rendering scene {index:03d}/{len(scenes)}")
        render_still(scene["prompt"], path)
    STILLS_MODEL.write_text(f"{FLUX_MODEL_NAME}\n")


def zoompan_filter(scene: dict, frames: int) -> str:
    motion = scene.get("ken_burns", "zoom_in")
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


def assemble(scenes: list[dict]) -> None:
    step("4/4 ffmpeg assembly")
    inputs: list[str] = []
    filters: list[str] = []

    for index, scene in enumerate(scenes):
        duration = max(0.5, float(scene["end_s"]) - float(scene["start_s"]))
        frames = max(1, int(duration * 30))
        still_path = STILLS_DIR / f"scene_{index + 1:03d}.png"
        inputs.extend(["-loop", "1", "-t", f"{duration:.2f}", "-i", str(still_path)])
        filters.append(f"[{index}:v]{zoompan_filter(scene, frames)},setsar=1[v{index}]")

    fade = 0.30
    chain: list[str] = []
    previous = "v0"
    offset = max(0.1, float(scenes[0]["end_s"]) - float(scenes[0]["start_s"]) - fade)
    for index in range(1, len(scenes)):
        out_label = f"x{index}"
        chain.append(
            f"[{previous}][v{index}]xfade=transition=fade:duration={fade}:offset={offset:.2f}[{out_label}]"
        )
        offset += max(0.5, float(scenes[index]["end_s"]) - float(scenes[index]["start_s"]) - fade)
        previous = out_label

    filter_complex = ";".join(filters + chain)
    command = [
        "ffmpeg",
        "-y",
        *inputs,
        "-i",
        str(NARRATION),
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{previous}]",
        "-map",
        f"{len(scenes)}:a",
        "-c:v",
        "libx264",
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
        str(FINAL_MP4),
    ]
    subprocess.run(command, check=True)
    print(f"wrote: {FINAL_MP4}")


def main() -> None:
    load_env()
    if ASPECT not in {"9:16", "16:9"}:
        raise SystemExit("FATAL: ASPECT must be 9:16 or 16:9")
    if os.environ.get("CLEAN") == "1" and OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not SCRIPT_PATH.exists():
        raise SystemExit(f"FATAL: missing {SCRIPT_PATH}")

    text = SCRIPT_PATH.read_text().strip()
    words = len(text.split())
    print(f"script: {SCRIPT_PATH} ({words} words)")
    print(f"output: {RES_W}x{RES_H}, {'Flux 1.1 Pro' if USE_FLUX_PRO else 'Flux Schnell'}")

    render_narration(text)
    narration_duration = ffprobe_duration(NARRATION)
    print(f"narration duration: {narration_duration:.1f}s")
    scenes = storyboard(text, narration_duration)
    render_stills(scenes)
    assemble(scenes)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nInterrupted.")

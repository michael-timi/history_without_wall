<div align="center">

# History Without Walls

**The walls are down. History, as it actually was.**

A brand + automated production pipeline for a faceless documentary YouTube
channel that rebuilds lost cities, fallen empires, and forgotten disasters
using primary-source research and AI reconstruction.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![YouTube](https://img.shields.io/badge/YouTube-%40HistoryWithoutWalls-red?logo=youtube&logoColor=white)](https://www.youtube.com/@HistoryWithoutWalls)
[![Status: pre-launch](https://img.shields.io/badge/status-pre--launch-orange)](LAUNCH_PLAN.md)

</div>

---

## What is this?

This repository is the **brand identity, channel-setup kit, and Python
production pipeline** behind the [History Without Walls](https://www.youtube.com/@HistoryWithoutWalls)
YouTube channel.

It contains everything needed to:

- **Write** a documentary script (LLM-assisted, primary-source-cited)
- **Storyboard** it into discrete scenes
- **Generate** historically-grounded still imagery (Flux 1.1 Pro via fal.ai)
- **Narrate** it with a consistent BBC-documentary voice (ElevenLabs)
- **Assemble** the final 15–45 minute video with captions and music (ffmpeg)
- **Render** the YouTube thumbnail to a fixed brand template
- **Upload** to YouTube with the required AI-disclosure flag set

It is also a single source of truth for the **brand** (colors, type, tone,
narrator settings, image-gen prompts) — see [`BRAND.md`](BRAND.md).

> **Status:** pre-launch. Brand and channel setup are complete; the
> end-to-end pipeline (`make_history_video.py`) is under active development.
> See [`LAUNCH_PLAN.md`](LAUNCH_PLAN.md) for the 30/60/90-day plan.

---

## Repo layout

```text
history-without-walls/
├── README.md                   ← you are here
├── LICENSE                     ← MIT (code); creative content reserved
├── SECURITY.md                 ← how to report leaked secrets / vulns
├── BRAND.md                    ← visual + verbal identity reference
├── LAUNCH_PLAN.md              ← 30/60/90-day launch plan
│
├── requirements.txt            ← Python deps
├── .env.example                ← copy to .env.local and fill in keys
├── .gitignore                  ← hardened: blocks every common secret pattern
├── .gitattributes              ← LF line endings, binary asset hints
│
├── _resize_assets.py           ← re-fit brand graphics to YouTube specs
├── make_history_video.py       ← end-to-end episode pipeline (WIP)
├── make_test_short.py          ← scratch script for ~30s test renders
│
├── assets/                     ← brand graphics (committed)
│   ├── logo.png                  (1024×1024, channel avatar)
│   ├── banner.png                (2560×1440, channel banner)
│   └── thumbnail_template.png    (1280×720, thumbnail reference)
│
├── channel_setup/              ← paste-ready text for YouTube Studio
│   ├── about.txt
│   ├── keywords.txt
│   ├── default_description.md
│   ├── pinned_comment.md
│   ├── ai_disclosure.md
│   └── social_handles.md
│
├── scripts/                    ← per-episode markdown scripts
│   └── NN_topic.md
│
├── .github/                    ← issue / PR templates, CODEOWNERS
│
└── out/                        ← per-episode build artifacts (GITIGNORED)
    └── NN_topic/
        ├── narration.wav
        ├── scenes.json
        ├── stills/
        ├── NN_topic.mp4
        ├── NN_topic.thumb.png
        └── NN_topic.posting_kit.txt
```

---

## Quickstart

### 1. Clone and install

```bash
git clone https://github.com/michael-timi/history_without_wall.git
cd history_without_wall

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# system deps (macOS) — NOT plain ffmpeg; we need libass for subtitles
brew install ffmpeg-full
```

On Linux/WSL, install ffmpeg + libass via your distro's package manager
(`apt install ffmpeg libass-dev` on Debian/Ubuntu).

### 2. Configure secrets

```bash
cp .env.example .env.local
# Then edit .env.local with your real keys.
```

`.env.local` is gitignored. **Never commit real keys** — see
[`SECURITY.md`](SECURITY.md).

You need at minimum:

| Variable | Purpose | Get a key |
|---|---|---|
| `OPENAI_API_KEY` **or** `GEMINI_API_KEY` | Script writing + storyboarding | [OpenAI](https://platform.openai.com/api-keys) · [Google AI Studio](https://aistudio.google.com/apikey) |
| `ELEVENLABS_API_KEY` | Narration | [ElevenLabs](https://elevenlabs.io/app/settings/api-keys) |
| `FAL_KEY` | Flux 1.1 Pro stills | [fal.ai](https://fal.ai/dashboard/keys) |

Optional, for video animation and uploads:

| Variable | Purpose |
|---|---|
| `RUNWAYML_API_SECRET` | Image-to-video animation (Gen-4 Turbo) |
| `client_secrets.json` | YouTube Data API OAuth client (file lives at repo root, gitignored) |

After you've populated `.env.local`, verify all keys are valid:

```bash
./scripts/test_keys.sh
```

### 3. Set up the YouTube channel

1. Create the channel on the Google account that will own it.
2. Set the handle to `@HistoryWithoutWalls`.
3. **Branding tab:**
   - Picture → `assets/logo.png`
   - Banner image → `assets/banner.png`
   - Video watermark → `assets/logo.png`
4. **Basic info → Description** → paste `channel_setup/about.txt`
5. **Settings → Channel → Basic info → Keywords** → paste `channel_setup/keywords.txt`
6. **Settings → Upload defaults → Description** → paste body of `channel_setup/default_description.md`
7. **Settings → Upload defaults → Visibility** → Private (default — flip per episode)
8. Day 2: claim social handles per `channel_setup/social_handles.md`

### 4. Render an episode

```bash
# (Pipeline still under construction — see LAUNCH_PLAN.md §5 for spec.)
python make_history_video.py scripts/01_carthage.md
```

Output lands under `out/01_carthage/` (gitignored).

---

## Cost per episode

At 25-minute target length:

| Item | Cost |
|------|------|
| ElevenLabs narration (~5k chars) | ~$0.90 (or free under monthly Creator cap) |
| Flux 1.1 Pro stills (~100 images @ $0.04) | ~$4.00 |
| LLM (script + storyboard) | ~$0.30 |
| **Per episode (variable)** | **~$5–6** |
| ElevenLabs Creator subscription | $22 / mo |
| Epidemic Sound Personal | $15 / mo |
| fal.ai prepay (typical) | ~$30 / mo |
| **Fixed monthly** | **~$67 / mo** |

---

## Security

This is a public repository. We take credential hygiene seriously:

- `.gitignore` blocks every common secret pattern: `.env*`, `*.pem`, `*.key`,
  `client_secret*.json`, `token*.json`, `service_account*.json`, and more.
- `.env.example` contains **placeholders only** — never real keys.
- All per-episode output (`out/`, audio, video, image caches) is gitignored.
- See [`SECURITY.md`](SECURITY.md) for how to report leaked secrets privately.

Before every commit, run:

```bash
git diff --staged | rg -i 'sk-|AIzaSy|xoxb-|ghp_|api[_-]?key'
```

If anything matches, **stop and rotate the key** before pushing.

---

## What this repo deliberately does NOT include

This is a **brand-and-pipeline** repo, not a video-archive repo.

- Per-episode build artifacts in `out/` are gitignored (renders are large
  and fully reproducible from the script + `scenes.json`).
- Final published `.mp4` files live on YouTube, not in git.
- ElevenLabs `.wav` narration, fal.ai stills, and Runway clips are paid
  outputs and aren't redistributed here.

Source scripts in `scripts/` *are* tracked because they are the actual
creative work.

---

## Contributing

This is a single-creator project, but PRs and issues are welcome —
especially for:

- Bugs in `make_history_video.py` (pipeline crashes, ffmpeg edge cases)
- Improvements to thumbnail composition or caption rendering
- Additional provider adapters (e.g. Replicate, alternate TTS engines)

Please read [`SECURITY.md`](SECURITY.md) and the
[PR template](.github/PULL_REQUEST_TEMPLATE.md) before opening a PR.

---

## License

- **Code:** [MIT](LICENSE)
- **Brand assets** (logo, banner, thumbnail template, `BRAND.md`,
  `channel_setup/*`, scripts in `scripts/`): © 2026 Michael Timi,
  all rights reserved. Do not reuse for another channel or brand.

---

## Related docs

- [`BRAND.md`](BRAND.md) — visual + verbal identity reference
- [`LAUNCH_PLAN.md`](LAUNCH_PLAN.md) — strategic plan (topics, schedule, budget, risks)
- [`channel_setup/`](channel_setup/) — YouTube Studio paste-ready snippets
- [`SECURITY.md`](SECURITY.md) — credential hygiene & vulnerability reports

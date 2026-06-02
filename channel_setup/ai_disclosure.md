# AI disclosure — required for every upload

YouTube's altered-content policy (in effect since March 2024) requires
creators to disclose when **"realistic-looking"** content was made or
significantly altered with AI. We satisfy that on three surfaces:

## 1. Per-upload checkbox (REQUIRED)

When uploading via YouTube Studio:

> **Details → Altered content → Yes** → check:
> - ✅ *"Makes a real person appear to say or do something they didn't do"* — **NO** (we don't do deepfakes)
> - ✅ *"Alters footage of a real event or place"* — **YES**
> - ✅ *"Generates a realistic-looking scene"* — **YES**

When uploading via the API (`youtube_upload.py`), set:

```python
body["status"]["selfDeclaredMadeForKids"] = False
body["status"]["containsSyntheticMedia"] = True   # the disclosure flag
```

(The exact field name changes — check `https://developers.google.com/youtube/v3/docs/videos`
before each release.)

## 2. In-description disclosure paragraph (REQUIRED)

This text is part of the default description footer
(see `default_description.md`), but here's the canonical version:

```
🤖 AI DISCLOSURE
Visual reconstructions and narration in this video were created with
generative AI tools (image generation + voice synthesis) over a
human-written, fact-checked script. Nothing in this video should be
mistaken for surviving period footage. See
youtube.com/@HistoryWithoutWalls/about for our full process.
```

## 3. On-screen disclosure card (RECOMMENDED, not required)

A 2-second card at the **start** of every episode, before the cold open:

> "Visual reconstructions in this episode are AI-generated.
>  All historical claims are sourced — see description."

Render this as a clean parchment-on-oxblood title card with the brand
mark, 2.0 s duration, fade in 200ms / fade out 200ms.

## 4. About-tab "How we make these videos" page

Linked from every video description. Put this block on the channel's
About tab (or as a community post pinned to the front of the channel):

```
HOW WE MAKE THESE VIDEOS

Every episode of History Without Walls follows the same pipeline:

1. We pick a topic and write an outline against primary historical sources
   (academic books, Encyclopedia of Antiquity, JSTOR, Britannica).
2. A human-written script is drafted, then fact-checked line-by-line
   against at least two sources.
3. The script is narrated by a synthetic voice (ElevenLabs).
4. Each scene is visually reconstructed using generative AI (Flux 1.1 Pro)
   from prompts the team writes based on period research — including
   architectural details, fashion, geography, and atmosphere.
5. The episode is assembled, scored, and mixed by hand in DaVinci Resolve.
6. We publish it with all sources cited in the description.

The AI does not write the history. The history writes itself, from the
sources. The AI only helps us show you what those places looked like —
something that has never been possible at this scale or cost before.

Where the record is contested, we say so on-screen. Where we get something
wrong, we want to hear about it — drop a comment with a source and we'll
update the description.

— The History Without Walls team
```

## Why this matters (skip if you already know)

Channels that look like "pure AI slop" — no human research, no sources,
just LLM-generated scripts over stock-art slideshows — are being
demonetized in waves. The way to *not* be that is to (a) actually do the
research, (b) say openly that the visuals are AI, (c) cite sources. Doing
all three is also just better for the audience.

# History Without Walls — Brand Identity

> Single source of truth for the visual, verbal, and editorial identity.
> Any time you make a thumbnail, write a description, or render an episode,
> the answer is here.

---

## 1. Identity

| | |
|---|---|
| **Display name** | History Without Walls |
| **YouTube handle** | `@HistoryWithoutWalls` |
| **Channel URL** | `https://www.youtube.com/@HistoryWithoutWalls` |
| **Tagline (primary)** | *The walls are down. History, as it actually was.* |
| **Tagline (short)** | *The walls are down.* |
| **One-line elevator** | A faceless documentary channel that rebuilds the lost cities, fallen empires, and forgotten disasters of the world using AI reconstruction and primary-source research. |
| **Niche** | Long-form (15–45 min) historical reconstruction documentaries. Faceless / narrated. |
| **Posting cadence** | Long-form Sunday 10am ET. Shorts daily 7pm ET. |
| **Voice & tone** | Authoritative, grounded, occasionally awed. Never sensationalist. Never "you won't believe…". Think Mary Beard meets Hardcore History, narrated like the BBC. |

---

## 2. Color palette

| Role | Name | Hex | Usage |
|------|------|-----|-------|
| **Primary** | Oxblood | `#3A1318` | Logo background, accent fills, brand framing |
| **Surface** | Charcoal | `#15171A` | Banner negative space, thumbnail wash |
| **Light** | Parchment | `#EDE7D8` | Wordmark, body text, primary contrast |
| **Accent** | Manuscript gold | `#C9A75E` | Highlight bars, dividers, ribbon |
| **Highlight** | Aged gold | `#F0C674` | Thumbnail captions (loud), badges |
| **Mute** | Smoke | `#2A2D33` | Card backgrounds, secondary surfaces |

**Forbidden:** pure black `#000`, pure white `#FFF`, cyan/teal (collides with The Upgrade brand), saturated green or magenta.

---

## 3. Typography

| Role | Typeface | Weight | Where |
|------|----------|--------|-------|
| **Wordmark** | Cinzel | 700 | Logo, banner, end-cards |
| **Display** | Cinzel or Trajan Pro | 700 | Episode title cards, chapter titles |
| **Caption (thumbnails)** | Inter / Geist Sans | 900 (Black) | Thumbnail headlines, in-video supers |
| **Body** | Inter | 400/500 | Descriptions, lower thirds |
| **Source-citation** | JetBrains Mono | 400 | On-screen source citations |

Numerals: always lining figures (not old-style). Years rendered as `1453 AD` / `570 BC`, not `1453 CE`/`570 BCE` (broader audience).

---

## 4. Logo system

**Concept:** a fragment of stone wall, 3–4 blocks stacked. The right side of the wall **dissolves into pixelated data fragments** — that visual collision is the entire brand promise (ancient + AI reconstruction) in one glyph.

**Variants to maintain:**
- `assets/logo.png` — primary, square 1024×1024, oxblood background, full wordmark
- `assets/logo_avatar.png` — circular crop for YouTube avatar, 800×800
- `assets/logo_mark.png` — wordmark stripped, glyph only (used in video opens)
- `assets/logo_wordmark.png` — glyph stripped, "HISTORY WITHOUT WALLS" only

**Minimum size:** 64×64 px. Below that, use the mark only.
**Clear space:** at least one block-height of empty space on all sides.

---

## 5. Banner

Dimensions: **2560×1440** (YouTube spec). TV-safe area at center: **1546×423**.

Composition:
- **Background:** wide cinematic panorama of layered civilization silhouettes — broken Greek columns, a stepped pyramid, a domed mosque, a Gothic spire — fading horizon-line left to right, atmospheric haze. Sky: oxblood gradient into charcoal.
- **Center (safe zone):** wordmark "HISTORY WITHOUT WALLS" in Cinzel 700, parchment with a faint gold edge-glow.
- **Beneath wordmark:** *"The walls are down. History, as it actually was."* in Inter Light, parchment at 80% opacity.
- **One line below:** *"New episodes every Sunday."* in manuscript gold, letter-spaced.
- **Bottom edge:** subtle vignette so the wordmark survives on mobile crops.

Stored as `assets/banner.png`.

---

## 6. Thumbnail system

**Dimensions:** 1280×720 (16:9). Target file size: <100 KB after JPG compression.

**Grid:**
```
+--------------------+----------------------------+
| 60%  (left)        | 40%  (right)               |
|                    |                            |
| big bold caption   | dramatic AI hero image     |
| 3–5 words MAX      | (a single subject:         |
| parchment/aged-gold|  city, ruin, figure, fire) |
| heavy black stroke |                            |
|                    |                            |
| small logo top-left| gold ribbon bottom-right   |
| (60px circle)      | "HISTORY WITHOUT WALLS"    |
+--------------------+----------------------------+
```

**Rules:**
- One subject in the hero image. Never collage.
- Headline ≤5 words. Caps. Sans-serif Black (Inter/Geist 900).
- Color of headline: parchment for neutral, aged gold for "WOW" episodes (single-event disasters, "lost" cities).
- Stroke: 8 px solid charcoal, then 4 px gold inner stroke on the "loud" word.
- Use the brand's *existing* `compose_thumbnails.py` — add a `history` profile keyed to these colors.

**Headline patterns that work** (from competitor analysis):
- `BURIED IN 18 HOURS`
- `NOBODY KNOWS WHO BUILT IT`
- `ROME'S GREATEST RIVAL`
- `5,000 YEARS IN 25 MINUTES`
- `THE CITY THAT VANISHED`

Stored as `assets/thumbnail_template.png` (the empty template) and per-episode in `out/NN_topic/NN_topic.thumb.png`.

---

## 7. Narrator voice (ElevenLabs)

| Property | Spec |
|---|---|
| **Default voice** | **Daniel** (British, BBC documentary) — primary |
| **Alt voice** | Adam (American, deep neutral) — for US-event episodes (Galveston, Las Vegas, etc.) |
| **Stability** | 0.42 |
| **Similarity boost** | 0.78 |
| **Style** | 0.10 (very low — we want measured, not theatrical) |
| **Use speaker boost** | true |
| **Output format** | 44.1 kHz / 192 kbps MP3 (then convert to 48 kHz WAV for assembly) |

**Pronunciation overrides** to script up-front (ElevenLabs supports SSML/IPA):
- Nineveh: `NIN-uh-vuh`
- Tenochtitlán: `teh-noch-TIT-lahn`
- Constantinople: `kon-stan-tih-NOH-pul`
- Carthage: `KAR-thij`
- Mohenjo-daro: `mo-HEN-jo DAH-ro`

---

## 8. Visual reconstruction style (Flux / image-gen)

**Global style sting** — prepended to *every* Flux 1.1 Pro prompt:

```
cinematic 35mm photograph, oil-painting realism, golden hour,
volumetric haze, soft rim light, muted oxblood-and-cream palette,
deep negative space, atmospheric perspective, painterly brushwork,
no text, no watermark, no people facing camera
```

**Per-episode style refinement:** add 1 line of period/place specifier, e.g.:
- *Carthage:* `Phoenician maritime city, sandstone, harbour at dusk, 200 BC`
- *Pompeii:* `Roman provincial town, volcanic ash, terracotta roof tiles, 79 AD`
- *Constantinople:* `Byzantine mosaics, gold domes, Theodosian walls, sea fog`

**Negative prompts** to maintain:
```
no modern objects, no cars, no plastic, no neon, no text, no logos,
no watermarks, no extra fingers, no warped architecture, no smiling people
```

**Aspect ratios:**
- Video stills: `--ar 16:9`
- Thumbnails: `--ar 16:9` (cropped to 60/40 layout in post)
- Vertical for Shorts re-cuts: render fresh at `--ar 9:16` rather than crop

---

## 9. Editorial principles

These are the rules every script must pass before voiceover is rendered:

1. **One thesis, one episode.** "The history of X" needs a thesis ("Carthage was Rome's mirror, not its enemy"), not just a chronology.
2. **Primary source per claim.** Every factual claim needs a citable source in the description. Wikipedia is acceptable as a *pointer* to the underlying source, never as the source itself.
3. **No conspiracy framing.** "What they don't want you to know" is banned. We're a documentary, not a YouTuber.
4. **Acknowledge uncertainty.** When the historical record is contested, say so on-camera: *"Historians disagree about…"*
5. **No AI hallucinations on names + dates.** All proper nouns and dates get a manual fact-check pass against Wikipedia + one other source after script generation.
6. **AI disclosure in every description.** Required by YouTube policy and good faith with viewers. See `channel_setup/ai_disclosure.md`.

---

## 10. File naming conventions

| Asset | Pattern | Example |
|---|---|---|
| Script | `scripts/NN_topic.md` | `scripts/01_carthage.md` |
| Episode output dir | `out/NN_topic/` | `out/01_carthage/` |
| Final video | `out/NN_topic/NN_topic.mp4` | `out/01_carthage/01_carthage.mp4` |
| Thumbnail | `out/NN_topic/NN_topic.thumb.png` | `out/01_carthage/01_carthage.thumb.png` |
| Posting kit | `out/NN_topic/NN_topic.posting_kit.txt` | `out/01_carthage/01_carthage.posting_kit.txt` |
| Narration | `out/NN_topic/narration.wav` | |
| Storyboard | `out/NN_topic/scenes.json` | |
| Stills | `out/NN_topic/stills/scene_NNN.png` | `out/01_carthage/stills/scene_042.png` |

Topic slugs: lowercase, ASCII, hyphenated. `tenochtitlan` not `tenochtitlán`.

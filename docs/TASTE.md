# VE Visual DNA & Taste Laws

Single source of truth for visual quality across 3D explainers, 2D motion, and talking-head edits (consolidates `USER_TASTE_GUIDE`, `USER_TASTE_AND_DNA_LAWS`, and `VISUAL_DNA_ARCHITECTURE`).

## 1. Architectural & Structural Fidelity
- **Clean daylight studio**: warm off-white cyclorama (`#f3f0e9`), soft key light + hemisphere fill, grounded contact shadows. No neon-on-black or muddy gray renders.
- **Real structural anatomy**: columns, slabs, perimeter beams, shear core, recessed glazing, parapets, gussets, bolts, and rebar cages — never bare primitive boxes.
- **Color-coded force hierarchy**:
  - Compression / danger: `#e6513b` (warm coral-red)
  - Tension: `#168ad5` (structural blue)
  - Restraint / retrofit: `#008974` (engineering teal)
  - Load / highlight: `#f59e0b` (amber)
  - Neutral concrete / slab / steel: `#d8d2c6`, `#cbc4b6`, `#2f4858`

## 2. Camera & Framing (9:16 Vertical — 1080×1920)
- **Vertical safe zones**: top 0–16% reserved for beat title; middle 16–75% is the 3D hero zone; bottom 75–100% reserved for Persian subtitles.
- **Zero manual coordinates**: always use `grammar` + `target` (`establish`, `inspect`, `orbit`, `macro`, `plan`, `cutaway`).
- **One idea per shot**: 2.5–6.0 seconds per shot; continuous motion (no frozen pictures > 1.0 s).

## 3. Motion & Cues
- **Always explain cause → effect**: remove/load element first, then animate deflection (`deflect`), twist (`twist`), or force flow (`grow`), then reveal retrofit (`assemble`).
- **Restraint on blinks**: keep `blink` frequency <= 3.0 Hz; avoid visual noise or simultaneous competing alerts.
- **Deterministic frames**: every frame must be a pure function of frame index (no `Math.random`, no wall-clock timers).

## 4. Persian Typography & Overlays
- **RTL first**: Vazirmatn / Pinar Persian fonts, proper shaping, clean margins, max 1–2 concise lines per subtitle, reading speed within `doctor` limits.
- **Anchor-driven chips**: attach callout chips to 3D `anchor` names, never hardcoded screen pixels.
- **Text-safe caching**: editing titles, subtitles, or chips re-encodes overlays without re-rendering 3D frames.

## 5. Verification Before Delivery
- Run `film doctor` (all 3 levels — zero errors, zero `SKIPPED`) and `film sheet` before final render or ZIP packaging.
- On cloud Three.js renders, deliver a fast preview first and state estimated render time before full 1080p render.

## 6. First-Principles Quality (Zero Legacy Examples)
- Legacy demo projects are intentionally removed from `projects/` so agents do not anchor on early-version visual standards.
- Treat `projects/_template` strictly as a structural skeleton and `sdk/tests/fixtures/` strictly as automated test data — never as an artistic ceiling.
- Aim every new production at broadcast/cinema clarity, rich physical detail, purposeful motion, and clean typography from first principles.

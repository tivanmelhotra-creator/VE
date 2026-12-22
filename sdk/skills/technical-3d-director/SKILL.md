---
name: technical-3d-director
description: Mandatory production skill for directing pro-grade 9:16 Persian/English 3D technical, architectural, and engineering explainer videos in VE (pure Three.js + CPU, no Blender/GPU). Enforces architectural detailing, telephoto cinematography shot grammar, sleek 3D chevron force vectors, live cutaways, stress heatmaps, and zero-warning visual QA.
---

# Technical 3D Explainer Director (VE v8 Constitution)

Use this skill **every time** you plan, script, author, or upgrade a `meta.profile: "technical_explainer"` / `three_scene` video in `VE`. We NEVER settle for boxy toy-like 3D, primitive floating cones, wide-angle perspective distortion, or static dead-air camera holds.

## 1. Mandatory 5-Phase Production Workflow

1. **Engineering & Visual Storyboard First (Zero Filler)**
   - Break the topic into **5–7 tight beats (3.5–6.0s each)** with **zero dead pauses** (`total ~26–36s` for a punchy Reel, or `45–65s` for a deep breakdown).
   - Every beat must answer **one clear engineering question** visually (e.g., *Hook / Scale → Cutaway Reveal → Force Path → Structural Comparison → Failure Mode + Fix → Connection Macro → System Closure*).
   - Keep Persian narration lines crisp (6–12 words per slot) so captions stay readable in 1–2 short lines without crowding the 3D subject.

2. **Cinematography & Lens Discipline (`camera.fit.preset`)**
   - **NEVER use wide-angle FOV (`>= 42°`)** on architectural buildings or structural elevations—it makes structures look like miniature toys. Use **telephoto / architectural lenses (`24°–32°`)**.
   - Pick the exact camera grammar for each beat's teaching goal:
     | Beat Purpose | `camera.fit.preset` | Lens / Framing Rule |
     |---|---|---|
     | Full building hook / scale establishment | `"hero_establishing"` | Low monumental 3/4 (`el: 9–11°`, `fov: 28°`), full height visible, gentle continuous orbit (`az: 34°→20°`). |
     | Exposing hidden interior (truss behind facade) | `"cutaway_reveal"` | Push-in (`zoom: 1.16→1.0`, `out_cubic`) timed with live `clipOffset` + `peel` so the camera glides right into the revealed structure. |
     | Tension / compression / comparison diagram | `"elevation_clean"` | Near-orthographic front view (`az: 0–6°`, `el: 3–5°`, `fov: 24°`) so chords, dimensions, and force chevrons read cleanly with zero skew. |
     | Buckling + horizontal bracing lock-in | `"top_oblique"` | Elevated 3/4 (`el: 26–32°`, `fov: 30°`) so both the lateral buckle curve AND the horizontal X-bracing plane are unmistakably legible. |
     | Anchor bolts, baseplate uplift, concrete rebar | `"macro_detail"` | Tight 3/4 macro (`el: 16–20°`, `fov: 28°`, `zoom: 1.18→1.02`) with tight `studio.radius` (`3.5–4.5`) for crisp contact shadows. |
   - **Never leave a camera frozen** for more than `0.4s`—always give subtle continuous parallax (`azimuth` drift or `zoom` push) using kinetic easings (`out_cubic`, `in_out_cubic`, `out_expo`).

3. **Architectural & Structural Detailing Law (No Toy Boxes)**
   - For new work use `"version": 8` and `"shadowSize": 512` (production proof; use `1024` only when macro detail warrants the CPU cost).
   - On `building` nodes, ALWAYS set `"detail": "architectural"`, `"spandrel": true`, `"scaleFigure": true` so every structure has a roof parapet + coping, penthouse core, HVAC units, recessed glass panes behind anodized mullions, transoms, louvers, column baseplates, truss gusset plates, sidewalk plinth, and human-scale silhouette.
   - On `truss` nodes, set `"gussets": true`.
   - On `member` plate girders, set `"profile": "i"`, `"stiffeners": 6` (or `8`).
   - On `connection` nodes showing anchorage/foundations, set `"rebar": true` and slice `base.pad` open with live `clipOffset` so the internal rebar cage and embedded J-hook anchor bolts are revealed!
   - On custom or non-building structures, pair built-in builders with a trusted local `three_scene.script` `.mjs` module (importing `three` and `/kit.mjs`) whenever domain-specific mechanical/architectural geometry is needed.

4. **Pro Force-Vector, Dimension & Color Design**
   - **NEVER use `flow` with `style: "cone"`** for hero load paths. Always use **`"style": "chevron"`, `"rail": true`** (beveled 3D extruded chevrons gliding along a luminous translucent guide rail).
   - On standalone `arrow` nodes, always use **`"style": "pro"`** (faceted shaft + luminous collar ring).
   - Add **`type: "dimension"`** 3D architectural dimension brackets (`a`, `b`, `offset`) with animated `progress` whenever quoting a span, cantilever length, or depth (e.g., `۵ متر کنسول`, `ارتفاع ۲٫۵ متر`).
   - **Color discipline**: Use `"studio": {"preset": "arch_editorial", "grid": true}` for bright architectural storytelling, or `"dark_engineering"` for high-contrast failure/stress beats. Reserve saturated semantic accents strictly for engineering meaning:
     - Tension: `#0ea5e9` / `#168ad5` (cobalt blue)
     - Compression / Overload: `#e11d48` / `#e6513b` (crimson) + animated `stress: 0→0.9` heatmap
     - Restraint / Fix: `#10b981` / `#008974` (emerald)
     - Structural steel: `#364556` (deep slate), Transfer truss: `#d4942a` (architectural gold)

5. **Mandatory Pre-Render Verification Loop (Never Skip)**
   ```bash
   cd sdk
   node --test mograph/three_scene/selftest.mjs                    # 32/32 Node and SwiftShader tests must pass
   python3 -m mograph.pro lint ../projects/<p>/edit.json           # must say: lint clean ✓
   python3 -m mograph.pro scene-sheet ../projects/<p>/edit.json -o ../projects/<p>/out/sheet.jpg
   # Inspect sheet.jpg visually: ZERO occluded anchors, ZERO text/tag overlap, crisp framing!
   python3 -m mograph.pro render ../projects/<p>/edit.json --profile web -j 2 --chunk 5
   ```
   - Never deliver a video if `scene-sheet` reports any `anchor occluded` or `out of frame` warning, or if titles/tags overlap the 3D subject.

## 6. Architectural & Construction Site Foundation

All architectural and construction geometry, finishes, and lighting are generated locally with deterministic CPU rendering:
- **Procedural Architectural PBR Finishes (`finish`)**: `concrete` (board-formed seam grain), `brick` (running-bond masonry + mortar bump), `stone` (coursed ashlar stone + bump), `wood` (architectural timber slats), `soil` (excavated earth/gravel), `asphalt` (urban street paving), and `steel`. Works on `box`, `wall`, and `column`.
- **Realistic Buildings (`detail: "architectural"`, `trees: true`, `scaleFigure: true`)**: Automatically adds warm-lit interior room cores & lobby glow, entrance canopy, stone podium piers, warm timber soffit under cantilevers, cantilevered glass balconies, dark-steel fascia bands, asphalt street apron, sidewalk curb, architectural site trees, and a high-vis site worker under the cantilever.
- **Architectural & Construction Primitives**:
  - `type: "wall"`: Masonry/concrete/timber wall (`width`, `height`, `thickness`, `finish`, optional `rebar: true` with clippable `id.shell` + `id.rebar`).
  - `type: "column"`: Rectangular or round RC/steel/brick column (`height`, `width`, `depth`, `shape: "rect"|"round"`, `finish`, `rebar: true`, `baseplate: true`, with clippable `id.shell` + `id.rebar`).
  - `type: "site_prop"`: Ready-to-animate site context props:
    - `kind: "worker"` (`pose: "standing"|"inspecting"|"shovel"` — high-vis vest, hard hat, optional shovel)
    - `kind: "crane"` (`height`, `span`; `value` = slewing angle in radians, `progress` = trolley travel & hook drop)
    - `kind: "excavator"` (`value` = animated boom/stick/bucket digging motion)
    - `kind: "tree"` (architectural site tree)
    - `kind: "excavation"` (`size: [w, h, d]` — stepped earthen foundation pit with lean concrete blinding bed)

## 7. v7 production checklist: optics, sequencing and engineering overlays

- For new work use schema **7**. Pick a façade system (`building.cladding`) before staging; preview one backlit window bay at reading distance. Preserve recesses, roof silhouettes and visible room depth. `alabaster` is a neutral studio without distance fog; set `studio.exposure` so a white slab and a pale stair still have distinct edges. Use 24–30° for architectural context; use true `camera.ortho: true` plus `axonometric` for construction and matched component comparisons.
- On a v7 4D shot, block in formwork/shoring, expose steel, advance `pour`, transition `cure`, then animate the stair’s `progress` from 1 to 0: retract the shoring, slide the side boards out, then lower and remove the soffit. Use lime only for the active fill. Hold the camera scale while comparing phases, and show at least one intermediate state. Provide legible seats and landings; these templates are illustrative, never reinforcement schedules.
- Use `pool` for thick acrylic and animated tinted water, `bearing` for PTFE slip, and `glass_panel` for a transmitted pane with the head/slip and crack states separately keyed. Use similar framing for fixed and slotted joints. Use `building.roofOpening` where a bridge enters the parapet, and keep glazing crack cues on the +Z face. Three.js transmission is screen-space; limit overlapping translucent layers and verify optics at final output size.
- When demonstrating torsion, show gold CM and blue CR, label exaggeration when relevant, and rotate with `arc_arrow` about the actual teaching pivot. Use `diagram` as a conceptual parabolic moment overlay, not as a computed response. Keep strength/failure claims separate from the art direction.
- Run the full Node/SwiftShader test suite, `pro lint`, and `pro scene-sheet` on early and late states (12 frames for the six-shot v7 proof). Review the active anchor report *and* the storyboard. An automated pass doesn't validate geometry/label readability, light balance, Persian typography or narration. See `sdk/THREE_SCENE_GUIDE.md` for syntax and `projects/structural/edit_arch_v7.json` for the repeatable offline example.

## 8. v8 Anti-Slideshow, Localized Cutaway & Visual Focus Laws (MANDATORY)

Every v8 architectural/structural explainer MUST obey these 7 hard production laws. Violating them creates confusing, lifeless slideshows:

1. **Zero Static Slides (Mandatory Continuous Motion):**
   - Never leave `update()` empty or hold a shot frozen for 5–16 seconds.
   - Every shot lasting `>= 2.5s` MUST animate BOTH **the 3D subject** (e.g., removing/dissolving a column, deflecting a cantilever beam, assembling rebar/jackets/bracing, flowing chevron load paths, creeping slabs, or pulsing highlights) AND **the camera** (smooth push-in, gentle orbit, or close-up tracking).
   - `pro lint` on `version: 8` automatically flags static shots with zero camera/track motion.

2. **Localized Cutaways Only (NO Full Building White-Out):**
   - **NEVER** nuke the entire facade (`facade.visible = false`) or turn the entire building into washed-out milky semi-transparent white on a cream background—the viewer immediately loses spatial orientation and contrast.
   - Keep **70–80% of the building solid and recognizable** with its real materials (optionally softening context with `dim: 0.45–0.65`) and open, peel, or ghost **ONLY the active corner/structural bay** being discussed.

3. **Color-Coded Emissive Focus & Blinking Pulse (`focus`, `focusRole`, `focusPulse`):**
   - Never leave active and inactive structural members the same dull gray.
   - Use `focus` (`0..1`), `focusRole` (`"danger"` crimson, `"warning"` amber, `"solution"` emerald green, `"tension"` cobalt blue), and `focusPulse` (`1.5–3.0` Hz) — or `kit.pulseEmissive(mesh, 'danger'|'solution', t)` in custom scripts — so the target column, beam, or reinforcement visibly lights up and pulses to direct the viewer's eye immediately.

4. **Mandatory Shot-Scale Variety & True Close-Ups (`close_up` / `macro_detail`):**
   - Never keep 5–7 consecutive shots at the exact same distant full-building framing.
   - Alternate framing across beats: `hero_establishing` (wide) → push-in to active corner → tight `close_up` (`zoom: 1.45`) or `macro_detail` on columns/beams/rebar/glazing joints → `top_oblique` or orbit to opposite face.

5. **Eye-Friendly Studio Floor (`arch_checker` / `gridStyle: "checker"`):**
   - Prefer `"studio": {"preset": "arch_checker"}` (or `grid: true, gridStyle: "checker" | "drafting"`) so pale concrete slabs and glass stand out comfortably against a soft matte architectural checkerboard floor instead of blinding flat white.

6. **Non-Clipping Floating Annotations (`kit.floatingPin`, `kit.offsetArcRibbon`):**
   - Pins (like CM/CR markers) and curved force ribbons are **floating diagram overlays**, NOT building parts. Never glue pins into walls or let curved arrows slice through slabs/balconies.
   - Use `kit.floatingPin(...)` (hovering clearly above/outside geometry with a slim leader stem) and `kit.offsetArcRibbon(...)` (orbiting outside the building envelope with clear margin).

7. **Moving-Assembly Rigging Hygiene & Chained Reference Continuity:**
   - Parent all hardware (bolts, plates, channels) that belong to a moving/creeping slab directly to that moving group so bolts never detach and float in mid-air.
   - When working from user-supplied chained reference images (`1..N`), treat them as **animated lookdev targets of ONE continuous 3D world**, never as frozen slides to copy statically.
   - Use `glass_panel.headMode: "fixed"` and `"sliding"` for an explicit A/B: animate the slab-side assembly with `value`, the fixed pane with `crack`, and verify that the captive glazing pin does not follow the slab. Use `kit.deflectingPlate` for time-addressable plate geometry; make displacement vanish at intact support edges.
   - In `three_scene.script`, put transforms in `update` and mutable material overrides (e.g. `kit.pulseEmissive`) in `afterPaint(t, state)`. Isolate those source materials from context geometry. Scripts must produce the same state when sampled in any order.
   - Review the first usable, midpoint and last usable frame of each beat in `pro scene-sheet` before a final render. Measure retained façade bays in model space (the corner proof retains 60/80), not by counting pixels in a close-up. Exaggerated deflection and fracture cues are illustration, not analysis.


## VE Technical v9 — Studio-Grade Architectural Standards (Mandatory)
- **Studio Preset**: Use `studio: { preset: "arch_studio" }` (3-point warm/cool studio lighting + subtle drafting grid + 1024 shadow map + 128 PMREM reflections).
- **Never Build Toy Primitives**: NEVER use flat `BoxGeometry` for rebar or steel column jackets. Always use:
  - `kit.rebarCage(parent, opts)` for cylindrical deformed steel bars + rounded `TubeGeometry` closed stirrups (`خاموت`) in realistic metallic steel (`kit.rebarSteelMaterial`).
  - `kit.steelJacket(parent, opts)` for bolted L-angle corner profiles + horizontal batten plates + hex bolts (`kit.brushedSteelMaterial`).
  - `kit.archConcreteMaterial()`, `kit.archWoodMaterial()`, `kit.archGlassMaterial()` for architectural surfaces.
- **Collision-Free Annotations**: Always use `kit.elevatedFlow(parent, { points, surfaceY, clearance: 0.28 })` so load arrows NEVER clip or sink inside concrete slabs.
- **Unmistakable Semantic Focus**: Use `kit.cornerHighlightRig(parent, opts)` + unobstructed glazing peel/recess so narrated columns blink clearly from frame 1.
- **Zero-Crop Auto-Framing**: Use `kit.frameBox(camera, targetOrArray, { azimuth, elevation, fov, padding: [0.08, 0.18, 0.08, 0.22] })` to guarantee every narrated structural element fits 100% inside the 9:16 safe zone.
- **Macro Glazing Detail**: Use `kit.glazingHeadDetail(parent, { mode: "rigid" | "sliding" })` for slab-creep vs deflection-head slip-joint (`درز لغزشی`) comparisons.

## Hybrid 3D (Sculta + headless Blender)
For film-quality architecture, .blend/.fbx hand-off or bolted hardware, use `sdk/mograph/blender/README.md`:
build parts with `mograph.sculta.build`, author `projects/<name>/film.json` + `scene.py`, run `python3 -m mograph.film doctor`,
then inspect a contact sheet frame by frame before any full render. Three.js v9 remains the light engine.

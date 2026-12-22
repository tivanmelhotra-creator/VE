# VE — read this first. It replaces every other "start here" file.

## Step 0 — ask the user exactly this, before any work
"Where will this video be rendered?
 A) In the cloud / agent sandbox → Three.js   B) On your Windows PC → Blender, delivered as a ZIP"
Write the answer to `film.json` → `meta.engine` (`"three"` or `"blender"`). Never switch engine later without asking.

## The only workflow for 3D explainers
1. `PYTHONPATH=sdk python3 -m mograph.film new <id>`   (copies `projects/_template`)
2. Fill `beats` and `subs` from the narration.         `SKILLS/01-story.md`
3. Choose declarative blocks in `world.blocks`.        `SKILLS/02-blocks.md`
4. Give each sentence one shot grammar.                `SKILLS/03-shots.md`
5. Add `cues` so something always moves.               `SKILLS/04-motion.md`
6. `PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id>` — fix every error using its `fix` text.
7. `PYTHONPATH=sdk python3 -m mograph.film sheet projects/<id>` — inspect every tile; `SKILLS/05-review.md`
8. Draft render → user approval → full render / ZIP.   `SKILLS/06-render.md`

## Editable vs locked paths
- **You may edit:** `projects/<id>/film.json`, `projects/<id>/timing.json`, `projects/<id>/assets/`
- **You may not edit:** `sdk/**` (unless the user explicitly asks for an engine task: `SKILLS/07-engine.md`)

## Hard rules
- Never type a camera position, rotation, or lens manually. Use a `grammar` and a `target`.
- Never type a chip's pixel position. Use an `anchor` (e.g. `tower.cr`, `load_arrow.tail`).
- Never raise a `ve_doctor` limit or skip a level to get a pass.
- Never write "done" with doctor errors or `SKIPPED` levels. Report them honestly.
- If the same doctor error survives 3 attempts, stop and show the user the finding.
- Do not copy content from `projects/_template` or `projects/corner_column`; `film new <id>` strips `"template": true`.
- Talking-head / 2D footage editing is a different product: see `AGENT_INDEX.md`.

# VE — read this first. It replaces every other "start here" file.

## Step 0 — ask the user exactly this, before any work
"Where will this video be rendered?
 A) In the cloud / agent sandbox → Three.js (`--engine three`)
 B) On your Windows PC → Blender, delivered as a ZIP (`--engine blender`)"
Write the answer to `film.json` → `meta.engine` (`"three"` or `"blender"`). Never switch engine later without asking.

- If A (`--engine three`): create preview, show user, state estimated render time before full render.
- If B (`--engine blender`): pass doctor → `film package` → tell user to Extract ZIP, run `run_render.bat`, start with Preview, and send `feedback_for_agent.zip` if changes are needed.

## The only workflow for 3D explainers
1. `PYTHONPATH=sdk python3 -m mograph.film new <id> --engine three` (or `--engine blender`)
2. Fill `beats` and `subs` from narration.         `SKILLS/01-story.md`
3. Choose declarative blocks in `world.blocks`.    `SKILLS/02-blocks.md`
4. Give each sentence one shot grammar.            `SKILLS/03-shots.md`
5. Add `cues` so something always moves.           `SKILLS/04-motion.md`
6. `PYTHONPATH=sdk python3 -m mograph.film doctor projects/<id>` — fix every error using its `fix` text.
7. `PYTHONPATH=sdk python3 -m mograph.film sheet projects/<id>` — inspect every tile; `SKILLS/05-review.md`
   If the user gave reference images: put them in `projects/<id>/assets/refs/` (name them by shot id) and loop
   `ref-points`, then `match-refs`, until it prints PASS (`SKILLS/05-review.md`). Do not call the model done before that.
   A front elevation or orthographic sheet is measured first with `film skeleton` (`SKILLS/05-review.md`).
8. Draft render → user approval → full render / ZIP. `SKILLS/06-render.md`

**Lost at any step?** `PYTHONPATH=sdk python3 -m mograph.film next projects/<id>` prints the one next action.

## Finding tools & visual taste
- Never open `sdk/TOOLS_INDEX.md` in full. Search it via: `PYTHONPATH=sdk python3 -m mograph.tools find "<query>"`
- Visual DNA & taste laws: `docs/TASTE.md`
- Talking-head / 2D footage editing: see `AGENT_INDEX.md`

## Editable vs locked paths
- **You may edit:** `projects/<id>/film.json`, `projects/<id>/timing.json`, `projects/<id>/assets/`
- **You may not edit:** `sdk/**` (unless the user explicitly asks for an engine task: `SKILLS/07-engine.md`)

## Hard rules
- Never type a camera position, rotation, or lens manually. Use a `grammar` and a `target`.
- Never type a chip's pixel position. Use an `anchor` (e.g. `tower.cr`, `load_arrow.tail`).
- Never raise a `ve_doctor` limit or skip a level to get a pass.
- Never write "done" with doctor errors or `SKIPPED` levels. Report them honestly.
- If the same doctor error survives 3 attempts, stop and show the user the finding.
- **No legacy examples / first-principles bar:** `projects/` intentionally contains no old demo projects so agents never anchor on early-version samples.
- Never copy content from `projects/_template` or treat `sdk/tests/fixtures/` as a visual quality ceiling; build every project from first principles to full production cinema/engineering quality.

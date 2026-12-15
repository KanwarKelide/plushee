# Codebase Architecture: plushee

> Derived from: the repo before its first commit · Last verified: 2026-12-10
> 2026-12-14: renamed to plushee; gallery and skill paths updated (Plan 4).
> Refresh: once git exists, stamp `git rev-parse --short HEAD` here. If it matches, trust this; else
> `git diff --name-only <marker>..HEAD` and update only affected sections.
> **Status: greenfield.** Most of this doc is the *target grain* set by ADR 0001, marked **[target]**.
> Only the items marked **[exists]** are real code today.

## Contents
- Architectural style & layering
- Design patterns in use
- Conventions
- Key abstractions & extension points
- Module / boundary map
- Load-bearing tech debt
- Prior-art index

## Architectural style & layering
**[exists]** Three things:
- `prototypes/look-test/index.html`: a single-file 275-line script on three.js r149 UMD from a CDN (line 98).
- `.claude/skills/ip-as-logo/`: a vendored third-party skill (MIT), recorded in `skills-lock.json` (copy mode, commit 6e808f3).
- `docs/architecture/`: this doc, the manifest, the ADRs.

**[target]** One public repo (KanwarKelide), polyglot, three layers with one contract between them:
1. **Runtime (TypeScript, npm):** a framework-free `MascotEngine` (three.js) plus a thin React `<Mascot>` wrapper. It runs in users' browsers. No network calls at runtime other than loading the user's own GLB.
2. **Asset contract:** a GLB with a `plushee` extras block (contract v1). It is the only interface between generation and runtime. A canonical validator ships in the npm package.
3. **Generation (Python/uv):** a stage pipeline imported by two runners. The Kaggle notebook is the maintainer's batch run for templates; the HF ZeroGPU Gradio Space serves custom generation after launch. Node CLI tools (gltf-transform, the validator) run as the last stages.

The skill and the CLI are a thin front door over (1) and (3). The skill is agent instructions; the CLI is `plushee add | list | validate` (`generate` later).

## Design patterns in use
- **[exists] Procedural mascot + coded motion in one closure** (`prototypes/look-test/index.html:162-245`, `makeMascot`):
  - a group hierarchy `root → hop → sq (squash) → upper (tilt pivot) → U`;
  - spring squash `M.sv += (-170*(M.s-tgt) - 11*M.sv)*dt` with volume kept by scaling `(1/√s, s, 1/√s)`;
  - damped look-at `yaw += (ty-yaw)*(1-exp(-dt*6))`;
  - random blink with a 25% chance of a double blink;
  - state-driven expression switches;
  - error tint lerped onto the body colour.
- **[exists] Material presets as factories** (`index.html:150`, `mat(kind, hex)`): toon / plush (sheen + coded fuzz normal map) / clay / vinyl (clearcoat). The textures come from `heights()` + `normalTex()` (`:134-146`); there are no image files.
- **[exists] Procedural environment** (`index.html:~117-121`): a PMREM generated from an in-code "room" scene, so there's no HDR download.
- **[target] Pure motion core + imperative renderer:**
  - the state machine, springs, blink scheduler and gaze maths are pure functions of `(state, dt, inputs)`, unit-testable;
  - the three.js layer only applies the outputs to the scene graph.
- **[target] Contract-first assets:** the runtime never assumes geometry. Face, eyes and mouth are procedural meshes placed at contract anchors (generalising the hard-coded coordinates at `index.html:172-178`).
- **[target] Stage pipeline:** each generation stage is a pure function `in → out` with a typed artefact. GPU stages are isolated so each can be wrapped in its own `@spaces.GPU(duration=…)`.

## Conventions
**[target]** From the maintainer's defaults; no repo code contradicts them yet.
- **TypeScript:** strict; pnpm workspaces; ESM only; `three` and `react` as **peer** dependencies. No other runtime deps without an ADR note.
- **Python:** 3.12, uv, Ruff, Pydantic v2 for stage artefacts and config; pytest.
- **Naming:** packages kebab-case; TS files kebab-case; classes PascalCase (`MascotEngine`); the React component is `Mascot`; the GLB extras key is `plushee`; mascot files are `<name>.glb` in kebab-case.
- **Errors:** the runtime **never throws into the host app**. Load or contract failures fall back to a procedural placeholder mascot plus one `console.warn` with a stable code (`PLUSHEE_CONTRACT_MISMATCH`, `PLUSHEE_LOAD_FAILED`, `PLUSHEE_WEBGL_UNAVAILABLE`). The CLI exits non-zero with a human message. Pipeline stages raise typed exceptions that the runner turns into user-facing messages (quota, NSFW, no-mascot-found).
- **Testing:** vitest for the motion core and validator (fixture GLBs in `packages/plushee/test/fixtures/`); pytest for the CPU pipeline stages (fixture PNGs). GPU stages are tested only on Kaggle with the spike notebook.
- **Commits/branches:** conventional commits, `<type>/<short-name>`, PRs, squash-merge, never push main.
- **Licensing:** MIT repo. Every model weight and dependency is listed in `LICENSES.md` with its licence; CI fails on a non-allowlisted licence.

## Key abstractions & extension points
**[target]**
- **`MascotContract` (v1):** the `body` node's extras `plushee` (single-primitive mesh; no `extensionsRequired`; ADR 0001 Revision 2026-12-10) = `{contract:1, name, palette:{a,b}, height, pivot:[x,y,z], eyes:[{pos,normal,radius}×2], mouth:{pos,normal}, cheeks?:[{pos,normal}×2]}`, plus a `body` mesh with `POSITION`, `NORMAL`, `TEXCOORD_0` and a `_REGION` vertex attribute (0 = colour a, 1 = colour b). New contract fields are additive. A breaking change bumps `contract`.
- **`MascotEngine`:** `load(src)`, `setState(s)`, `setMaterial(preset)`, `setPalette(p)`, `setLookTarget(mode)`, `dispose()`. A web component (deferred) and a Vue/Svelte wrapper (deferred) are thin shells over it.
- **Material preset registry:** `presets: Record<'plush'|'vinyl', (palette, region) => Material[]>`. Adding a preset (toon, clay are deferred) means one registry entry.
- **State registry:** `idle | loading | error | success` in v1. Event hooks (`react('wave')`) are deferred and would extend the same motion core.
- **Pipeline stage interfaces:** `TextToImage`, `ShapeFromImage` (TripoSG default; TRELLIS v1 allowed as an alternative), `Prep2D`, `MeshCleanup`, `RegionAndUV`, `EyeAnchors`, `ExportGLB`. A better model slots in behind its interface without touching the contract.

## Module / boundary map
**[target]**

| Path | Responsibility | Ships to |
|---|---|---|
| `packages/plushee/` | `MascotEngine`, React `Mascot`, presets, motion core, contract types + `validate`, CLI bin (`add`, `list`, `validate`; `generate` later) | npm |
| `templates/` | ~12 template GLBs + `index.json` (name, tags, description, default palette) | GitHub Release asset + jsDelivr (dev-time copy only) |
| `skills/plushee/SKILL.md` | Agent front door: pick/recolour a template or generate, wire `<Mascot>` with state | `npx skills add KanwarKelide/plushee` |
| `pipeline/` | Python stage package (uv) | imported by notebook + Space |
| `notebooks/kaggle/` | Batch template generation + model spike | Kaggle (maintainer) |
| `space/` | Gradio app, one `@spaces.GPU` per GPU stage | HF ZeroGPU (fast follow) |
| `apps/gallery/` | Static Vite gallery; `stage.html` + `scripts/capture.mjs` capture thumbnails and frames; `scripts/make_gif.py` makes the hero GIF (locally, Pillow) | GitHub Pages |
| `prototypes/` | Throwaway evidence; not built, not published | — |
| `.claude/skills/ip-as-logo/` | Vendored dev-time reference; **never** published as part of our skill | — |

## Load-bearing tech debt
- **`prototypes/look-test/index.html:104`** uses `THREE.ColorManagement.legacyMode`, which is removed in current three.js (replaced by `ColorManagement.enabled`, default on). Port the colour handling; don't copy it.
- **`index.html:98`** uses r149 UMD from a CDN. The runtime must use the ESM `three` peer dependency. UMD builds were dropped after r160.
- **`index.html:192-245`**: motion, expression and rendering are fused in one closure, so none of it is testable. Split it into the pure core before extending.
- **`index.html:172-178`**: face part positions are hard-coded for the procedural body. Generated meshes require contract anchors.
- **`index.html:103`**: `prefers-reduced-motion` is read once with no change listener.
- **`index.html:134-146`**: coded textures are generated on the main thread at module load (256² × octaves). Cache once per page and consider generating lazily.
- **No UVs from shape-only image-to-3D:** the plush fuzz normal map needs `TEXCOORD_0`, so the pipeline must write UVs (see ADR 0001).
- **ip-as-logo composition rules** (`.claude/skills/ip-as-logo/SKILL.md`, "Shape language and composition") demand a lower-left, cropped, square framing. That is wrong for image-to-3D input, which needs front-facing, centred, uncropped, full body. Reuse only its simplicity and colour rules.
- **Environment:** the dev laptop has no CUDA and its local ffmpeg binaries are 0-byte. All ML runs on Kaggle/HF, and GIF capture runs on GitHub runners.

## Prior-art index
- **Coded mascot motion + presets:** `prototypes/look-test/index.html` (plush + vinyl picked on 2026-12-10). The strongest prior for the runtime.
- **2D mascot style rules:** `.claude/skills/ip-as-logo/SKILL.md` (simplicity budget, 2 character colours + background, readable at 32×32).
- **External:**
  - page-mascot (2D cursor component, npm, 1.4k stars): the DX bar for `npm i` → works;
  - plush-mascot-skill (SDF + 17-joint skin, three.js): a CPU fallback path if image-to-3D fails the spike;
  - Prior use of Kaggle as a free GPU and GitHub Actions as free CI.

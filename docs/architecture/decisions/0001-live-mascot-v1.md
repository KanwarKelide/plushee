# ADR 0001: Contract-first mascots: a framework-free three.js engine with a thin React wrapper, a GLB "liveMascot" contract, and one Python stage pipeline run on free GPUs

- **Status**: Accepted
- **Date**: 2026-12-10
- **Source manifest**: docs/architecture/manifests/live-mascot-v1-scope-manifest.md
- **Deciders**: Chief Architect (automated pre-development review)

## Context
The manifest asks for a free, one-stop way to give a React app a cute, textured 3D mascot that reacts to app state, with all motion written in code. The Core Wedge is a **templates-first launch**:
- React `<Mascot />` with plush + vinyl presets;
- an asset contract + validator;
- ~12 templates Kanwar generates on Kaggle;
- a skill that picks and recolours a template;
- a gallery with a hero GIF.

Custom generation on a free HF ZeroGPU Space follows 1–2 weeks later, gated on the image→3D spike. When quota runs out, it falls back to the closest template. Outputs are private. There is no paid infrastructure, no user keys and no client telemetry.

## Discovered Code Friction
Greenfield repo: no git, no `package.json`. All findings come from the three artefacts that exist plus verified external limits.

- `prototypes/look-test/index.html:98`: three.js **r149 UMD** from a CDN. UMD builds were dropped after r160, so the runtime must use ESM `three` as a peer dependency.
- `prototypes/look-test/index.html:104`: `THREE.ColorManagement.legacyMode = false`. That API is gone in current three (`ColorManagement.enabled`). Port it, don't copy it.
- `prototypes/look-test/index.html:162-245` (`makeMascot`): the group hierarchy `root→hop→sq→upper→U`, spring squash (`:194-196`), damped gaze, blink scheduler and expression switches all live in **one closure** that also mutates three objects. It can't be unit tested. This is the prior art for the motion grammar.
- `prototypes/look-test/index.html:172-178`: eyes, mouth and cheeks sit at **hard-coded coordinates** fitted to the procedural sphere body. A generated mesh has no such knowledge, so anchors must travel with the asset.
- `prototypes/look-test/index.html:150` (`mat`) + `:134-146` (`heights`, `normalTex`): presets are factories, and plush depends on a **tiling normal map, so it requires UVs** (`TEXCOORD_0`). The body here is a `SphereGeometry` with built-in UVs.
- `prototypes/look-test/index.html:253`: one `WebGLRenderer` per stage, i.e. one WebGL context per mascot.
- `prototypes/look-test/index.html:103`: reduced motion is read once, with no listener.
- `.claude/skills/ip-as-logo/SKILL.md` ("Shape language and composition"): mandates a **lower-left, cropped, square** composition at 85–95% fill. Image-to-3D needs a front-facing, centred, uncropped full body. The rules conflict.
- `skills-lock.json`: ip-as-logo is vendored (copy mode, commit 6e808f3) as a dev-time reference. It must not end up inside our published skill.
- **External, verified 2026-12-10:**
  - ZeroGPU Spaces are **Gradio-SDK only**. GPU work goes in `@spaces.GPU(duration=…)`, default 60 s. Shorter declared durations get better queue priority, and a community report says quota is checked against the *declared* duration before running (`huggingface.co/docs/hub/spaces-zerogpu`, `discuss.huggingface.co/t/175130`).
  - The research lane recorded free caller quotas of 2 min/day anonymous and 5 min with a free login. Hardware is reported as half an RTX Pro 6000 (48 GB) in one source and H200 in another; either way it is ≥ 48 GB.
- **External:** `@react-three/fiber` v8 pairs with React 18 and v9 with React 19 (`r3f.docs.pmnd.rs/getting-started/installation`). Picking r3f splits the user base by React major.
- **External (research, 2026-12-10):**
  - TripoSG is MIT/MIT, shape only, ≈7.4–8 GB, so it fits a T4.
  - TRELLIS.2 needs ≥ 24 GB officially, and its texture path pulls in nvdiffrast (research/evaluation-only licence).
  - Shape-only outputs carry **no UVs**.
- **Environment:** the dev laptop (Ryzen 5 3500U) has no CUDA and its local ffmpeg is 0-byte, so ML and GIF capture can't run locally.

## Adversarial Review Debate
*Voiced inline. The repo is greenfield, so both voices argue from the same small set of findings above; separate agents would add little independence here.*

**Pragmatic Systems Architect:** Two options fit the evidence. **Option A:** the runtime is a framework-free `MascotEngine` over raw three.js, wrapped by a ~100-line React component. That is exactly how the prototype is built (`index.html:162-253` is raw three, no framework). **Option B:** build on react-three-fiber, so the mascot is a declarative `<group>` users can drop into their own r3f scenes. In both, the asset is a GLB, and the motion grammar from `makeMascot` gets lifted into a pure core. I lean A: it extends the prior art directly.

**Cynical Principal Critic:** Kill B outright. r3f v8 is React 18 only and v9 React 19 only. Whichever we pick, we either strand half our users or maintain two peer ranges, for a one-or-two-mascot-per-page envelope that never needs a scene graph in React. But A has its own landmine. `index.html:253` creates a renderer per mascot. Put the component in a list, or remount it on every route change in Next.js, and you leak WebGL contexts. Browsers cap them at roughly 16, after which the oldest context is lost and the user's *own* 3D canvas can die. And a mascot that kills the host app's canvas is a one-star review.

**Pragmatic Systems Architect:** Agreed on B. For contexts: one renderer per `<Mascot>` stays, because the envelope is one or two per page, but lifecycle is strict. The renderer, geometries, materials and textures are created in `useEffect`, disposed on unmount, and `renderer.forceContextLoss()` is called on dispose. Rendering pauses when the canvas is off-screen (IntersectionObserver) or the tab is hidden. That also protects the ≥ 30 fps budget on the 3500U. The coded textures from `:134-146` are generated once per page in a module cache, not per instance. SSR safety comes free, because nothing touches `window` or WebGL outside the effect, so Next.js server rendering sees an empty `<canvas>`-sized placeholder.

**Cynical Principal Critic:** Fine. Now the contract, which is the real product. You want face anchors inside the GLB, but the plush preset at `:150` needs a tiling normal map, which needs UVs, and TripoSG emits **no UVs**. So either plush silently renders as flat matte on every generated mascot, or you're about to bolt a UV unwrapper (xatlas) and its failure modes onto a pipeline that already has a 2-GPU-minute budget. Second: the region colours. Templates are "two colours", but where does the boundary between colour a and colour b come from on a mesh that has no texture? Third: you said templates ship "with the package". Twelve GLBs at up to 1 MB each is a 12 MB npm install for a mascot component. Nobody installs that twice.

**Pragmatic Systems Architect:** All three are designed around, cheaply:
- **UVs:** mascots are blobby, roughly convex shapes. The pipeline writes a **cylindrical projection UV** (`TEXCOORD_0`) on the CPU, with the seam placed at the back (−z), which the camera rarely sees. The fuzz texture tiles, so the seam is near-invisible. No xatlas, no GPU time. The contract *requires* `TEXCOORD_0`, and the validator rejects a GLB without it, so plush can never silently degrade.
- **Regions:** the 2D prep stage already k-means-snaps the front image to two character colours. We project that mask onto vertices from the front, and back-facing vertices take colour a, matching how the 2D art is read. The result is stored as a `_REGION` vertex attribute (0/1). glTF allows custom attributes prefixed with `_`. Materials are **not** stored in the file; the runtime builds the preset per region from `palette` props. That is also what makes recolouring free, and recolouring is exactly the quota-out fallback the manifest asked for.
- **Templates:** they **don't** ship in the npm package. They live in `templates/` with an `index.json` (name, tags, description, default palette) and are published as a GitHub Release asset, also reachable via jsDelivr. `live-mascot add <name>` copies one GLB into the user's `public/mascots/` at dev time. At runtime, `<Mascot name="otter">` loads `/mascots/otter.glb` from the user's own origin. The npm package stays the runtime only. There is no runtime CDN dependency, so users' CSP and privacy aren't touched.

**Cynical Principal Critic:** Then the contract is load-bearing in production apps, and contracts drift. Version 2 adds a field, a user upgrades the npm package but keeps an old GLB, or the reverse. And `extras` is the field optimisers love to strip. If gltf-transform's `simplify`/`meshopt` pass drops your `liveMascot` block, every template ships faceless. Now generation. You have the same Python stages running on Kaggle (T4, Turing, no bf16, no flash-attn) and on ZeroGPU (≥ 48 GB, Gradio-only, quota checked against *declared* duration). One monolithic `@spaces.GPU(duration=150)` call would be refused outright for an anonymous caller with a 120 s quota. And you want Node tools (gltf-transform, validator) at the end of a Python pipeline. That's two runtimes in a Kaggle image you don't control.

**Pragmatic Systems Architect:**
- **Drift:** `liveMascot.contract` is an integer. Fields are additive within a major. The runtime supports a declared range (v1: `[1,1]`). Out of range, or required anchors missing, means: render the body with the placeholder face, or the full procedural placeholder (the look-test sphere mascot) if the body is missing, plus one `console.warn('LM_CONTRACT_MISMATCH …')`. **Never throw.** That meets the manifest's "degrade safely, never crash the host app".
- **Extras stripping:** the validator runs **after** optimisation, as the final pipeline stage and again in CI over every file in `templates/`. A stripped block fails the build, not the user. gltf-transform keeps `extras` on retained nodes; we keep the anchors on the root node, which `simplify` doesn't remove. The CI check is the guarantee, not the assumption.
- **GPU budget:** each GPU stage gets its **own** `@spaces.GPU` with a tight declared duration. Text-to-image ≤ 30 s and shape-from-image ≤ 45 s are initial caps, to be measured in the spike. Everything else is CPU, outside the GPU blocks: matte, palette, eye detection, eye inpaint with plain `cv2.inpaint` (flat colours need no ML), mesh cleanup, regions, UVs, anchor raycast, export. That totals ≤ ~75 s declared, inside the anonymous 120 s.
- **Two runtimes:** the canonical validator is TypeScript (it ships to users anyway). The Space installs Node via `packages.txt`; the Kaggle notebook installs Node in its first cell. That costs one cell, not an architecture.
- **Turing:** the T4 constraints apply only to the maintainer's batch notebook. It sets `ATTN_BACKEND=sdpa` and fp16 with an fp32 VAE, which the spike verifies first.

**Cynical Principal Critic:** Last attack: scope. You are about to build a Gradio Space, a client for it, and quota handling before launch, when the manifest says custom generation is a fast follow. And the skill: if it does "closest template" matching with an LLM call, you've just added a paid dependency or a key, which is the one thing Kanwar banned. Also, `ip-as-logo`'s composition rules will poison your text-to-image prompts if anyone copies them: a lower-left cropped mascot is useless input for image-to-3D.

**Pragmatic Systems Architect:** Accepted, and I'll cut:
1. **Pre-launch build** = runtime + contract + validator + CLI `add`/`validate` + the pipeline **as a Kaggle notebook only** + templates + skill (template path) + gallery. The `space/` app and `live-mascot generate` are **not built until the spike passes**. They're designed here so the pipeline's stage boundaries are already right.
2. **Matching:** the skill does it inside the user's own agent. SKILL.md tells the agent to read `templates/index.json` (tags + descriptions) and pick, so no API call is made by us. The CLI has a deterministic fallback (tag overlap) for non-agent users.
3. **Prompt template:** we write our own prompt template, front view, centred, full body, plain background, soft studio light. From ip-as-logo we reuse **only** the simplicity budget (4–7 shapes, 2 colours, no thin parts). Its composition rules are explicitly banned in our pipeline.
4. **Fallback if the spike fails:** templates can still be made, because the maintainer hand-picks and retries on Kaggle. Custom generation then switches to plush-mascot-style SDF fitting, which is a new ADR, not a patch.

**Cynical Principal Critic:** Converged. Raw three in a framework-free engine; strict lifecycle and context hygiene; contract in GLB root extras with required UVs and `_REGION`, validated after optimisation and in CI; templates delivered at dev time, not in npm; per-stage GPU budgets; Space deferred behind the spike; no LLM calls from us. My remaining concern is image-to-3D quality on flat cartoons, and that's an experiment, not a design question. It belongs to the spike gate.

## Decision
**Contract-first architecture in one pnpm + uv monorepo under KanwarKelide:**
1. **Runtime:** `packages/live-mascot`, ESM TypeScript.
   - A framework-free **`MascotEngine`** over raw three.js (peer dependency `three`, current major), plus a thin React `<Mascot name|src state material palette lookAt />` (peer dependency `react` ≥ 18).
   - The motion grammar is ported from `prototypes/look-test/index.html:162-245` into a **pure, testable motion core**: state machine, springs, blink scheduler, gaze. A thin renderer applies it.
   - Presets `plush` and `vinyl` ported from `:150` / `:134-146`; coded textures cached once per page.
   - Strict lifecycle: create in effect; dispose plus `forceContextLoss` on unmount; pause when off-screen or the tab is hidden; reduced-motion listener.
2. **Asset contract v1:** a GLB whose **`body`-node `extras.liveMascot`** (revised 2026-12-10, was root node) = `{contract, name, palette{a,b}, height, pivot, eyes[2]{pos,normal,radius}, mouth{pos,normal}, cheeks?[2]}`, and a `body` mesh with `POSITION`, `NORMAL`, **`TEXCOORD_0`** and **`_REGION`** (0/1), ≤ 1 MB, no materials (the runtime applies presets per region). The canonical **validator** is TypeScript, exported from the package and exposed as `live-mascot validate`. Runtime mismatch degrades to a placeholder face or body, with one `console.warn` code. It never throws.
3. **Templates:** `templates/*.glb` + `index.json`, published as a GitHub Release asset (and via jsDelivr). Copied into the user's `public/mascots/` by **`live-mascot add <name>`** at dev time. **Not** bundled in npm, and no runtime CDN fetch.
4. **Skill:** `skills/live-mascot/SKILL.md`. The agent reads `index.json`, picks the closest template using its own reasoning, runs `npx live-mascot add`, and wires `<Mascot>` to the app's loading/error/success state. No API calls of ours.
5. **Generation:** a `pipeline/` Python (uv) package of typed stages:
   - `TextToImage` (Z-Image-Turbo or FLUX.2 klein 4B, chosen by the spike);
   - `Prep2D`: matte, k-means 2-colour palette, eye detection, `cv2.inpaint`;
   - `ShapeFromImage`: TripoSG default, TRELLIS v1 allowed behind the same interface;
   - `MeshCleanup`: largest component, decimate, smooth;
   - `RegionAndUV`: front-projected `_REGION`, cylindrical UV with the seam at −z;
   - `EyeAnchors`: front-camera raycast;
   - `ExportGLB`, then `gltf-transform` optimise (meshopt), then `live-mascot validate` as the last stage.

   Pre-launch runner: **`notebooks/kaggle/`** (T4: SDPA, fp16, fp32 VAE). Post-spike runner: **`space/`** Gradio on ZeroGPU, **one `@spaces.GPU` per GPU stage** (initial caps: T2I ≤ 30 s, 3D ≤ 45 s, total ≤ ~75 s declared), called by `live-mascot generate` through `@gradio/client`. When quota is out, the skill offers the closest template recoloured to the requested palette.
6. **Gallery:** `apps/gallery` (Vite, static) on GitHub Pages. The hero GIF is captured on GitHub Actions runners.
7. **Licence gate:** `LICENSES.md` + CI allowlist. No nvdiffrast, no CC-BY-NC / Tencent / Stability weights.

**Rejected:**
- **react-three-fiber as the base:** it splits users by React major (v8 for 18, v9 for 19) for no benefit at one or two mascots per page.
- **Framework-agnostic web component first:** Kanwar chose React-first. The engine/wrapper split keeps it cheap later.
- **Sidecar JSON next to the GLB:** two files to copy and keep in sync. Root extras plus the post-optimisation validator removes the stripping risk.
- **Baked or generated texture maps (PBR bake):** they need nvdiffrast (non-commercial) or 24 GB-class GPUs, and break recolouring.
- **xatlas UV unwrap:** adds failure modes. Cylindrical projection suffices for blob mascots (revisit if the spike shows concave shapes).
- **Templates inside the npm package:** ~12 MB install.
- **Runtime fetch from a CDN:** puts a network dependency in users' apps and touches CSP and privacy.
- **One monolithic `@spaces.GPU` call:** refused for anonymous quota when the declared duration exceeds the remaining quota.
- **LLM-based template matching on our side:** needs a paid API or key. The user's agent does it.
- **Building the Space before launch:** the manifest makes custom generation a fast follow behind the spike.
- **Reusing ip-as-logo composition rules in our prompts:** a lower-left cropped framing is useless input for image-to-3D.
- **Skeletal rigging / auto-riggers:** not needed for the motion set; no proof they work on blobs.

## System Consequences
- **Install footprint:** the npm package is runtime-only, with an estimated tens of KB of our code (to be measured and reported) on top of the user's `three`. Each mascot costs one ≤ 1 MB same-origin fetch. No network at runtime beyond the user's own GLB.
- **Per mascot in the browser:** one WebGL context, plus one-off coded-texture generation per page (main thread, ~tens of ms on the 3500U, estimate; measure it). Rendering stops off-screen or in hidden tabs, so idle cost is near zero. The hard cap is the browser's ~16 contexts. The envelope (1–2 per page) stays far below it.
- **New failure modes, all contained:**
  - a contract mismatch or a failed GLB load shows a placeholder, never an exception;
  - a GLB stripped of extras by a user's own optimiser shows a faceless body (documented: run `live-mascot validate`);
  - seams in cylindrical UVs can show on very concave shapes (spike checks this).
- **Maintainer operations:** templates take ~2–3 Kaggle GPU-hours per batch (of ~30 h/week, unverified). After launch, the Space adds one free Gradio app to keep alive. HF can change free ZeroGPU terms at any time. The impact is limited to custom generation, because templates need no GPU.
- **User-visible latency (after launch):** custom generation takes ≤ ~75 s of GPU plus CPU stages plus the ZeroGPU queue: minutes, with the CLI showing progress. At a viral spike, queues grow and quota errors rise, and the closest-template fallback absorbs them. There is no paid escape hatch, by decision.
- **Cost:** ₹0 recurring (GitHub, npm, Pages, Actions, Kaggle, ZeroGPU free tiers). Storage grows only with templates (~12 MB per release asset); there is no user data.
- **Maintenance:** two languages (TS + Python) and Node inside Python runners (one install step each). The contract is the only cross-language interface, and it's validated by one implementation.
- **Not addressed (deliberately):** web component and Vue/Svelte; toon and clay presets; event hooks; public library; telemetry. Each extends a named abstraction without reshaping this design.

## Conventions & Patterns for Implementation
- **Follow:**
  - the motion grammar and constants proven in `prototypes/look-test/index.html:192-245`: spring k=170, c=11; volume-preserving scale `(1/√s, s, 1/√s)`; gaze damping `1-exp(-dt*6)`; blink 0.16 s with a 25% double blink and a 2–5 s gap; error tint lerp and shake decay;
  - the preset parameters at `:150` for plush (sheen 1, sheenRoughness .45, fuzz normalScale .3, from `heights(256,64,2)`) and vinyl (clearcoat 1, clearcoatRoughness .05, roughness .3), which Kanwar approved visually;
  - the global stack defaults: TS strict, pnpm, uv + Ruff + Pydantic v2, conventional commits, never push main.
- **Extend:**
  - the `MascotEngine` / preset registry / state registry / pipeline stage interfaces named in `docs/architecture/CODEBASE-ARCHITECTURE.md`;
  - new presets, states, models or framework wrappers plug in there, not by forking the React component.
- **Avoid:**
  - porting `index.html:104` (`legacyMode`) or the UMD import at `:98`;
  - keeping motion and rendering fused as in `:192-245` (split the pure core first);
  - hard-coded face coordinates (`:172-178`); always use contract anchors;
  - any `window`/WebGL access outside effects (SSR);
  - throwing from the runtime;
  - fetching from a CDN at runtime;
  - bundling GLBs into npm;
  - any model or dependency outside the licence allowlist;
  - copying ip-as-logo's composition rules into prompts;
  - shipping `.claude/skills/ip-as-logo/` inside `skills/live-mascot/`;
  - building `space/` or `live-mascot generate` before the spike passes.

## Acceptance Criteria
- [ ] `packages/live-mascot` declares `three` and `react` as **peerDependencies**, has no `@react-three/*` dependency, and the React `Mascot` is a wrapper over a framework-free `MascotEngine`.
- [ ] Motion core (state machine, spring, blink scheduler, gaze) lives in modules with no three.js import and is covered by vitest.
- [ ] `<Mascot>` creates its renderer inside an effect, disposes geometry, materials and textures, calls `forceContextLoss()` on unmount, and pauses rendering when off-screen or the tab is hidden.
- [ ] Rendering the component under Next.js App Router SSR does not touch `window` or WebGL; a server-render test or build passes.
- [ ] A reduced-motion change listener exists; with reduced motion, no hop or shake runs.
- [ ] Contract v1 types + validator are exported; `live-mascot validate` rejects a GLB missing `extras.liveMascot`, either eye anchor, `TEXCOORD_0`, `_REGION`, or over 1 MB.
- [ ] Loading a contract-mismatched or broken GLB renders a placeholder and logs exactly one `console.warn` with code `LM_CONTRACT_MISMATCH` or `LM_LOAD_FAILED`; no exception reaches the host.
- [ ] GLBs contain no materials; the runtime applies the `plush` / `vinyl` presets per `_REGION` from `palette` props.
- [ ] `templates/` holds ≥ 12 GLBs + `index.json`; CI runs `live-mascot validate` on every template **after** optimisation and fails on any error.
- [ ] The published npm tarball contains no `.glb` files; `live-mascot add <name>` copies a template into `public/mascots/`.
- [ ] `skills/live-mascot/SKILL.md` exists, does template selection via `index.json` in the user's agent, makes no calls to any API of ours, and doesn't include ip-as-logo files.
- [ ] `pipeline/` stages exist behind the named interfaces; `ExportGLB → gltf-transform → validate` is the final sequence; UVs are cylindrical with the seam at −z; `_REGION` is front-projected.
- [ ] The pipeline prompt template asks for front view, centred, full body, plain background, and contains no lower-left/cropped composition instruction.
- [ ] `notebooks/kaggle/` runs the pipeline on T4 with SDPA + fp16 (fp32 VAE).
- [ ] No `space/` app or `generate` command is merged before the image→3D spike result is recorded in the hub decisions log.
- [ ] When built: `space/` wraps each GPU stage in its own `@spaces.GPU(duration=…)`, total declared ≤ ~75 s, and a quota error in `live-mascot generate` triggers the closest-template + recolour fallback.
- [ ] `LICENSES.md` lists every model weight and dependency; CI fails on non-allowlisted licences; nvdiffrast is absent from the dependency tree.

## Next Step
This ADR is a design decision, not an implementation plan. The next step is to write an implementation plan against this decision (out of scope for this skill), then run `/plan-eng-review` and `/plan-design-review`. Build order follows the Core Wedge: spikes first (image→3D on Kaggle; image model precision), then runtime + contract, then templates, skill and gallery. The Space waits for the spike.

## Revision (2026-12-10, from /plan-eng-review of Plan 2)
**Trigger:** `gltf-transform optimize` (4.5.1) defaults to `--compress meshopt` and runs `flatten` + `prune`. Flattening moves `body` to the scene root and pruning then deletes the empty root node, together with the `liveMascot` block on it. Plan 2's runtime has no meshopt decoder. The validator and the runtime also disagreed on which node carries the block and on what counts as the body.
**Changed (answers D2, D3):**
- `extras.liveMascot` lives on the node named `body`, not the root node. That node holds the only mesh, with exactly one primitive. The block must appear on no other node. Anchors are in scene space, and the runtime bakes the body node's world transform into the geometry. The validator and the runtime apply this same rule.
- Compression is not part of contract v1. A GLB with any `extensionsRequired` fails validation, and Plan 3 runs optimise with `--compress false`. A 20k-triangle body is about 480 KB [estimated], under the 1 MB cap.
- New warning code `LM_WEBGL_UNAVAILABLE`. When WebGL can't start, the component leaves the canvas empty and throws nothing.

**Still stands:** everything else, including contract fields, the 1 MB cap, no materials, the validator running last after optimise, and CI over `templates/`.

## Revision (2026-12-15, public name)

- Trigger: the project's public name became **plushee** (repo, npm package and CLI).
- Changed: the GLB extras key `liveMascot` is now `plushee`. The warning codes `LM_*` are now `PLUSHEE_*` (`PLUSHEE_CONTRACT_MISMATCH`, `PLUSHEE_LOAD_FAILED`, `PLUSHEE_WEBGL_UNAVAILABLE`). Both were renamed before the first npm release, so no user code breaks.
- Changed: the hero GIF is made on the maintainer's laptop (frame-stepped headless Chrome plus Pillow), not on Actions. Same deterministic stage, and the GIF is reviewed before it goes public.
- Still stands: every decision above. Read the old names in this ADR as the new ones.

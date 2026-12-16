# Contributing to plushee

Thanks for helping. Bug reports, fixes, docs and new ideas are all welcome. Please read the [Code of Conduct](CODE_OF_CONDUCT.md) first.

## Before you start

- **Bugs:** open an issue with the bug template. Include your browser, React and `three` versions, and the console warning code if there is one (`PLUSHEE_*`).
- **Features and new templates:** open an issue first so we can agree on the shape before you write code.
- **Security problems:** do not open a public issue. See [SECURITY.md](SECURITY.md).

## Setup

You need Node 18.17+ (CI uses 22) and pnpm (the version is pinned in `package.json` under `packageManager`; `corepack enable` picks it up). The Python pipeline needs [uv](https://docs.astral.sh/uv/) and Python 3.10+.

```bash
git clone https://github.com/KanwarKelide/plushee.git
cd plushee
pnpm install
pnpm test          # package tests + repo checks
pnpm typecheck
```

| Task | Command |
|---|---|
| Run the gallery locally | `pnpm --filter gallery dev` |
| Build the package | `pnpm --filter plushee build` |
| Check bundle size | `pnpm --filter plushee size` |
| Pipeline tests | `cd pipeline && uv run pytest` |
| Pipeline lint | `cd pipeline && uv run ruff check . ../notebooks ../scripts` |
| Fresh-app smoke test | `bash scripts/smoke-fresh-app.sh` |

## Repo layout

| Path | What |
|---|---|
| `packages/plushee` | the npm package: engine, React component, CLI |
| `skills/plushee` | the agent skill |
| `templates` | template GLBs and `index.json` |
| `apps/gallery` | the gallery site |
| `pipeline`, `notebooks/kaggle` | the generation pipeline |
| `docs/architecture` | architecture notes and decision records |

## Pull requests

1. Branch from `main`: `feat/<name>`, `fix/<name>`, `docs/<name>`, `chore/<name>`.
2. Keep a PR to one logical change, with tests for behaviour changes.
3. Use [Conventional Commits](https://www.conventionalcommits.org/) for the PR title (`feat: ...`, `fix: ...`, `docs: ...`). PRs are squash-merged, so the title becomes the commit.
4. Add a line under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md) if users of the package will notice the change.
5. CI must pass: runtime, pipeline, templates, gallery, licences and the fresh-app smoke test.

## Templates

Every template GLB must pass `npx plushee validate <file.glb>` (contract v1: a `body` node with `extras.plushee` and a `_REGION` vertex attribute) and stay under 1 MB. Published template releases (`templates-v1`, ...) never change: new or updated templates go into the next release.

## Releases (maintainers)

1. Move the `## [Unreleased]` entries in `CHANGELOG.md` under a new version heading and bump `version` in `packages/plushee/package.json` and `VERSION` in `packages/plushee/src/index.ts`.
2. Merge that PR, then create a GitHub release with tag `vX.Y.Z` from `main`, using the changelog section as its notes.
3. The `release` workflow checks the tag against `package.json`, runs the tests and publishes to npm with provenance.

## Licence

By contributing you agree that your contribution is licensed under the [MIT licence](LICENSE).

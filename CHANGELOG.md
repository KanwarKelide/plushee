# Changelog

All notable changes to the `plushee` npm package are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the package uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0, a minor version bump may include breaking changes.

Template mascots are versioned separately as GitHub releases (`templates-v1`, ...). A template release never changes after it is published.

## [Unreleased]

## [0.3.0] - 2026-12-18

### Added

- 12 new festive template mascots in the `templates-v3` release (37 in all): santa, reindeer, christmas-tree, snowman, gingerbread, gift, stocking and jingle-bell for Christmas, plus party-popper, firework, midnight-clock and party-hat for New Year.
- Every template has a category: `festivals`, `animals`, `objects`, `food`, `people` or `characters`. `plushee list` groups by it, `plushee list --category <name>` filters by it, and `--json` includes it.

### Changed

- `plushee add` and `plushee list` now read from the `templates-v3` release. `templates-v1` and `templates-v2` stay as they were.

## [0.2.0] - 2026-12-18

### Added

- 13 new template mascots in the `templates-v2` release (25 in all): butter-chicken, coconut, cooker, elephant, kulhad, mango and peacock from India, plus bodybuilder, butterfly, chonk, coffee, girl and sloth.

### Changed

- `plushee add` and `plushee list` now read from the `templates-v2` release. `templates-v1` stays as it was.

## [0.1.0] - 2026-12-16

First public release.

### Added

- `<Mascot>` React component (`plushee/react`) with four states: `idle`, `loading`, `error`, `success`.
- Code-driven motion: blinking, breathing, squash and stretch, pointer follow, hover and click reactions. Reduced motion is respected.
- Two materials, `plush` and `vinyl`, and two-colour recolouring with `palette`.
- Framework-free engine (`plushee`) with off-screen and hidden-tab pausing and WebGL context release on unmount.
- CLI: `plushee list [words] [--json]`, `plushee add <name>`, `plushee validate <file.glb>`.
- GLB contract v1: a `body` node with `extras.plushee` and a `_REGION` vertex attribute.
- Warning codes `PLUSHEE_CONTRACT_MISMATCH`, `PLUSHEE_LOAD_FAILED` and `PLUSHEE_WEBGL_UNAVAILABLE`.
- 12 template mascots in the `templates-v1` release.
- Agent skill: `npx skills add KanwarKelide/plushee`.

[Unreleased]: https://github.com/KanwarKelide/plushee/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/KanwarKelide/plushee/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/KanwarKelide/plushee/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/KanwarKelide/plushee/releases/tag/v0.1.0

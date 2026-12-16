# Security policy

## Supported versions

Only the latest `0.x` release of the `plushee` npm package gets security fixes.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub: go to the [Security tab](https://github.com/KanwarKelide/plushee/security) and choose **Report a vulnerability**. If you cannot use GitHub, email [kelide1996@gmail.com](mailto:kelide1996@gmail.com).

Include what you found, how to reproduce it and the version affected. You will get a reply within 7 days. Once a fix is released, the advisory is published with credit to you unless you prefer otherwise.

## Scope

- The `plushee` package makes no network requests at runtime. The CLI (`list`, `add`) downloads files only from the `--from` source you give it or from this repo's template releases.
- Template GLBs are data files, not code. A GLB that crashes or hangs the loader counts as a security issue.

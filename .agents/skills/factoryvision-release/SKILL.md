---
name: factoryvision-release
description: Verify a FactoryVision AI source-only release candidate, CI results, app SBOM and distribution evidence. Use for pre-publication checks, Git checkpoints or authorized PR validation.
---

# Release evidence

Read [CI](../../../docs/ci.md), [development](../../../docs/development.md)
and [licensing](../../../docs/licensing.md). Identify the exact public worktree,
HEAD, local edits and requested release boundary. Review individually selected
paths, nine scientific pins, secrets and forbidden assets. Preserve other edits.

For a full software gate use the one documented offline helper after focused
checks. Read its printed run directory. Verify final exit, JUnit counts and
skip reasons, unrounded combined coverage, Ruff, lock, package privacy,
documentation links and the installed-wheel smoke. Check the linked app SBOM
and compare its digest and both archive digests to this run. Inspect any runtime
notice gap separately. A lock inventory cannot authorize redistribution.

Distinguish local evidence from hosted checks for an exact commit. For PR work
check head, base and merge method against the current request, then verify the
resulting revision and required checks. Do only the authorized steps. Stop on
mismatched refs, failed gates or unapproved files. Keep reports, tools, build
outputs and credentials out of Git.

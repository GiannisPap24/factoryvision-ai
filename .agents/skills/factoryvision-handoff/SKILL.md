---
name: factoryvision-handoff
description: Prepare or resume a FactoryVision milestone handoff, reconcile ignored local reports with the current worktree and summarize completed checks, limitations and the next decision.
---

# Milestone handoff

Match the public checkout, branch, revision and pending edits to the exact
run directory printed by the command. Read [local evidence](../../../docs/ci.md#local-evidence-per-run).
A newer timestamp alone cannot connect a report to the current source.
If the tree was dirty, compare reviewed paths or archive hashes as available.
Keep unknowns explicit. On resumption verify any still-running checks before
claiming success. Preserve local changes.

For focused pytest checks use the [report plugin](../../../docs/development.md#milestone-reports-and-skills)
on the selected command. Full CI writes its own report. Treat INCOMPLETE,
FAILED, focused PASS and full PASS differently. For documentation-only work
list the actual link, metadata or discovery checks. Do not run full CI merely
to generate a report.

Give the user the outcome in their language. Include scope, changed paths,
actual results and skipped work, provenance and privacy, Git state, limitations
and the smallest next decision. Link sanitized local evidence where useful.
Keep raw logs, personal paths, credentials, uploads and research material
out of shared summaries. Use READY FOR OWNER REVIEW, NEEDS DECISION or BLOCKED
as defined by the worktree rules. A handoff does not authorize publication.

---
name: local-platform
description: Build and test the local Angular and FastAPI platform.
---
Read SPEC.md and SECURITY.md. Use locked dependencies, SQLite migrations, loopback-only Docker ports, synthetic fixtures and reproducible tests. Verify build and health check. Record evidence in TODO.md.

## Mandatory execution and quality gate
Work in the existing local ContactFlow checkout only. Verify pwd, git rev-parse --show-toplevel and git worktree list before starting. No external worktrees, duplicate clones, sibling projects, external working files or backups; do not delete unrelated user files. Keep project-created temporary files inside ignored repository directories; if a tool requires an exception, stop and request approval. One agent per branch and PR. No separate agent review, repeated review loop or mandatory final independent audit. The implementing agent applies the relevant skill while coding, runs targeted tests and automated security checks, performs one focused final self-check of the changed diff, and records evidence and actual elapsed time. Fix confirmed P0/P1 before marking ready; if disputed, provide reproducible technical evidence; if blocked, report it and do not merge. Add regression tests for fixes. CI must pass; human authorizes merge. Never bypass checks, force push, fabricate results or include AI attribution trailers. Keep token use low: inspect only relevant files, avoid repeated full scans and redundant reports. Never access real contact data in development. No political persuasion or sensitive profiling.

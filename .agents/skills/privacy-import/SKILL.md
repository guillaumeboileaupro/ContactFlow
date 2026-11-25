---
name: privacy-import
description: Implement safe XLSX import and consent-aware administrative contact management.
---
Use synthetic data only. Validate headers, dates, email and size. Preview changes transactionally. Deny on unknown or conflicting consent; preserve opt-outs. Test duplicates, malformed cells, deletion and stale selection. Never log personal data.

## Exclusive project workspace and delivery rules

Perform all development workflows and create all working files and directories exclusively inside the existing authorized main ContactFlow repository directory. Do not create external worktrees, clones, secondary repositories, or working files or directories outside the repository; do not modify neighboring projects or bypass these restrictions. One implementation agent per PR and one branch per task. No force push, AI attribution in commits, or weakening of security controls. Merges require independent review, green CI, and explicit human approval. Run `python3 tests/check_workspace.py` before implementation and before handoff; investigate any failure without bypassing it.

## Mandatory execution and quality gate
Work in the existing local ContactFlow checkout only. Verify pwd, git rev-parse --show-toplevel and git worktree list before starting. No external worktrees, duplicate clones, sibling projects, external working files or backups; do not delete unrelated user files. Keep project-created temporary files inside ignored repository directories; if a tool requires an exception, stop and request approval. One agent per branch and PR. Independent review is required before merge; avoid repeated review loops. The implementing agent applies the relevant skill while coding, runs targeted tests and automated security checks, performs one focused final self-check of the changed diff, and records evidence and actual elapsed time. Fix confirmed P0/P1 before marking ready; if disputed, provide reproducible technical evidence; if blocked, report it and do not merge. Add regression tests for fixes. CI must pass; human authorizes merge. Never bypass checks, force push, fabricate results or include AI attribution trailers. Keep token use low: inspect only relevant files, avoid repeated full scans and redundant reports. Never access real contact data in development. No political persuasion or sensitive profiling.

## Source workbook contract
Read the T02 XLSX input contract in SPEC.md before implementation. It is the authoritative list of exact source headers, date format, optional fields and validation rules. Do not ask the user to repeat the supplied schema. Use synthetic fixtures to exercise all nine headers, both apostrophe variants, missing or ambiguous headers, offset timestamps, blank optional fields, unknown status, and fail-closed consent. Preserve historical records on reimport.

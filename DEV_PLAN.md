# Development plan

T01 Codex: scaffold Angular/FastAPI/SQLite/Docker, health check, loopback, reproducible locks, baseline CI and smoke tests (2h).
T02 Codex: schema, migrations, synthetic XLSX import, preview, deduplication, consent precedence and encrypted storage with automatically generated persistent key (3h), depends T01. Encryption is advanced from T05.
T03 Codex: contacts UI, administrative filters, aggregate dashboard (3h), depends T02.
T04 Codex: neutral welcome preview, eligibility-checked recipient preparation and manual history (3h), depends T02/T03.
T05 Codex: remaining security implementation, encrypted backup/restore, deletion and CI hardening (3h), depends T04; storage encryption is covered by T02.
T06 Claude Code (reassigned by the user): manual acceptance checklist instead of E2E (browser automation stays forbidden), API and static frontend tests, i18n, accessibility, install docs (3h), depends T05.

Estimated 17h implementation; 22-28h including review/rework. No sprint terminology. Do not start dependent tasks before merge. T01 acceptance: clean build, health endpoint, test suite, localhost binding, no real data, CI green; document commands and evidence. Each task requires independent review and human merge approval.

## Exclusive project workspace and delivery rules

Perform all development workflows and create all working files and directories exclusively inside the existing authorized main ContactFlow repository directory. Do not create external worktrees, clones, secondary repositories, or working files or directories outside the repository; do not modify neighboring projects or bypass these restrictions. One implementation agent per PR and one branch per task. No force push, AI attribution in commits, or weakening of security controls. Merges require independent review, green CI, and explicit human approval. Run `python3 tests/check_workspace.py` before implementation and before handoff; investigate any failure without bypassing it.

## Mandatory execution and quality gate
Work in the existing local ContactFlow checkout only. Verify pwd, git rev-parse --show-toplevel and git worktree list before starting. No external worktrees, duplicate clones, sibling projects, external working files or backups; do not delete unrelated user files. Keep project-created temporary files inside ignored repository directories; if a tool requires an exception, stop and request approval. One agent per branch and PR. Independent review is required before merge; avoid repeated review loops. The implementing agent applies the relevant skill while coding, runs targeted tests and automated security checks, performs one focused final self-check of the changed diff, and records evidence and actual elapsed time. Fix confirmed P0/P1 before marking ready; if disputed, provide reproducible technical evidence; if blocked, report it and do not merge. Add regression tests for fixes. CI must pass; human authorizes merge. Never bypass checks, force push, fabricate results or include AI attribution trailers. Keep token use low: inspect only relevant files, avoid repeated full scans and redundant reports. Never access real contact data in development. No political persuasion or sensitive profiling.

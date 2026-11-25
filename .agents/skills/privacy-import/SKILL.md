---
name: privacy-import
description: Implement safe XLSX import and consent-aware administrative contact management.
---
Use synthetic data only. Validate headers, dates, email and size. Preview changes transactionally. Deny on unknown or conflicting consent; preserve opt-outs. Test duplicates, malformed cells, deletion and stale selection. Never log personal data.

## Exclusive project workspace and delivery rules

Perform all development workflows and create all working files and directories exclusively inside the existing authorized main ContactFlow repository directory. Do not create external worktrees, clones, secondary repositories, or working files or directories outside the repository; do not modify neighboring projects or bypass these restrictions. One implementation agent per PR and one branch per task. No force push, AI attribution in commits, or weakening of security controls. Merges require independent review, green CI, and explicit human approval. Run `python3 tests/check_workspace.py` before implementation and before handoff; investigate any failure without bypassing it.

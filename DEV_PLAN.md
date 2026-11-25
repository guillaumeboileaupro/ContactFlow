# Development plan

T01 Codex: scaffold Angular/FastAPI/SQLite/Docker, health check, loopback, reproducible locks, baseline CI and smoke tests (2h).
T02 Codex: schema, migrations, synthetic XLSX import, preview, deduplication and consent precedence (3h), depends T01.
T03 Codex: contacts UI, administrative filters, aggregate dashboard (3h), depends T02.
T04 Codex: neutral welcome preview, eligibility-checked recipient preparation and manual history (3h), depends T02/T03.
T05 Claude Code: security review, backup/restore, deletion, CI hardening (3h), depends T04.
T06 Codex: E2E, i18n, accessibility, install docs (3h), depends T05.

Estimated 17h implementation; 22-28h including review/rework. No sprint terminology. Do not start dependent tasks before merge. T01 acceptance: clean build, health endpoint, test suite, localhost binding, no real data, CI green; document commands and evidence. Each task requires independent review and human merge approval.

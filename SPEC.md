# Requirements

R01 Local single-user app, bind host ports to 127.0.0.1 only. R02 XLSX import with preview, strict headers, ISO timestamps and explicit error reporting. R03 Normalize email for deduplication, preserve original values and history; conflicting consent defaults to deny. R04 Dashboard aggregate counts and registration dates. R05 Search and administrative filters, date interval and manual selection. R06 Only explicit Oui permits communication preparation; missing, invalid or Non denied. Persistent opt-out overrides reimports until explicitly verified. R07 Neutral welcome template with optional missing-phone clause; preview only. R08 Prepare copyable Cci, subject and body for manual Proton webmail use; never send automatically. R09 Recheck eligibility at export/copy, invalidate stale selections after consent changes. R10 Manually record actual sends, avoid duplicate welcomes. R11 Local deletion, retention, encrypted backup and restore. R12 French/English UI, light/dark, accessible keyboard controls. R13 No tracking pixels, telemetry or external AI. R14 No real fixtures in source control. R15 No political persuasion, sensitive profiling or inferred attributes. R16 Validate lawful basis and applicable special-category obligations before real data use; consent flag alone is insufficient. R17 Proton limits configurable, not a guarantee of delivery; no automated bypass.

## T02 - XLSX input contract (R02, R03, R06)

The source workbook has these nine literal column headers, in the supplied order:

| # | Header | Input type |
|---|---|---|
| 1 | Statut | Text |
| 2 | Pseudo | Text |
| 3 | Nom | Text, may be blank |
| 4 | Prénom | Text, may be blank |
| 5 | E-mail | Text |
| 6 | Téléphone | Text, may be blank |
| 7 | Adresse | Text, may be blank |
| 8 | Membre depuis le | ISO 8601 timestamp with offset |
| 9 | Abonnement à l’actualité du groupe | Text: Oui / Non |

The last header in the supplied export contains U+2019; an ASCII apostrophe variant may be accepted as an explicit alias. Report missing or ambiguous headers before writing anything. The nine columns must come first, in this order. Up to 16 additional columns after them (for example a personal working column) are accepted, never read, never stored, and each one is reported as a non-blocking warning in the preview. An additional column whose header repeats an expected header is ambiguous and rejects the file. Example timestamp (synthetic): 2025-12-09T14:33:03+01:00. Preserve the offset or equivalent UTC instant; use calendar dates consistently. Keep telephone values as text, preserving the international prefix. Known status labels are Animateur, Animatrice, Membre gestionnaire, Membre actif du groupe; preserve unfamiliar labels without inferring attributes. Handle at least 500 rows. Preview validation errors, normalize email for deduplication, preserve history across repeated imports, and retain explicit opt-outs. Missing, unknown, conflicting or Non consent fails closed. Do not use real records in fixtures, Git, logs or agent sessions. Use only synthetic data. Scope remains neutral contact administration; no profiling or persuasion.

## Proposed V2 scope
Local CSV synchronization and aggregate import status are planned in DEV_PLAN.md. Existing communication restrictions remain unchanged. Official export and Proton capabilities must be validated before any integration decision. No real data may enter agent or MCP context.

## CSV import · working hypothesis (T07, to confirm in T08)

No real CSV export has been examined yet. Until T08 confirms the format, a CSV file is accepted under these assumptions, which are documented and tested as such:
- the same nine columns as the XLSX contract, in the same order, with the same apostrophe alias and the same rule for up to 16 ignored extra columns;
- UTF-8, with or without BOM; any other encoding is rejected rather than guessed;
- a semicolon or comma delimiter, detected from the header row; the file is rejected unless exactly one of them yields the expected headers;
- RFC 4180 quoting (quoted fields may contain delimiters and line breaks); malformed quoting rejects the file;
- the same per-row validation as XLSX (text values, ISO 8601 timestamp with offset, email); empty trailing fields are tolerated;
- the same additive, transactional import: a contact absent from a file is never deleted or changed, and opt-outs persist.
The API takes the file with the `text/csv` content type; the preview token is bound to both the content and the type.

## R06 · Manual lift of a persistent opt-out

An opt-out persists across imports until a human lifts it after an explicit verification. The lift applies to one contact, requires an explicit confirmation and a reason from a fixed list (`consent_verified`, `import_error`; no free text, so no sensitive data is typed in), and is recorded with its date in `opt_out_lifts`. It is fail-closed: the contact stays ineligible until a later import states a literal `Oui` for it; a later `Non` opts it out again. Restoring a backup taken before the lift brings the opt-out back, because a restore always keeps the more protective state. Deleting the contact erases its lift records.

## Inbox validation · working hypothesis (T09, to confirm in T08)

Files are dropped by hand in a local inbox folder (`~/ContactFlow-inbox` by default, deliberately outside the repository, mounted read-only in the container). A scan runs at start-up and then every `CONTACTFLOW_INBOX_INTERVAL` seconds (300 by default), and on demand. It only validates: at most 50 regular `.xlsx` or `.csv` files, hidden files and symbolic links ignored, each reported as valid, invalid, unreadable (retried at the next scan) or too large. Nothing is imported until the user previews a file and confirms it; the file is read again and must be unchanged since the preview. Imported files are remembered by SHA-256 only (`import_files`, schema v5, no name or content), and a row identical to the contact's latest history adds nothing, so a repeated import changes nothing. Logs carry counts only, never file names or contact values. Nothing is ever deleted because it is absent from a file.

## Import status (T13)

`GET /api/import/status` returns aggregates only: storage availability, the number of distinct files imported (identified by content digest), each counted once under the source of its latest import, the last successful import and the last inbox import (date in UTC with offset, format, source, row count), and for the inbox the date of the last scan, a folder error flag, file counts by status, pending row errors, files awaiting confirmation and files already imported. It never returns a file name, a digest or a contact value, so it can back a future local read-only status tool (T10).

## Local MCP status server · prototype (T10)

`tools/mcp_status.py` is an optional, dependency-free MCP server over stdio. It exposes two argument-less, read-only tools (`contactflow_health`, `contactflow_import_status`), calls only `GET /health` and `GET /api/import/status` on a loopback address, and rebuilds every answer from an explicit allowlist, so no contact value, file name or digest can pass through. It opens no network port and has no tool to list contacts, import or send. Its use with a remote AI client requires an explicit human decision (R13); see `docs/MCP_FEASIBILITY.md`.

## Recipient cap (R17, T11)

A prepared message has at most 50 recipients (`MAX_RECIPIENTS`), matching the hourly sending limit of Proton Mail Free, where each Bcc recipient counts as one send. This is a per-message cap only: the hourly rate is not enforced, so several 50-recipient messages within one hour are accepted, and staying under the limit is up to the user. The per-message limit stays configurable from 1 to 50; the server rejects any preparation above it with an explicit message.

Recording a manual send (R10) records a fact. It covers every address that was put in Bcc and still exists. A consent withdrawn after the preparation does not block the record, and refusing the whole batch would invite a second welcome to the other recipients. Eligibility is rechecked at every preparation (R09). A contact can be in only one pending message at a time. A pending message can be resumed with its token (`POST /api/manual-mail/resume`), so that a page reload does not lose it.

import { Component, effect, signal, ChangeDetectionStrategy } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';
import { isLang, isTheme, Lang, MessageKey, Theme, translate, translateServer } from './i18n';

type LiftReason = 'consent_verified' | 'import_error';

/** A message shown to the user, kept untranslated so it follows language changes. */
type Notice = { key: MessageKey; params?: Record<string, string | number> } | { server: string };

/** Content type sent to the import API, chosen from the extension (browsers disagree on CSV types). */
function importType(file: File): string {
  return file.name.toLowerCase().endsWith('.csv') ? 'text/csv' : 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
}

function stored(name: string): string | null {
  try { return localStorage.getItem(name); } catch { return null; }
}
function store(name: string, value: string): void {
  try { localStorage.setItem(name, value); } catch { /* storage unavailable: keep the in-memory choice */ }
}
/** Only the random token of a pending message is kept, per tab, never its addresses (#40 review). */
const PENDING_MAIL = 'contactflow-pending-mail';
function pendingToken(): string | null { try { return sessionStorage.getItem(PENDING_MAIL); } catch { return null; } }
function keepPendingToken(token: string | null): void {
  try { if (token) sessionStorage.setItem(PENDING_MAIL, token); else sessionStorage.removeItem(PENDING_MAIL); } catch { /* storage unavailable: the lock expires after 30 minutes */ }
}
function serverError(value: unknown): string | null {
  return typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? value.error : null;
}

interface PreviewRow { "E-mail": string; "Abonnement à l’actualité du groupe": string; }

function isPreviewRow(value: unknown): value is PreviewRow {
  if (typeof value !== "object" || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  return typeof item["E-mail"] === "string" && typeof item["Abonnement à l’actualité du groupe"] === "string";
}

interface InboxFile { name: string; kind: string; size: number; status: 'valid' | 'invalid' | 'unreadable' | 'too_large'; rows: number; errors: number; warnings: number; imported_at: string | null; }

function isInboxFile(value: unknown): value is InboxFile {
  if (typeof value !== 'object' || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  return typeof item['name'] === 'string' && ['valid', 'invalid', 'unreadable', 'too_large'].includes(String(item['status']))
    && ['rows', 'errors', 'warnings'].every(field => Number.isInteger(item[field])) && (item['imported_at'] === null || typeof item['imported_at'] === 'string');
}

interface LastImport { at: string; kind: string; source: string; rows: number; }
interface InboxStatus { scanned_at: string | null; folder_error: boolean; files: number; by_status: Record<'valid' | 'invalid' | 'unreadable' | 'too_large', number>; row_errors: number; awaiting_confirmation: number; already_imported: number; }
interface ImportStatus { storage: 'ok' | 'unavailable'; imports: { total: number; upload: number; inbox: number } | null; last_import: LastImport | null; last_inbox_import: LastImport | null; inbox: InboxStatus | null; }

function isRecord(value: unknown): value is Record<string, unknown> { return typeof value === 'object' && value !== null; }
function isLastImport(value: unknown): value is LastImport | null {
  return value === null || (isRecord(value) && typeof value['at'] === 'string' && typeof value['source'] === 'string' && Number.isInteger(value['rows']));
}
function isImportStatus(value: unknown): value is ImportStatus {
  if (!isRecord(value) || (value['storage'] !== 'ok' && value['storage'] !== 'unavailable')) return false;
  const imports = value['imports']; const inbox = value['inbox'];
  const importsOk = imports === null || (isRecord(imports) && ['total', 'upload', 'inbox'].every(k => Number.isInteger(imports[k])));
  const inboxOk = inbox === null || (isRecord(inbox) && isRecord(inbox['by_status']) && ['files', 'row_errors', 'awaiting_confirmation', 'already_imported'].every(k => Number.isInteger(inbox[k])));
  return importsOk && inboxOk && isLastImport(value['last_import']) && isLastImport(value['last_inbox_import']);
}

interface PreparedMessage { bcc: string; subject: string; body: string; token: string; }

function isPrepared(value: unknown): value is PreparedMessage {
  if (typeof value !== "object" || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  return ["bcc", "subject", "body", "token"].every(field => typeof item[field] === "string");
}

interface Contact {
  id: number; eligible: number; opted_out: number; opt_out_lifted_at: string | null; welcomed: number; welcomed_at: string | null; statut: string; pseudo: string; nom: string;
  prenom: string; email: string; telephone: string; adresse: string; registered_at: string; registered_date: string;
}

function isContact(value: unknown): value is Contact {
  if (typeof value !== 'object' || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  const fields = ['statut', 'pseudo', 'nom', 'prenom', 'email', 'telephone', 'adresse', 'registered_at', 'registered_date'];
  return Number.isInteger(item['id']) && (item['eligible'] === 0 || item['eligible'] === 1) && (item['welcomed'] === 0 || item['welcomed'] === 1) && (item['opted_out'] === 0 || item['opted_out'] === 1) && (item['opt_out_lifted_at'] === null || typeof item['opt_out_lifted_at'] === 'string') && (item['welcomed_at'] === null || typeof item['welcomed_at'] === 'string')
    && fields.every(field => typeof item[field] === 'string');
}

@Component({
  selector: 'contactflow-root',
  host: { '[attr.data-theme]': 'theme()' },
  template: `
    <a class="skip" href="#main">{{ t('skip') }}</a>
    <header><img src="assets/logo.svg" alt="ContactFlow" width="185"><span class="tagline">{{ t('tagline') }}</span>
      <div class="prefs">
        <label>{{ t('language') }}<select [value]="lang()" (change)="setLang($event)"><option value="fr" lang="fr">Français</option><option value="en" lang="en">English</option></select></label>
        <label>{{ t('theme') }}<select [value]="theme()" (change)="setTheme($event)"><option value="system">{{ t('themeSystem') }}</option><option value="light">{{ t('themeLight') }}</option><option value="dark">{{ t('themeDark') }}</option></select></label>
      </div>
    </header>
    <main id="main" tabindex="-1">
      <section aria-labelledby="overview-title" class="overview">
        <div><p class="eyebrow">{{ t('overview') }}</p><h1 id="overview-title">{{ t('contactsTitle') }}</h1><p>{{ t('contactsIntro') }}</p></div>
        <button type="button" class="secondary" [disabled]="mailBusy()" (click)="load()">{{ t('refresh') }}</button>
      </section>
      <div role="status" class="live">@if (loading()) { <p>{{ t('loadingContacts') }}</p> }</div>
      <div role="alert" class="live">@if (error(); as notice) { <p class="error">{{ show(notice) }}</p> }</div>
      <section class="import-panel" aria-labelledby="import-title">
        <div><p class="eyebrow">{{ t('importEyebrow') }}</p><h2 id="import-title">{{ t('importTitle') }}</h2><p>{{ t('importIntro') }}</p></div>
        <div class="import-controls"><label>{{ t('chooseXlsx') }}<input type="file" accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv" (change)="chooseFile($event)"></label><button type="button" class="secondary" [disabled]="!file() || importBusy()" (click)="preview()">{{ t('preview') }}</button></div>
        @if (inboxAvailable()) { <div class="inbox"><div class="panel-heading"><h3>{{ t('inboxTitle') }}</h3><button type="button" class="secondary" [disabled]="importBusy()" (click)="loadInbox(true)">{{ t('inboxScan') }}</button></div><p>{{ t('inboxIntro') }}</p><div role="alert" class="live">@if (inboxError(); as notice) { <p class="error">{{ show(notice) }}</p> }</div><ul>@for (item of inboxFiles(); track item.name) { <li><strong>{{ item.name }}</strong> · {{ inboxStatus(item) }}@if (item.imported_at) { · {{ t('inboxAlready', {date: item.imported_at}) }} }@if (item.status === 'valid') { <button type="button" class="link" [disabled]="importBusy()" (click)="previewInbox(item.name)" [attr.aria-label]="t('inboxPreviewFor', {name: item.name})">{{ t('preview') }}</button> }</li> } @empty { <li>{{ t('inboxEmpty') }}</li> }</ul></div> }
        <div role="status" class="live">@if (importMessage(); as notice) { <p>{{ show(notice) }}</p> }</div>
        <div role="alert" class="live">@if (importErrors().length) { <div><p>{{ t('importFailed') }}</p><ul>@for (notice of importErrors(); track $index) { <li>{{ show(notice) }}</li> }</ul></div> }</div>
        <div role="status" class="live">@if (previewToken() && previewWarnings().length) { <div class="warning"><p>{{ t('ignoredColumns') }}</p><ul>@for (notice of previewWarnings(); track $index) { <li>{{ show(notice) }}</li> }</ul></div> }</div>@if (previewToken()) { <div class="preview"><h3>{{ t('previewTitle', {n: previewRows().length}) }}</h3><ul>@for (item of previewRows(); track $index) { <li>{{ item["E-mail"] }} · {{ item["Abonnement à l’actualité du groupe"] === 'Oui' ? t('consentYes') : t('consentDenied') }}</li> }</ul><button type="button" class="primary" [disabled]="importBusy() || mailBusy()" (click)="confirmImport()">{{ t('confirmImport') }}</button></div> }
      </section>
      <section class="import-panel" aria-labelledby="mail-title">
        <p class="eyebrow">{{ t('mailEyebrow') }}</p><h2 id="mail-title">{{ t('mailTitle') }}</h2>
        <p>{{ t('mailIntro') }}</p>
        <div class="import-controls"><label>{{ t('mailLimit') }}<input type="number" min="1" max="50" [value]="mailLimit()" [disabled]="mailBusy() || !!prepared()" (input)="setMailLimit($event)"></label><label class="checkbox-label"><input type="checkbox" [checked]="phoneClause()" [disabled]="mailBusy() || !!prepared()" (change)="setPhoneClause($event)"> {{ t('phoneClause') }}</label><button type="button" class="secondary" [disabled]="!mailIds.length || mailBusy() || importBusy() || !!prepared()" (click)="prepareMail()">{{ t('preview') }}</button></div>
        <p>{{ t('limitNote') }}</p>
        <div role="status" class="live">@if (welcomedSelected) { <p>{{ t('welcomedExcluded', {n: welcomedSelected}) }}</p> }</div>
        <div role="alert" class="live">@if (mailError(); as notice) { <p class="error">{{ show(notice) }}</p> }</div>
        <div role="status" class="live">@if (mailMessage(); as notice) { <p>{{ show(notice) }}</p> }</div>
        @if (prepared(); as mail) { <div class="mail-preview"><p><strong>{{ t('recipients') }}</strong> {{ t('recipientsBcc', {n: recipientCount(mail)}) }}</p><p><strong>{{ t('subject') }}</strong> <span lang="fr">{{ mail.subject }}</span></p><pre lang="fr">{{ mail.body }}</pre>@if (lang() !== 'fr') { <p>{{ t('messageLanguageNote') }}</p> }<div class="mail-actions"><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('bcc')">{{ t('copyBcc') }}</button><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('subject')">{{ t('copySubject') }}</button><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('body')">{{ t('copyBody') }}</button><button type="button" class="primary" [disabled]="mailBusy() || importBusy()" (click)="recordMail()">{{ t('markSent') }}</button><button type="button" class="secondary" [disabled]="mailBusy()" (click)="discardMail()">{{ t('discardMail') }}</button></div><p>{{ t('markSentNote') }}</p><p>{{ t('preparedLocked') }}</p></div> }
      </section>
      <section class="import-panel" aria-labelledby="data-title">
        <p class="eyebrow">{{ t('dataEyebrow') }}</p><h2 id="data-title">{{ t('dataTitle') }}</h2>
        <p>{{ t('dataIntro') }}</p>
        <div class="import-controls"><label>{{ t('backupPass') }}<input type="password" autocomplete="new-password" minlength="12" maxlength="256" [value]="backupPass()" [disabled]="dataBusy()" (input)="setBackupPass($event)"></label><button type="button" class="secondary" [disabled]="backupPass().length < 12 || dataBusy()" (click)="downloadBackup()">{{ t('downloadBackup') }}</button></div>
        <div class="import-controls"><label>{{ t('backupFile') }}<input type="file" accept=".cfbackup" [disabled]="dataBusy()" (change)="chooseBackup($event)"></label><label>{{ t('restorePass') }}<input type="password" autocomplete="off" maxlength="256" [value]="restorePass()" [disabled]="dataBusy()" (input)="setRestorePass($event)"></label></div>
        <label class="checkbox-label"><input type="checkbox" [checked]="restoreConfirm()" [disabled]="dataBusy()" (change)="setRestoreConfirm($event)"> {{ t('restoreConfirm') }}</label>
        <button type="button" class="secondary" [disabled]="!backupFile() || restorePass().length < 12 || !restoreConfirm() || dataBusy()" (click)="restoreBackup()">{{ t('restore') }}</button>
        <div class="import-controls"><label class="checkbox-label"><input type="checkbox" [checked]="deleteConfirm()" [disabled]="dataBusy() || !selected().size" (change)="setDeleteConfirm($event)"> {{ t('deleteConfirm', {n: selected().size}) }}</label><button type="button" class="secondary danger" [disabled]="!selected().size || !deleteConfirm() || dataBusy() || mailBusy()" (click)="deleteSelected()">{{ t('deleteSelected') }}</button></div>
        <p>{{ t('deleteNote') }}</p>
        <div role="alert" class="live">@if (dataError(); as notice) { <p class="error">{{ show(notice) }}</p> }</div>
        <div role="status" class="live">@if (dataMessage(); as notice) { <p>{{ show(notice) }}</p> }</div>
      </section>
      @if (importStatus(); as status) { <section class="import-panel" aria-labelledby="status-title"><p class="eyebrow">{{ t('statusEyebrow') }}</p><h2 id="status-title">{{ t('statusTitle') }}</h2>
        <div role="alert" class="live">@if (status.storage === 'unavailable') { <p class="error">{{ t('statusStorage') }}</p> }</div>
        <dl class="status-grid">
          <div><dt>{{ t('statusLastImport') }}</dt><dd>{{ status.last_import ? t('statusImportLine', {date: when(status.last_import.at), source: sourceLabel(status.last_import.source), rows: status.last_import.rows}) : t('statusNever') }}</dd></div>
          <div><dt>{{ t('statusLastSync') }}</dt><dd>{{ status.last_inbox_import ? t('statusSyncLine', {date: when(status.last_inbox_import.at), rows: status.last_inbox_import.rows}) : t('statusNever') }}</dd></div>
          @if (status.imports; as imports) { <div><dt>{{ t('statusImports') }}</dt><dd>{{ t('statusImportsLine', {total: imports.total, upload: imports.upload, inbox: imports.inbox}) }}</dd></div> }
          @if (status.inbox; as box) {
            <div><dt>{{ t('statusInbox') }}</dt><dd>{{ t('statusInboxLine', {files: box.files, waiting: box.awaiting_confirmation, invalid: box.by_status.invalid, unreadable: box.by_status.unreadable, large: box.by_status.too_large}) }}</dd></div>
            <div><dt>{{ t('statusRowErrors') }}</dt><dd>{{ box.row_errors }}</dd></div>
            <div><dt>{{ t('statusLastScan') }}</dt><dd>{{ box.scanned_at ? when(box.scanned_at) : t('statusNever') }}@if (box.folder_error) { · {{ t('statusFolderError') }} }</dd></div>
          }
        </dl>
      </section> }
      <section [attr.aria-label]="t('statistics')" class="stats">
        <article><span>{{ t('statContacts') }}</span><strong>{{ contacts().length }}</strong></article>
        <article><span>{{ t('statAllowed') }}</span><strong>{{ allowedCount }}</strong></article>
        <article><span>{{ t('statFirst') }}</span><strong class="date">{{ firstDate }}</strong></article>
        <article><span>{{ t('statLast') }}</span><strong class="date">{{ lastDate }}</strong></article>
      </section>
      <section aria-labelledby="list-title" class="panel">
        <div class="panel-heading"><div><p class="eyebrow">{{ t('directory') }}</p><h2 id="list-title">{{ t('listTitle') }}</h2></div><span role="status">{{ t('listSummary', {n: filtered.length, s: selected().size}) }}</span></div>
        <div class="filters">
          <label>{{ t('search') }}<input type="search" [placeholder]="t('searchPlaceholder')" [value]="query()" (input)="setQuery($event)"></label>
          <label>{{ t('status') }}<select [value]="status()" (change)="setStatus($event)"><option value="">{{ t('allStatuses') }}</option>@for (value of statuses; track value) { <option [value]="value">{{ value }}</option> }</select></label>
          <label>{{ t('consent') }}<select [value]="consent()" (change)="setConsent($event)"><option value="">{{ t('all') }}</option><option value="yes">{{ t('allowed') }}</option><option value="no">{{ t('notAllowed') }}</option></select></label>
          <label>{{ t('from') }}<input type="date" [value]="from()" (input)="setFrom($event)"></label>
          <label>{{ t('until') }}<input type="date" [value]="until()" (input)="setUntil($event)"></label>
        </div>
        <div role="alert" class="live">@if (from() && until() && from() > until()) { <p class="error">{{ t('dateOrder') }}</p> }</div>
        @if (liftTarget(); as target) { <section class="lift-panel" aria-labelledby="lift-title" (keydown.escape)="cancelLift()"><h3 id="lift-title" tabindex="-1">{{ t('liftTitle', {email: target.email}) }}</h3><p>{{ t('liftIntro') }}</p><div class="import-controls"><label>{{ t('liftReason') }}<select [value]="liftReason()" [disabled]="dataBusy()" (change)="setLiftReason($event)"><option value="consent_verified">{{ t('reasonConsent') }}</option><option value="import_error">{{ t('reasonImport') }}</option></select></label><label class="checkbox-label"><input type="checkbox" [checked]="liftConfirm()" [disabled]="dataBusy()" (change)="setLiftConfirm($event)"> {{ t('liftConfirm') }}</label></div><div class="mail-actions"><button type="button" class="primary" [disabled]="!liftConfirm() || dataBusy()" (click)="confirmLift()">{{ t('liftSubmit') }}</button><button type="button" class="secondary" [disabled]="dataBusy()" (click)="cancelLift()">{{ t('cancel') }}</button></div></section> }
        <div role="alert" class="live">@if (liftError(); as notice) { <p class="error">{{ show(notice) }}</p> }</div>
        <div role="status" class="live">@if (liftMessage(); as notice) { <p>{{ show(notice) }}</p> }</div>
        <div class="table-wrap" [attr.aria-busy]="loading()"><table><caption class="sr-only">{{ t('tableCaption') }}</caption><thead><tr><th scope="col">{{ t('colSelect') }}</th><th scope="col">{{ t('colContact') }}</th><th scope="col">{{ t('colStatus') }}</th><th scope="col">{{ t('colRegistered') }}</th><th scope="col">{{ t('colConsent') }}</th><th scope="col">{{ t('colWelcome') }}</th></tr></thead><tbody>
          @for (contact of filtered; track contact.id) {
            <tr><td><input type="checkbox" [checked]="selected().has(contact.id)" [disabled]="mailBusy() || !!prepared()" (change)="toggle(contact.id, $event)" [attr.aria-label]="t('selectContact', {email: contact.email})"></td>
              <td><strong>{{ fullName(contact) }}</strong><span class="detail">{{ contact.email }}</span>@if (contact.telephone) { <span class="detail">{{ contact.telephone }}</span> }</td>
              <td>{{ contact.statut || '—' }}</td><td>{{ contact.registered_date }}</td><td><span class="badge" [class.allowed]="contact.eligible === 1">{{ contact.opted_out === 1 ? t('optedOut') : contact.eligible === 1 ? t('allowed') : t('notAllowed') }}</span>@if (contact.opted_out === 1) { <button type="button" class="link" [disabled]="dataBusy()" (click)="startLift(contact)" [attr.aria-label]="t('liftFor', {email: contact.email})">{{ t('lift') }}</button> } @else if (contact.opt_out_lifted_at) { <span class="detail">{{ t('liftedAt', {date: contact.opt_out_lifted_at}) }}</span> }</td><td>{{ contact.welcomed === 1 ? t('welcomeRecorded') : t('welcomeNone') }}@if (contact.welcomed_at) { <span class="detail">{{ t('welcomeAt', {date: contact.welcomed_at}) }}</span> }</td></tr>
          } @empty { <tr><td colspan="6" class="empty">{{ loading() ? t('loading') : t('noMatch') }}</td></tr> }
        </tbody></table></div>
      </section>
    </main>
  `,
  changeDetection: ChangeDetectionStrategy.Eager,
  styles: [`
    :host{--bg:#f5f7f5;--surface:#ffffff;--surface-2:#f5f8f6;--border:#dce5df;--field-border:#6b8579;--text:#192c2a;--muted:#596d65;--accent:#287263;--primary:#176c57;--on-primary:#ffffff;--link:#174c40;--error:#a02626;--danger-border:#c26a6a;--badge:#f2f3f1;--badge-text:#4d5c55;--allowed:#e7f5ed;--allowed-text:#136343;--focus:#178267;--warning-bg:#fff7e6;--warning-text:#5c3d00;--warning-border:#8a5a00;color-scheme:light}
    :host([data-theme=dark]){--bg:#0f1715;--surface:#17221f;--surface-2:#1d2a26;--border:#2c3d37;--field-border:#6f8a7f;--text:#e3ece8;--muted:#a9bab3;--accent:#7fd4b8;--primary:#7fd4b8;--on-primary:#0f1715;--link:#a6e9d2;--error:#ff9b9b;--danger-border:#b55f5f;--badge:#26332f;--badge-text:#c9d6d1;--allowed:#1f3d31;--allowed-text:#a6e9c8;--focus:#7fd4b8;--warning-bg:#2e2410;--warning-text:#f5d48a;--warning-border:#c99a3a;color-scheme:dark}
    @media (prefers-color-scheme: dark){:host([data-theme=system]){--bg:#0f1715;--surface:#17221f;--surface-2:#1d2a26;--border:#2c3d37;--field-border:#6f8a7f;--text:#e3ece8;--muted:#a9bab3;--accent:#7fd4b8;--primary:#7fd4b8;--on-primary:#0f1715;--link:#a6e9d2;--error:#ff9b9b;--danger-border:#b55f5f;--badge:#26332f;--badge-text:#c9d6d1;--allowed:#1f3d31;--allowed-text:#a6e9c8;--focus:#7fd4b8;--warning-bg:#2e2410;--warning-text:#f5d48a;--warning-border:#c99a3a;color-scheme:dark}}
    :host{display:block;color:var(--text);background:var(--bg);min-height:100vh;font-family:system-ui,-apple-system,sans-serif} *{box-sizing:border-box}
    .sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
    .skip{position:absolute;left:16px;top:-60px;z-index:10;background:var(--primary);color:var(--on-primary);padding:10px 16px;border-radius:7px;font-weight:600}.skip:focus{top:12px}
    header{display:flex;align-items:center;gap:22px;padding:20px max(24px,calc((100% - 1200px)/2));background:var(--surface);border-bottom:1px solid var(--border)}header img{height:auto;max-width:45%}.tagline{font-size:13px;color:var(--muted);border-left:1px solid var(--border);padding-left:20px}
    .prefs{margin-left:auto;display:flex;gap:12px}.prefs label{min-width:110px}
    main{max-width:1248px;margin:auto;padding:40px 24px 70px}main:focus{outline:none}.overview,.panel-heading{display:flex;align-items:end;justify-content:space-between;gap:20px}.eyebrow{font-size:11px;letter-spacing:.12em;font-weight:700;color:var(--accent);margin:0 0 8px}h1{font-size:32px;letter-spacing:-.03em;margin:0}h2{font-size:20px;margin:0}.overview p:not(.eyebrow){color:var(--muted);margin:8px 0 0}
    .secondary{background:var(--surface);border:1px solid var(--field-border);border-radius:7px;padding:10px 16px;color:var(--link);font-weight:600;cursor:pointer;min-height:40px}.primary{background:var(--primary);color:var(--on-primary);border:1px solid var(--primary);border-radius:7px;padding:10px 16px;font-weight:600;cursor:pointer;min-height:40px}button:disabled{opacity:.5;cursor:not-allowed}
    .import-panel{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:22px;margin:24px 0 0}.import-panel p:not(.eyebrow){font-size:13px;color:var(--muted)}.import-controls{display:flex;flex-wrap:wrap;align-items:end;gap:12px}.import-controls label{max-width:360px}.import-panel .import-controls+.import-controls{margin-top:12px}
    .preview{margin-top:18px}.preview ul{max-height:180px;overflow:auto;font-size:13px}.warning{border-left:4px solid var(--warning-border);background:var(--warning-bg);color:var(--warning-text);padding:8px 12px;border-radius:4px;margin:10px 0}.warning p{margin:0;font-weight:600}.warning ul{margin:6px 0 0}.checkbox-label{display:flex;align-items:center;gap:8px;max-width:360px}.checkbox-label input{flex:none}.mail-preview pre{white-space:pre-wrap;background:var(--surface-2);padding:14px;border-radius:6px;font:inherit}.mail-actions{display:flex;flex-wrap:wrap;gap:8px}.danger{color:var(--error);border-color:var(--danger-border)}.link{background:none;border:0;padding:4px 0;margin-left:8px;color:var(--link);text-decoration:underline;font:inherit;font-size:12px;cursor:pointer;min-height:24px}.status-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:12px 0 0}.status-grid div{background:var(--surface-2);border-radius:6px;padding:10px 12px}.status-grid dt{font-size:12px;color:var(--muted)}.status-grid dd{margin:4px 0 0;font-weight:600}.inbox{border-top:1px solid var(--border);margin-top:16px;padding-top:12px}.inbox h3{margin:0;font-size:15px}.inbox ul{font-size:13px;padding-left:18px}.inbox li{margin:4px 0}.lift-panel{border:1px solid var(--field-border);border-radius:8px;padding:16px;margin:0 0 16px;background:var(--surface-2)}.lift-panel h3{margin:0 0 6px;font-size:16px}.lift-panel h3:focus{outline:3px solid var(--focus);outline-offset:2px}.lift-panel p{font-size:13px;color:var(--muted)}
    .stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:28px 0}.stats article{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:20px;display:grid;gap:12px}.stats span,.panel-heading span{font-size:13px;color:var(--muted)}.stats strong{font-size:28px;font-weight:650}.stats strong.date{font-size:18px}
    .panel{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:24px}.filters{display:grid;grid-template-columns:2fr 1.3fr 1.1fr 1fr 1fr;gap:12px;margin:24px 0}label{display:grid;gap:7px;font-size:12px;font-weight:650}
    input,select{width:100%;min-height:40px;border:1px solid var(--field-border);border-radius:6px;padding:8px;background:var(--surface);color:var(--text);font:inherit}input[type=checkbox]{width:20px;min-height:20px;accent-color:var(--primary)}input:focus-visible,select:focus-visible,button:focus-visible,a:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
    .table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:720px;text-align:left;font-size:14px}th{font-size:12px;color:var(--muted);background:var(--surface-2)}th,td{padding:14px 12px;border-bottom:1px solid var(--border)}td strong{font-weight:650}.detail{display:block;color:var(--muted);font-size:12px;margin-top:3px}
    .badge{display:inline-block;padding:5px 9px;border-radius:5px;background:var(--badge);color:var(--badge-text);font-size:12px}.badge.allowed{background:var(--allowed);color:var(--allowed-text)}.empty{text-align:center;color:var(--muted);padding:35px}.error{color:var(--error)}
    @media(max-width:850px){.stats{grid-template-columns:repeat(2,1fr)}.filters{grid-template-columns:repeat(2,1fr)}header{flex-wrap:wrap}.prefs{margin-left:0}}@media(max-width:520px){main{padding:26px 16px}header{padding:16px}.tagline{display:none}.overview,.panel-heading{align-items:start;flex-direction:column}.panel{padding:18px}.filters{grid-template-columns:1fr}.stats article{padding:14px}.stats strong{font-size:24px}}
    @media (forced-colors: active){.badge,.skip,.primary,.secondary{border:1px solid CanvasText}}
  `],
})
class ContactFlowApp {
  readonly contacts = signal<Contact[]>([]); readonly loading = signal(true); readonly error = signal<Notice | null>(null);
  readonly query = signal(''); readonly status = signal(''); readonly consent = signal('');
  readonly from = signal(''); readonly until = signal(''); readonly selected = signal<Set<number>>(new Set());
  readonly file = signal<File | null>(null); readonly importBusy = signal(false); readonly importMessage = signal<Notice | null>(null);
  readonly mailLimit = signal(50); readonly phoneClause = signal(false); readonly mailBusy = signal(false);
  readonly mailError = signal<Notice | null>(null); readonly mailMessage = signal<Notice | null>(null); readonly prepared = signal<PreparedMessage | null>(null);
  readonly backupPass = signal(''); readonly restorePass = signal(''); readonly backupFile = signal<File | null>(null);
  readonly restoreConfirm = signal(false); readonly deleteConfirm = signal(false); readonly dataBusy = signal(false);
  readonly dataError = signal<Notice | null>(null); readonly dataMessage = signal<Notice | null>(null);
  readonly liftTarget = signal<Contact | null>(null); readonly liftReason = signal<LiftReason>('consent_verified'); readonly liftConfirm = signal(false);
  readonly liftError = signal<Notice | null>(null); readonly liftMessage = signal<Notice | null>(null);
  readonly importErrors = signal<Notice[]>([]); readonly previewToken = signal(''); readonly previewRows = signal<PreviewRow[]>([]); readonly previewWarnings = signal<Notice[]>([]);
  readonly inboxAvailable = signal(false); readonly inboxFiles = signal<InboxFile[]>([]); readonly inboxName = signal(''); readonly inboxError = signal<Notice | null>(null); readonly importStatus = signal<ImportStatus | null>(null);
  readonly lang = signal<Lang>(this.initialLang()); readonly theme = signal<Theme>(this.initialTheme());
  constructor() {
    effect(() => { document.documentElement.lang = this.lang(); });
    void this.load(); void this.loadInbox(); void this.resumeMail();
  }
  /** After a page reload, bring back a message still pending on the server so it can be recorded or discarded. */
  private async resumeMail(): Promise<void> {
    const token = pendingToken(); if (!token) return;
    this.mailBusy.set(true);
    try {
      const response = await fetch('/api/manual-mail/resume', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token})});
      const value: unknown = await response.json().catch(() => null);
      if (response.ok && isPrepared(value)) { this.prepared.set(value); return; }
      // Forget the token only on a definitive answer that the preparation no longer exists (#42 review):
      // a 400 carrying the server's explanation. A 5xx, an interrupted body or an odd reply keeps it.
      const error = serverError(value);
      if (response.status === 400 && error) { keepPendingToken(null); this.mailError.set({server: error}); return; }
      this.mailError.set({key: 'resumeRetry'});
    } catch { this.mailError.set({key: 'resumeRetry'}); }
    finally { this.mailBusy.set(false); }
  }
  private initialLang(): Lang { const value = stored('contactflow-lang'); return isLang(value) ? value : navigator.language.toLowerCase().startsWith('en') ? 'en' : 'fr'; }
  private initialTheme(): Theme { const value = stored('contactflow-theme'); return isTheme(value) ? value : 'system'; }
  setLang(e: Event): void { const value = this.value(e); if (isLang(value)) { this.lang.set(value); store('contactflow-lang', value); } }
  setTheme(e: Event): void { const value = this.value(e); if (isTheme(value)) { this.theme.set(value); store('contactflow-theme', value); } }
  t(key: MessageKey, params?: Record<string, string | number>): string { return translate(this.lang(), key, params); }
  show(notice: Notice): string { return 'server' in notice ? translateServer(this.lang(), notice.server) : this.t(notice.key, notice.params); }
  async load(): Promise<void> {
    this.loading.set(true); this.error.set(null); this.selected.set(new Set());
    try {
      const response = await fetch('/api/contacts', { cache: 'no-store' });
      if (!response.ok) throw new Error('request failed');
      const data: unknown = await response.json();
      if (typeof data !== 'object' || data === null || !('contacts' in data) || !Array.isArray(data.contacts) || !data.contacts.every(isContact)) throw new Error('invalid response');
      this.contacts.set(data.contacts); this.selected.set(new Set());
    } catch { this.error.set({key: 'loadError'}); }
    finally { this.loading.set(false); void this.loadStatus(); }
  }
  chooseFile(event: Event): void {
    this.file.set(event.target instanceof HTMLInputElement ? event.target.files?.item(0) ?? null : null);
    this.previewToken.set(''); this.inboxName.set(''); this.previewRows.set([]); this.previewWarnings.set([]); this.importErrors.set([]); this.importMessage.set(null);
  }
  async preview(): Promise<void> {
    const file = this.file(); if (!file) return;
    this.importBusy.set(true); this.previewToken.set(''); this.previewWarnings.set([]); this.importErrors.set([]); this.importMessage.set(null);
    try {
      this.inboxName.set('');
      await this.applyPreview(await fetch('/api/import/preview', {method:'POST', headers:{'Content-Type':importType(file)}, body:file}));
    } catch { this.importErrors.set([{key: 'previewFileError'}]); }
    finally { this.importBusy.set(false); }
  }
  async previewInbox(name: string): Promise<void> {
    this.importBusy.set(true); this.previewToken.set(''); this.previewWarnings.set([]); this.importErrors.set([]); this.importMessage.set(null);
    try {
      this.file.set(null); this.inboxName.set(name);
      await this.applyPreview(await this.postJson('/api/inbox/preview', {name}));
    } catch { this.importErrors.set([{key: 'previewFileError'}]); }
    finally { this.importBusy.set(false); }
  }
  private async applyPreview(response: Response): Promise<void> {
    const value: unknown = await response.json();
    if (typeof value !== 'object' || value === null) throw new Error('invalid response');
    if (!response.ok) { this.importErrors.set(['error' in value && typeof value.error === 'string' ? {server: value.error} : {key: 'previewImpossible'}]); return; }
    if (!('rows' in value) || !Array.isArray(value.rows) || !value.rows.every(isPreviewRow) || !('errors' in value) || !Array.isArray(value.errors) || !value.errors.every((v: unknown) => typeof v === 'string') || !('token' in value)) throw new Error('invalid response');
    this.previewRows.set(value.rows); this.importErrors.set(value.errors.map((message: string) => ({server: message})));
    this.previewWarnings.set('warnings' in value && Array.isArray(value.warnings) ? value.warnings.filter((v: unknown): v is string => typeof v === 'string').map(message => ({server: message})) : []); this.previewToken.set(typeof value.token === 'string' ? value.token : '');
    if (!value.rows.length && !value.errors.length) this.importMessage.set({key: 'noRows'});
  }
  async confirmImport(): Promise<void> {
    const inboxName = this.inboxName(); const token = this.previewToken();
    if (inboxName && token) { await this.confirmInbox(inboxName, token); return; }
    const file = this.file(); if (!file || !token) return;
    this.importBusy.set(true); this.previewToken.set('');
    try {
      const response = await fetch('/api/import/confirm', {method:'POST', headers:{'Content-Type':importType(file),'X-ContactFlow-Preview':token}, body:file});
      if (!response.ok) throw new Error('import failed');
      this.previewRows.set([]); this.previewWarnings.set([]); this.importMessage.set({key: 'importConfirmed'}); await this.load();
    } catch { this.importErrors.set([{key: 'importRetry'}]); }
    finally { this.importBusy.set(false); }
  }
  private async confirmInbox(name: string, token: string): Promise<void> {
    this.importBusy.set(true); this.previewToken.set('');
    try {
      const response = await this.postJson('/api/inbox/confirm', {name, token, confirm: true});
      const value: unknown = await response.json();
      if (!response.ok) { this.importErrors.set([typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? {server: value.error} : {key: 'importRetry'}]); return; }
      const count = (field: string): number => typeof value === 'object' && value !== null && field in value ? Number(Object.fromEntries(Object.entries(value))[field]) : 0;
      this.previewRows.set([]); this.previewWarnings.set([]); this.inboxName.set('');
      this.importMessage.set({key: 'inboxImported', params: {n: count('imported'), created: count('new'), changed: count('changed'), same: count('unchanged')}});
      await this.load(); await this.loadInbox();
    } catch { this.importErrors.set([{key: 'importRetry'}]); }
    finally { this.importBusy.set(false); }
  }
  async loadInbox(scan = false): Promise<void> {
    try {
      const response = scan ? await this.postJson('/api/inbox/scan', {}) : await fetch('/api/inbox', {cache: 'no-store'});
      if (response.status === 404) { this.inboxAvailable.set(false); return; }
      const value: unknown = await response.json();
      if (!response.ok || typeof value !== 'object' || value === null || !('files' in value) || !Array.isArray(value.files) || !value.files.every(isInboxFile)) throw new Error('invalid response');
      this.inboxAvailable.set(true); this.inboxFiles.set(value.files);
      this.inboxError.set('error' in value && typeof value.error === 'string' && value.error ? {server: value.error} : null);
    } catch { this.inboxError.set({key: 'inboxLoadError'}); }
    void this.loadStatus();
  }
  async loadStatus(): Promise<void> {
    try {
      const response = await fetch('/api/import/status', {cache: 'no-store'});
      const value: unknown = await response.json();
      this.importStatus.set(response.ok && isImportStatus(value) ? value : null);
    } catch { this.importStatus.set(null); }
  }
  when(iso: string): string { const date = new Date(iso); return Number.isNaN(date.getTime()) ? iso : date.toLocaleString(this.lang() === 'fr' ? 'fr-FR' : 'en-GB'); }
  sourceLabel(source: string): string { return this.t(source === 'inbox' ? 'statusSourceInbox' : 'statusSourceUpload'); }
  inboxStatus(item: InboxFile): string {
    const key: MessageKey = item.status === 'valid' ? 'inboxValid' : item.status === 'invalid' ? 'inboxInvalid' : item.status === 'unreadable' ? 'inboxUnreadable' : 'inboxTooLarge';
    return this.t(key, {rows: item.rows, errors: item.errors});
  }
  setMailLimit(event: Event): void { if (this.prepared()) return; const value = Math.trunc(Number(this.value(event))); this.mailLimit.set(Math.min(50, Math.max(1, Number.isFinite(value) ? value : 50))); }
  setPhoneClause(event: Event): void { if (this.prepared()) return; this.phoneClause.set(event.target instanceof HTMLInputElement && event.target.checked); }
  async prepareMail(): Promise<void> {
    const ids = this.mailIds; const limit = this.mailLimit(); const includePhone = this.phoneClause();
    this.mailBusy.set(true); this.mailError.set(null); this.mailMessage.set(null); this.prepared.set(null);
    try {
      const response = await fetch('/api/manual-mail/prepare', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ids,limit,include_phone:includePhone})});
      const value: unknown = await response.json();
      if (!response.ok) { this.mailError.set(typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? {server: value.error} : {key: 'prepareImpossible'}); return; }
      if (!isPrepared(value)) throw new Error('invalid response');
      if (limit !== this.mailLimit() || includePhone !== this.phoneClause() || ids.length !== this.mailIds.length || ids.some((id, i) => id !== this.mailIds[i])) throw new Error('stale selection');
      this.prepared.set(value); keepPendingToken(value.token);
    } catch { this.mailError.set({key: 'prepareRetry'}); }
    finally { this.mailBusy.set(false); }
  }
  /** Copies from the message already prepared: copying never issues a new token. */
  async copyMail(field: 'bcc' | 'subject' | 'body'): Promise<void> {
    const message = this.prepared(); if (!message) return;
    this.mailError.set(null);
    try { await navigator.clipboard.writeText(message[field]); this.mailMessage.set({key: 'copied'}); } catch { this.mailError.set({key: 'prepareRetry'}); }
  }
  recipientCount(message: PreparedMessage): number { return message.bcc.split('; ').filter(Boolean).length; }
  /** Explicit discard only: refreshes, imports, restores, deletions and reloads keep a prepared message (#13, #40). */
  async discardMail(): Promise<void> {
    const message = this.prepared(); if (!message) return;
    this.mailBusy.set(true); this.mailError.set(null); this.mailMessage.set(null);
    try {
      // The message is cleared only once the server has released its contacts.
      const response = await fetch('/api/manual-mail/discard', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:message.token})});
      if (!response.ok) throw new Error('discard failed');
      this.prepared.set(null); keepPendingToken(null);
    } catch { this.mailError.set({key: 'discardRetry'}); }
    finally { this.mailBusy.set(false); }
  }
  async recordMail(): Promise<void> {
    const message = this.prepared(); if (!message) return;
    this.mailBusy.set(true); this.mailError.set(null);
    try {
      const response = await fetch('/api/manual-mail/record', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:message.token,sent:true})});
      if (response.status === 400) {
        // Only an expired preparation is refused now; the server message says how to record without resending.
        const value: unknown = await response.json().catch(() => null);
        this.prepared.set(null); keepPendingToken(null);
        const error = serverError(value);
        this.mailError.set(error ? {server: error} : {key: 'recordRetry'});
        return;
      }
      if (!response.ok) throw new Error('record failed');
      this.prepared.set(null); keepPendingToken(null); await this.load(); this.mailMessage.set({key: 'recorded'});
    } catch { this.mailError.set({key: 'recordRetry'}); }
    finally { this.mailBusy.set(false); }
  }
  setBackupPass(e: Event): void { this.backupPass.set(this.value(e)); }
  setRestorePass(e: Event): void { this.restorePass.set(this.value(e)); }
  setRestoreConfirm(e: Event): void { this.restoreConfirm.set(e.target instanceof HTMLInputElement && e.target.checked); }
  setDeleteConfirm(e: Event): void { this.deleteConfirm.set(e.target instanceof HTMLInputElement && e.target.checked); }
  chooseBackup(e: Event): void { this.backupFile.set(e.target instanceof HTMLInputElement ? e.target.files?.[0] ?? null : null); }
  private async errorOf(response: Response, fallback: MessageKey): Promise<Notice> {
    try { const value: unknown = await response.json(); return typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? {server: value.error} : {key: fallback}; }
    catch { return {key: fallback}; }
  }
  private async postJson(url: string, body: unknown): Promise<Response> {
    return fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  }
  async downloadBackup(): Promise<void> {
    this.dataBusy.set(true); this.dataError.set(null); this.dataMessage.set(null);
    try {
      const response = await this.postJson('/api/backup', {passphrase: this.backupPass()});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'backupImpossible')); return; }
      const name = /filename="([\w.-]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'contactflow.cfbackup';
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = name; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      this.backupPass.set(''); this.dataMessage.set({key: 'backupDone'});
    } catch { this.dataError.set({key: 'backupRetry'}); }
    finally { this.dataBusy.set(false); }
  }
  async restoreBackup(): Promise<void> {
    const file = this.backupFile(); if (!file || !this.restoreConfirm()) return;
    this.dataBusy.set(true); this.dataError.set(null); this.dataMessage.set(null);
    try {
      const bytes = new Uint8Array(await file.arrayBuffer()); let binary = '';
      for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      const response = await this.postJson('/api/restore', {passphrase: this.restorePass(), backup: btoa(binary), confirm: true});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'restoreImpossible')); return; }
      this.restorePass.set(''); this.restoreConfirm.set(false); await this.load(); this.dataMessage.set({key: 'restoreDone'});
    } catch { this.dataError.set({key: 'restoreRetry'}); }
    finally { this.dataBusy.set(false); }
  }
  startLift(contact: Contact): void {
    this.liftTarget.set(contact); this.liftReason.set('consent_verified'); this.liftConfirm.set(false); this.liftError.set(null); this.liftMessage.set(null);
    setTimeout(() => document.getElementById('lift-title')?.focus(), 0);
  }
  cancelLift(): void { this.liftTarget.set(null); this.liftConfirm.set(false); }
  setLiftReason(e: Event): void { const value = this.value(e); if (value === 'consent_verified' || value === 'import_error') this.liftReason.set(value); }
  setLiftConfirm(e: Event): void { this.liftConfirm.set(e.target instanceof HTMLInputElement && e.target.checked); }
  async confirmLift(): Promise<void> {
    const target = this.liftTarget(); if (!target || !this.liftConfirm()) return;
    this.dataBusy.set(true); this.liftError.set(null); this.liftMessage.set(null);
    try {
      const response = await this.postJson('/api/contacts/opt-out/lift', {id: target.id, reason: this.liftReason(), confirm: true});
      if (!response.ok) { this.liftError.set(await this.errorOf(response, 'liftImpossible')); return; }
      this.cancelLift(); await this.load(); this.liftMessage.set({key: 'liftDone'});
    } catch { this.liftError.set({key: 'liftRetry'}); }
    finally { this.dataBusy.set(false); }
  }
  async deleteSelected(): Promise<void> {
    const ids = [...this.selected()]; if (!ids.length || !this.deleteConfirm()) return;
    this.dataBusy.set(true); this.dataError.set(null); this.dataMessage.set(null);
    try {
      const response = await this.postJson('/api/contacts/delete', {ids, confirm: true});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'deleteImpossible')); return; }
      this.deleteConfirm.set(false); await this.load(); this.dataMessage.set({key: 'deleteDone', params: {n: ids.length}});
    } catch { this.dataError.set({key: 'deleteRetry'}); }
    finally { this.dataBusy.set(false); }
  }
  /** Selected contacts a welcome can still be prepared for: already welcomed ones are left out. */
  get mailIds(): number[] { const welcomed = new Set(this.contacts().filter(c => c.welcomed === 1).map(c => c.id)); return [...this.selected()].filter(id => !welcomed.has(id)); }
  get welcomedSelected(): number { return this.selected().size - this.mailIds.length; }
  get statuses(): string[] { return [...new Set(this.contacts().map(c => c.statut).filter(Boolean))].sort(); }
  get allowedCount(): number { return this.contacts().filter(c => c.eligible === 1).length; }
  get firstDate(): string { return this.dateRange[0] ?? '—'; }
  get lastDate(): string { return this.dateRange.at(-1) ?? '—'; }
  get dateRange(): string[] { return this.contacts().map(c => c.registered_date).sort(); }
  get filtered(): Contact[] {
    const q = this.query().trim().toLocaleLowerCase();
    return this.contacts().filter(c => {
      const d = c.registered_date;
      return (!q || [c.nom,c.prenom,c.pseudo,c.email].some(v => v.toLocaleLowerCase().includes(q)))
        && (!this.status() || c.statut === this.status())
        && (!this.consent() || (this.consent() === 'yes') === (c.eligible === 1))
        && (!this.from() || d >= this.from()) && (!this.until() || d <= this.until());
    });
  }
  fullName(c: Contact): string { return [c.prenom, c.nom].filter(Boolean).join(' ') || c.pseudo || this.t('noName'); }
  private value(e: Event): string { return e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement ? e.target.value : ''; }
  setQuery(e: Event): void { this.query.set(this.value(e)); } setStatus(e: Event): void { this.status.set(this.value(e)); }
  setConsent(e: Event): void { this.consent.set(this.value(e)); } setFrom(e: Event): void { this.from.set(this.value(e)); }
  setUntil(e: Event): void { this.until.set(this.value(e)); }
  toggle(id: number, event: Event): void {
    if (this.mailBusy() || this.prepared()) return;
    const next = new Set(this.selected());
    if (event.target instanceof HTMLInputElement && event.target.checked) next.add(id); else next.delete(id);
    this.selected.set(next); this.mailMessage.set(null); this.deleteConfirm.set(false);
  }
}

void bootstrapApplication(ContactFlowApp);

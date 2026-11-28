import { Component, signal } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

interface PreviewRow { "E-mail": string; "Abonnement à l’actualité du groupe": string; }

function isPreviewRow(value: unknown): value is PreviewRow {
  if (typeof value !== "object" || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  return typeof item["E-mail"] === "string" && typeof item["Abonnement à l’actualité du groupe"] === "string";
}

interface PreparedMessage { bcc: string; subject: string; body: string; token: string; }

function isPrepared(value: unknown): value is PreparedMessage {
  if (typeof value !== "object" || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  return ["bcc", "subject", "body", "token"].every(field => typeof item[field] === "string");
}

interface Contact {
  id: number; eligible: number; welcomed: number; welcomed_at: string | null; statut: string; pseudo: string; nom: string;
  prenom: string; email: string; telephone: string; adresse: string; registered_at: string; registered_date: string;
}

function isContact(value: unknown): value is Contact {
  if (typeof value !== 'object' || value === null) return false;
  const item: Record<string, unknown> = Object.fromEntries(Object.entries(value));
  const fields = ['statut', 'pseudo', 'nom', 'prenom', 'email', 'telephone', 'adresse', 'registered_at', 'registered_date'];
  return Number.isInteger(item['id']) && (item['eligible'] === 0 || item['eligible'] === 1) && (item['welcomed'] === 0 || item['welcomed'] === 1) && (item['welcomed_at'] === null || typeof item['welcomed_at'] === 'string')
    && fields.every(field => typeof item[field] === 'string');
}

@Component({
  selector: 'contactflow-root',
  template: `
    <header><img src="assets/logo.svg" alt="ContactFlow" width="185"><span>Gestion locale des contacts</span></header>
    <main>
      <section aria-labelledby="overview-title" class="overview">
        <div><p class="eyebrow">VUE D’ENSEMBLE</p><h1 id="overview-title">Contacts</h1><p>Retrouvez et sélectionnez vos contacts administratifs.</p></div>
        <button type="button" class="secondary" [disabled]="mailBusy()" (click)="load()">Actualiser</button>
      </section>
      @if (loading()) { <p role="status">Chargement des contacts…</p> }
      @if (error()) { <p role="alert" class="error">{{ error() }}</p> }
      <section class="import-panel" aria-labelledby="import-title">
        <div><p class="eyebrow">FICHIER XLSX</p><h2 id="import-title">Importer des contacts</h2><p>Vérifiez le contenu avant de confirmer l’import.</p></div>
        <div class="import-controls"><label>Choisir un fichier XLSX<input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" (change)="chooseFile($event)"></label><button type="button" class="secondary" [disabled]="!file() || importBusy()" (click)="preview()">Prévisualiser</button></div>
        @if (importMessage()) { <p role="status">{{ importMessage() }}</p> }
        @if (importErrors().length) { <div role="alert"><p>Import impossible :</p><ul>@for (message of importErrors(); track $index) { <li>{{ message }}</li> }</ul></div> }
        @if (previewToken()) { <div class="preview"><h3>Prévisualisation · {{ previewRows().length }} ligne(s)</h3>@if (previewWarnings().length) { <div role="status" class="warning"><p>Avertissement : ces colonnes ne seront pas importées.</p><ul>@for (message of previewWarnings(); track $index) { <li>{{ message }}</li> }</ul></div> }<ul>@for (item of previewRows(); track $index) { <li>{{ item["E-mail"] }} · {{ item["Abonnement à l’actualité du groupe"] === 'Oui' ? 'Abonnement : Oui' : 'Abonnement : non autorisé' }}</li> }</ul><button type="button" class="primary" [disabled]="importBusy() || mailBusy()" (click)="confirmImport()">Confirmer l’import</button></div> }
      </section>
      <section class="import-panel" aria-labelledby="mail-title">
        <p class="eyebrow">COMMUNICATION MANUELLE</p><h2 id="mail-title">Préparer un message de bienvenue</h2>
        <p>Sélectionnez des contacts autorisés. Vérifiez le texte et envoyez-le vous-même avec les destinataires en Cci.</p>
        <div class="import-controls"><label>Limite de destinataires par message<input type="number" min="1" max="500" [value]="mailLimit()" [disabled]="mailBusy()" (input)="setMailLimit($event)"></label><label class="checkbox-label"><input type="checkbox" [checked]="phoneClause()" [disabled]="mailBusy()" (change)="setPhoneClause($event)"> Ajouter la clause téléphone (contacts sans téléphone uniquement)</label><button type="button" class="secondary" [disabled]="!selected().size || mailBusy() || importBusy()" (click)="prepareMail()">Prévisualiser</button></div>
        <p>Limite configurable : elle ne garantit pas la livraison par votre messagerie.</p>
        @if (mailError()) { <p role="alert" class="error">{{ mailError() }}</p> }
        @if (mailMessage()) { <p role="status">{{ mailMessage() }}</p> }
        @if (prepared(); as mail) { <div class="mail-preview"><p><strong>Destinataires :</strong> {{ selected().size }} en Cci</p><p><strong>Objet :</strong> {{ mail.subject }}</p><pre>{{ mail.body }}</pre><div class="mail-actions"><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('bcc')">Copier les Cci</button><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('subject')">Copier l’objet</button><button type="button" class="secondary" [disabled]="mailBusy() || importBusy()" (click)="copyMail('body')">Copier le message</button><button type="button" class="primary" [disabled]="mailBusy() || importBusy()" (click)="recordMail()">J’ai envoyé ce message</button></div><p>Enregistrez uniquement après l’envoi effectif dans votre messagerie.</p></div> }
      </section>
      <section class="import-panel" aria-labelledby="data-title">
        <p class="eyebrow">DONNÉES LOCALES</p><h2 id="data-title">Sauvegarde, restauration et suppression</h2>
        <p>La sauvegarde est chiffrée avec votre phrase secrète (12 caractères minimum), indépendamment de la clé locale. Conservez-la hors de cet ordinateur ; sans la phrase secrète, elle est irrécupérable.</p>
        <div class="import-controls"><label>Phrase secrète de sauvegarde<input type="password" autocomplete="new-password" minlength="12" maxlength="256" [value]="backupPass()" [disabled]="dataBusy()" (input)="setBackupPass($event)"></label><button type="button" class="secondary" [disabled]="backupPass().length < 12 || dataBusy()" (click)="downloadBackup()">Télécharger une sauvegarde chiffrée</button></div>
        <div class="import-controls"><label>Fichier de sauvegarde<input type="file" accept=".cfbackup" [disabled]="dataBusy()" (change)="chooseBackup($event)"></label><label>Phrase secrète du fichier<input type="password" autocomplete="off" maxlength="256" [value]="restorePass()" [disabled]="dataBusy()" (input)="setRestorePass($event)"></label></div>
        <label class="checkbox-label"><input type="checkbox" [checked]="restoreConfirm()" [disabled]="dataBusy()" (change)="setRestoreConfirm($event)"> Je remplace les contacts actuels par cette sauvegarde (les désinscriptions, suppressions et envois enregistrés depuis sont conservés)</label>
        <button type="button" class="secondary" [disabled]="!backupFile() || restorePass().length < 12 || !restoreConfirm() || dataBusy()" (click)="restoreBackup()">Restaurer</button>
        <div class="import-controls"><label class="checkbox-label"><input type="checkbox" [checked]="deleteConfirm()" [disabled]="dataBusy() || !selected().size" (change)="setDeleteConfirm($event)"> Je confirme la suppression définitive de {{ selected().size }} contact(s) sélectionné(s)</label><button type="button" class="secondary danger" [disabled]="!selected().size || !deleteConfirm() || dataBusy() || mailBusy()" (click)="deleteSelected()">Supprimer la sélection</button></div>
        <p>Une empreinte pseudonyme de l’adresse est conservée pour maintenir une désinscription ou un envoi enregistré si le contact est réimporté.</p>
        @if (dataError()) { <p role="alert" class="error">{{ dataError() }}</p> }
        @if (dataMessage()) { <p role="status">{{ dataMessage() }}</p> }
      </section>
      <section aria-label="Statistiques" class="stats">
        <article><span>Contacts</span><strong>{{ contacts().length }}</strong></article>
        <article><span>Abonnement autorisé</span><strong>{{ allowedCount }}</strong></article>
        <article><span>Première inscription</span><strong class="date">{{ firstDate }}</strong></article>
        <article><span>Dernière inscription</span><strong class="date">{{ lastDate }}</strong></article>
      </section>
      <section aria-labelledby="list-title" class="panel">
        <div class="panel-heading"><div><p class="eyebrow">RÉPERTOIRE</p><h2 id="list-title">Liste des contacts</h2></div><span>{{ filtered.length }} résultat(s) · {{ selected().size }} sélectionné(s)</span></div>
        <div class="filters">
          <label>Rechercher<input type="search" placeholder="Nom, pseudo ou e-mail" [value]="query()" (input)="setQuery($event)"></label>
          <label>Statut<select [value]="status()" (change)="setStatus($event)"><option value="">Tous les statuts</option>@for (value of statuses; track value) { <option [value]="value">{{ value }}</option> }</select></label>
          <label>Abonnement<select [value]="consent()" (change)="setConsent($event)"><option value="">Tous</option><option value="yes">Autorisé</option><option value="no">Non autorisé</option></select></label>
          <label>Inscrit depuis<input type="date" [value]="from()" (input)="setFrom($event)"></label>
          <label>Inscrit jusqu’au<input type="date" [value]="until()" (input)="setUntil($event)"></label>
        </div>
        @if (from() && until() && from() > until()) { <p role="alert" class="error">La date de début doit précéder la date de fin.</p> }
        <div class="table-wrap"><table><thead><tr><th scope="col">Sélection</th><th scope="col">Contact</th><th scope="col">Statut</th><th scope="col">Inscription</th><th scope="col">Abonnement</th><th scope="col">Bienvenue</th></tr></thead><tbody>
          @for (contact of filtered; track contact.id) {
            <tr><td><input type="checkbox" [checked]="selected().has(contact.id)" [disabled]="mailBusy()" (change)="toggle(contact.id, $event)" [attr.aria-label]="'Sélectionner ' + contact.email"></td>
              <td><strong>{{ fullName(contact) }}</strong><span class="detail">{{ contact.email }}</span>@if (contact.telephone) { <span class="detail">{{ contact.telephone }}</span> }</td>
              <td>{{ contact.statut || '—' }}</td><td>{{ contact.registered_date }}</td><td><span class="badge" [class.allowed]="contact.eligible === 1">{{ contact.eligible === 1 ? 'Autorisé' : 'Non autorisé' }}</span></td><td>{{ contact.welcomed === 1 ? 'Envoi enregistré' : 'Non enregistré' }}@if (contact.welcomed_at) { <span class="detail">Enregistré le {{ contact.welcomed_at }} UTC</span> }</td></tr>
          } @empty { <tr><td colspan="6" class="empty">{{ loading() ? 'Chargement…' : 'Aucun contact ne correspond à ces critères.' }}</td></tr> }
        </tbody></table></div>
      </section>
    </main>
  `,
  styles: [`
    :host{display:block;color:#192c2a;background:#f5f7f5;min-height:100vh;font-family:system-ui,-apple-system,sans-serif} *{box-sizing:border-box} header{display:flex;align-items:center;gap:22px;padding:20px max(24px,calc((100% - 1200px)/2));background:#fff;border-bottom:1px solid #dce5df}header img{height:auto;max-width:45%}header span{font-size:13px;color:#596d65;border-left:1px solid #dce5df;padding-left:20px}main{max-width:1248px;margin:auto;padding:40px 24px 70px}.overview,.panel-heading{display:flex;align-items:end;justify-content:space-between;gap:20px}.eyebrow{font-size:11px;letter-spacing:.12em;font-weight:700;color:#287263;margin:0 0 8px}h1{font-size:32px;letter-spacing:-.03em;margin:0}h2{font-size:20px;margin:0}.overview p:not(.eyebrow){color:#596d65;margin:8px 0 0}.secondary{background:white;border:1px solid #b7c9bf;border-radius:7px;padding:10px 16px;color:#174c40;font-weight:600;cursor:pointer}.import-panel{background:#fff;border:1px solid #dce5df;border-radius:10px;padding:22px;margin:24px 0 0}.import-panel p:not(.eyebrow){font-size:13px;color:#596d65}.import-controls{display:flex;align-items:end;gap:12px}.import-controls label{max-width:360px}.primary{background:#176c57;color:white;border:1px solid #176c57;border-radius:7px;padding:10px 16px;font-weight:600;cursor:pointer}button:disabled{opacity:.5;cursor:not-allowed}.preview{margin-top:18px}.preview ul{max-height:180px;overflow:auto;font-size:13px}.warning{border-left:4px solid #8a5a00;background:#fff7e6;color:#5c3d00;padding:8px 12px;border-radius:4px;margin:10px 0}.warning p{margin:0;font-weight:600}.warning ul{margin:6px 0 0}.checkbox-label{display:flex;align-items:center;gap:8px;max-width:360px}.checkbox-label input{flex:none}.mail-preview pre{white-space:pre-wrap;background:#f5f8f6;padding:14px;border-radius:6px;font:inherit}.mail-actions{display:flex;flex-wrap:wrap;gap:8px}.danger{color:#a02626;border-color:#d9a3a3}.import-panel .import-controls+.import-controls{margin-top:12px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:28px 0}.stats article{background:#fff;border:1px solid #dce5df;border-radius:10px;padding:20px;display:grid;gap:12px}.stats span,.panel-heading span{font-size:13px;color:#596d65}.stats strong{font-size:28px;font-weight:650}.stats strong.date{font-size:18px}.panel{background:#fff;border:1px solid #dce5df;border-radius:10px;padding:24px}.filters{display:grid;grid-template-columns:2fr 1.3fr 1.1fr 1fr 1fr;gap:12px;margin:24px 0}label{display:grid;gap:7px;font-size:12px;font-weight:650}input,select{width:100%;min-height:40px;border:1px solid #bfcfc5;border-radius:6px;padding:8px;background:white;color:#192c2a;font:inherit}input[type=checkbox]{width:18px;min-height:18px;accent-color:#176c57}input:focus-visible,select:focus-visible,button:focus-visible{outline:3px solid #178267;outline-offset:2px}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;min-width:720px;text-align:left;font-size:14px}th{font-size:12px;color:#596d65;background:#f5f8f6}th,td{padding:14px 12px;border-bottom:1px solid #e5ece7}td strong{font-weight:650}.detail{display:block;color:#596d65;font-size:12px;margin-top:3px}.badge{display:inline-block;padding:5px 9px;border-radius:5px;background:#f2f3f1;color:#4d5c55;font-size:12px}.badge.allowed{background:#e7f5ed;color:#136343}.empty{text-align:center;color:#596d65;padding:35px}.error{color:#a02626} @media(max-width:850px){.stats{grid-template-columns:repeat(2,1fr)}.filters{grid-template-columns:repeat(2,1fr)}}@media(max-width:520px){main{padding:26px 16px}header{padding:16px}header span{display:none}.overview,.panel-heading{align-items:start;flex-direction:column}.panel{padding:18px}.filters{grid-template-columns:1fr}.stats article{padding:14px}.stats strong{font-size:24px}}
  `],
})
class ContactFlowApp {
  readonly contacts = signal<Contact[]>([]); readonly loading = signal(true); readonly error = signal('');
  readonly query = signal(''); readonly status = signal(''); readonly consent = signal('');
  readonly from = signal(''); readonly until = signal(''); readonly selected = signal<Set<number>>(new Set());
  readonly file = signal<File | null>(null); readonly importBusy = signal(false); readonly importMessage = signal('');
  readonly mailLimit = signal(50); readonly phoneClause = signal(false); readonly mailBusy = signal(false);
  readonly mailError = signal(''); readonly mailMessage = signal(''); readonly prepared = signal<PreparedMessage | null>(null);
  readonly backupPass = signal(''); readonly restorePass = signal(''); readonly backupFile = signal<File | null>(null);
  readonly restoreConfirm = signal(false); readonly deleteConfirm = signal(false); readonly dataBusy = signal(false);
  readonly dataError = signal(''); readonly dataMessage = signal('');
  readonly importErrors = signal<string[]>([]); readonly previewToken = signal(''); readonly previewRows = signal<PreviewRow[]>([]); readonly previewWarnings = signal<string[]>([]);
  constructor() { void this.load(); }
  async load(): Promise<void> {
    this.loading.set(true); this.error.set(''); this.prepared.set(null); this.selected.set(new Set());
    try {
      const response = await fetch('/api/contacts', { cache: 'no-store' });
      if (!response.ok) throw new Error('request failed');
      const data: unknown = await response.json();
      if (typeof data !== 'object' || data === null || !('contacts' in data) || !Array.isArray(data.contacts) || !data.contacts.every(isContact)) throw new Error('invalid response');
      this.contacts.set(data.contacts); this.selected.set(new Set()); this.prepared.set(null);
    } catch { this.error.set('Impossible de charger les contacts. Vérifiez le stockage puis réessayez.'); }
    finally { this.loading.set(false); }
  }
  chooseFile(event: Event): void {
    this.file.set(event.target instanceof HTMLInputElement ? event.target.files?.item(0) ?? null : null);
    this.previewToken.set(''); this.previewRows.set([]); this.previewWarnings.set([]); this.importErrors.set([]); this.importMessage.set('');
  }
  async preview(): Promise<void> {
    const file = this.file(); if (!file) return;
    this.importBusy.set(true); this.previewToken.set(''); this.previewWarnings.set([]); this.importErrors.set([]); this.importMessage.set('');
    try {
      const response = await fetch('/api/import/preview', {method:'POST', headers:{'Content-Type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}, body:file});
      const value: unknown = await response.json();
      if (typeof value !== 'object' || value === null) throw new Error('invalid response');
      if (!response.ok) { this.importErrors.set(['error' in value && typeof value.error === 'string' ? value.error : 'Prévisualisation impossible.']); return; }
      if (!('rows' in value) || !Array.isArray(value.rows) || !value.rows.every(isPreviewRow) || !('errors' in value) || !Array.isArray(value.errors) || !value.errors.every((v: unknown) => typeof v === 'string') || !('token' in value)) throw new Error('invalid response');
      this.previewRows.set(value.rows); this.importErrors.set(value.errors);
      this.previewWarnings.set('warnings' in value && Array.isArray(value.warnings) ? value.warnings.filter((v: unknown): v is string => typeof v === 'string') : []); this.previewToken.set(typeof value.token === 'string' ? value.token : '');
      if (!value.rows.length && !value.errors.length) this.importMessage.set('Aucune ligne à importer.');
    } catch { this.importErrors.set(['Impossible de prévisualiser ce fichier.']); }
    finally { this.importBusy.set(false); }
  }
  async confirmImport(): Promise<void> {
    const file = this.file(); const token = this.previewToken(); if (!file || !token) return;
    this.importBusy.set(true); this.previewToken.set('');
    try {
      const response = await fetch('/api/import/confirm', {method:'POST', headers:{'Content-Type':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','X-ContactFlow-Preview':token}, body:file});
      if (!response.ok) throw new Error('import failed');
      this.previewRows.set([]); this.previewWarnings.set([]); this.importMessage.set('Import confirmé.'); await this.load();
    } catch { this.importErrors.set(['Import impossible. Prévisualisez à nouveau le fichier.']); }
    finally { this.importBusy.set(false); }
  }
  setMailLimit(event: Event): void { this.mailLimit.set(Number(this.value(event))); this.prepared.set(null); }
  setPhoneClause(event: Event): void { this.phoneClause.set(event.target instanceof HTMLInputElement && event.target.checked); this.prepared.set(null); }
  async prepareMail(copy?: 'bcc' | 'subject' | 'body'): Promise<void> {
    const ids = [...this.selected()]; const limit = this.mailLimit(); const includePhone = this.phoneClause();
    this.mailBusy.set(true); this.mailError.set(''); this.mailMessage.set(''); this.prepared.set(null);
    try {
      const response = await fetch('/api/manual-mail/prepare', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ids,limit,include_phone:includePhone})});
      const value: unknown = await response.json();
      if (!response.ok) { this.mailError.set(typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? value.error : 'Préparation impossible.'); return; }
      if (!isPrepared(value)) throw new Error('invalid response');
      if (limit !== this.mailLimit() || includePhone !== this.phoneClause() || ids.length !== this.selected().size || ids.some(id => !this.selected().has(id))) throw new Error('stale selection');
      this.prepared.set(value);
      if (copy) { await navigator.clipboard.writeText(value[copy]); this.mailMessage.set('Copié après vérification de la sélection.'); }
    } catch { this.mailError.set('Préparation ou copie impossible. Réessayez.'); }
    finally { this.mailBusy.set(false); }
  }
  async copyMail(field: 'bcc' | 'subject' | 'body'): Promise<void> { await this.prepareMail(field); }
  async recordMail(): Promise<void> {
    const message = this.prepared(); if (!message) return;
    this.mailBusy.set(true); this.mailError.set('');
    try {
      const response = await fetch('/api/manual-mail/record', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:message.token,sent:true})});
      if (!response.ok) throw new Error('record failed');
      await this.load(); this.mailMessage.set('Envoi manuel enregistré.');
    } catch { this.prepared.set(null); this.mailError.set('Enregistrement impossible. Vérifiez la sélection et réessayez.'); }
    finally { this.mailBusy.set(false); }
  }
  setBackupPass(e: Event): void { this.backupPass.set(this.value(e)); }
  setRestorePass(e: Event): void { this.restorePass.set(this.value(e)); }
  setRestoreConfirm(e: Event): void { this.restoreConfirm.set(e.target instanceof HTMLInputElement && e.target.checked); }
  setDeleteConfirm(e: Event): void { this.deleteConfirm.set(e.target instanceof HTMLInputElement && e.target.checked); }
  chooseBackup(e: Event): void { this.backupFile.set(e.target instanceof HTMLInputElement ? e.target.files?.[0] ?? null : null); }
  private async errorOf(response: Response, fallback: string): Promise<string> {
    try { const value: unknown = await response.json(); return typeof value === 'object' && value !== null && 'error' in value && typeof value.error === 'string' ? value.error : fallback; }
    catch { return fallback; }
  }
  private async postJson(url: string, body: unknown): Promise<Response> {
    return fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  }
  async downloadBackup(): Promise<void> {
    this.dataBusy.set(true); this.dataError.set(''); this.dataMessage.set('');
    try {
      const response = await this.postJson('/api/backup', {passphrase: this.backupPass()});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'Sauvegarde impossible.')); return; }
      const name = /filename="([\w.-]+)"/.exec(response.headers.get('Content-Disposition') ?? '')?.[1] ?? 'contactflow.cfbackup';
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = name; link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      this.backupPass.set(''); this.dataMessage.set('Sauvegarde chiffrée téléchargée.');
    } catch { this.dataError.set('Sauvegarde impossible. Réessayez.'); }
    finally { this.dataBusy.set(false); }
  }
  async restoreBackup(): Promise<void> {
    const file = this.backupFile(); if (!file || !this.restoreConfirm()) return;
    this.dataBusy.set(true); this.dataError.set(''); this.dataMessage.set('');
    try {
      const bytes = new Uint8Array(await file.arrayBuffer()); let binary = '';
      for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      const response = await this.postJson('/api/restore', {passphrase: this.restorePass(), backup: btoa(binary), confirm: true});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'Restauration impossible.')); return; }
      this.restorePass.set(''); this.restoreConfirm.set(false); await this.load(); this.dataMessage.set('Sauvegarde restaurée.');
    } catch { this.dataError.set('Restauration impossible. Réessayez.'); }
    finally { this.dataBusy.set(false); }
  }
  async deleteSelected(): Promise<void> {
    const ids = [...this.selected()]; if (!ids.length || !this.deleteConfirm()) return;
    this.dataBusy.set(true); this.dataError.set(''); this.dataMessage.set('');
    try {
      const response = await this.postJson('/api/contacts/delete', {ids, confirm: true});
      if (!response.ok) { this.dataError.set(await this.errorOf(response, 'Suppression impossible.')); return; }
      this.deleteConfirm.set(false); await this.load(); this.dataMessage.set(`${ids.length} contact(s) supprimé(s).`);
    } catch { this.dataError.set('Suppression impossible. Réessayez.'); }
    finally { this.dataBusy.set(false); }
  }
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
  fullName(c: Contact): string { return [c.prenom, c.nom].filter(Boolean).join(' ') || c.pseudo || 'Sans nom'; }
  private value(e: Event): string { return e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement ? e.target.value : ''; }
  setQuery(e: Event): void { this.query.set(this.value(e)); } setStatus(e: Event): void { this.status.set(this.value(e)); }
  setConsent(e: Event): void { this.consent.set(this.value(e)); } setFrom(e: Event): void { this.from.set(this.value(e)); }
  setUntil(e: Event): void { this.until.set(this.value(e)); }
  toggle(id: number, event: Event): void {
    if (this.mailBusy()) return;
    const next = new Set(this.selected());
    if (event.target instanceof HTMLInputElement && event.target.checked) next.add(id); else next.delete(id);
    this.selected.set(next); this.prepared.set(null); this.mailMessage.set(''); this.deleteConfirm.set(false);
  }
}

void bootstrapApplication(ContactFlowApp);

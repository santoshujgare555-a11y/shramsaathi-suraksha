import { SEED_DATA } from './data.js';

const STORAGE_KEY = 'shramsaathi_suraksha_sss_v3';
const ADMIN_PIN_KEY = 'sss_admin_pin_v1';
const DEFAULT_ADMIN_PIN = '2026';

export function getAdminPin() {
  try {
    const pin = localStorage.getItem(ADMIN_PIN_KEY);
    return pin && /^\d{4,8}$/.test(pin) ? pin : DEFAULT_ADMIN_PIN;
  } catch {
    return DEFAULT_ADMIN_PIN;
  }
}

export function setAdminPin(newPin) {
  const clean = String(newPin || '').trim();
  if (!/^\d{4,8}$/.test(clean)) return false;
  try {
    localStorage.setItem(ADMIN_PIN_KEY, clean);
    return true;
  } catch {
    return false;
  }
}

function cloneSeed() {
  return JSON.parse(JSON.stringify(SEED_DATA));
}

function normalizeState(parsed) {
  const fallback = cloneSeed();
  if (!parsed || typeof parsed !== 'object') return fallback;
  const complaints = Array.isArray(parsed.complaints)
    ? parsed.complaints.map((c) => {
        if (!c || typeof c !== 'object') return c;
        const cleanAgrId = c.agreementId === 'SSS/JOB/0000' ? '' : (c.agreementId || '');
        return { ...c, agreementId: cleanAgrId };
      })
    : fallback.complaints;
  const jobPosts = Array.isArray(parsed.jobPosts)
    ? parsed.jobPosts.map((jp) => {
        if (!jp || typeof jp !== 'object') return jp;
        if (['SSS-VAC-01', 'SSS-VAC-02', 'SSS-VAC-03'].includes(jp.id) && jp.status === 'भरती सुरू') {
          return { ...jp, status: 'नमुना डेमो', workDate: 'नमुना पायलट वेळापत्रक' };
        }
        return jp;
      })
    : fallback.jobPosts;
  return {
    workers: Array.isArray(parsed.workers) ? parsed.workers : fallback.workers,
    employers: Array.isArray(parsed.employers) ? parsed.employers : fallback.employers,
    jobPosts,
    agreements: Array.isArray(parsed.agreements) ? parsed.agreements : fallback.agreements,
    nightRides: Array.isArray(parsed.nightRides) ? parsed.nightRides : fallback.nightRides,
    complaints,
    auditLog: Array.isArray(parsed.auditLog) ? parsed.auditLog : fallback.auditLog,
  };
}

export function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      const initial = cloneSeed();
      saveState(initial);
      return initial;
    }
    return normalizeState(JSON.parse(raw));
  } catch {
    return cloneSeed();
  }
}

export function saveState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    return true;
  } catch {
    // Storage quota exceeded or restricted webview
    return false;
  }
}

export function resetState() {
  const fresh = cloneSeed();
  saveState(fresh);
  return fresh;
}

export function exportStateJson(state) {
  return JSON.stringify({
    app: 'SHRAMSAATHI SURAKSHA (S.S.S.)',
    schemaVersion: 3,
    exportedAt: nowTimestamp(),
    data: state,
  }, null, 2);
}

export function validateAndImportStateJson(rawText) {
  const parsed = JSON.parse(String(rawText || ''));
  const candidate = (parsed && typeof parsed === 'object' && parsed.data && typeof parsed.data === 'object')
    ? parsed.data
    : parsed;
  const requiredKeys = ['workers', 'employers', 'jobPosts', 'agreements', 'nightRides', 'complaints', 'auditLog'];
  const missing = requiredKeys.filter((k) => !Array.isArray(candidate?.[k]));
  if (missing.length > 0) {
    throw new Error(`अवैध बॅकअप फाइल (गहाळ विभाग: ${missing.join(', ')})`);
  }
  return normalizeState(candidate);
}

function escapeCsvCell(val) {
  let s = String(val ?? '');
  // Neutralize spreadsheet formula injection when opened in Excel/Sheets
  if (/^[=+\-@\t\r]/.test(s)) {
    s = `'${s}`;
  }
  if (/[",\r\n]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function toCsv(headers, rows) {
  const lines = [headers.map(escapeCsvCell).join(',')];
  for (const row of rows) {
    lines.push(row.map(escapeCsvCell).join(','));
  }
  // UTF-8 BOM ensures Marathi/Hindi Devanagari renders properly in Excel
  return `\uFEFF${lines.join('\r\n')}`;
}

export function maskMobile(num) {
  const digits = String(num || '').replace(/\D/g, '');
  if (digits.length < 4) return num || '';
  return `${digits.slice(0, 2)}XXXXXX${digits.slice(-2)}`;
}

export function maskMobileInText(text) {
  const raw = String(text || '').trim();
  if (!raw) return '';
  return raw.replace(/\b(\d{2})\d{6}(\d{2})\b/g, '$1XXXXXX$2');
}

export function nowTimestamp() {
  const d = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function todayDate() {
  return nowTimestamp().slice(0, 10);
}

/**
 * Collision-free sequential ID generator.
 * Scans existing IDs matching `<prefix><sep><number>` and increments max+1.
 */
export function nextId(prefix, list, { sep = '-', start = 100, pad = 0 } = {}) {
  const safePrefix = `${prefix}${sep}`;
  let maxNum = start;
  for (const item of (list || [])) {
    const id = String(item?.id || '');
    if (!id.startsWith(safePrefix)) continue;
    const suffix = id.slice(safePrefix.length);
    if (/^\d+$/.test(suffix)) {
      const n = Number(suffix);
      if (n > maxNum) maxNum = n;
    }
  }
  const next = maxNum + 1;
  const numStr = pad > 0 ? String(next).padStart(pad, '0') : String(next);
  return `${safePrefix}${numStr}`;
}

export function appendAudit(state, actor, action) {
  state.auditLog.unshift({
    time: nowTimestamp(),
    actor,
    action,
  });
  if (state.auditLog.length > 100) {
    state.auditLog = state.auditLog.slice(0, 100);
  }
}

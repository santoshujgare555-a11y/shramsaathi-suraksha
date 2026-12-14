import { SEED_DATA } from './data.js';

const STORAGE_KEY = 'shramsaathi_suraksha_sss_v3';

function cloneSeed() {
  return JSON.parse(JSON.stringify(SEED_DATA));
}

export function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      const initial = cloneSeed();
      saveState(initial);
      return initial;
    }
    const parsed = JSON.parse(raw);
    const fallback = cloneSeed();
    return {
      workers: Array.isArray(parsed.workers) ? parsed.workers : fallback.workers,
      employers: Array.isArray(parsed.employers) ? parsed.employers : fallback.employers,
      jobPosts: Array.isArray(parsed.jobPosts) ? parsed.jobPosts : fallback.jobPosts,
      agreements: Array.isArray(parsed.agreements) ? parsed.agreements : fallback.agreements,
      nightRides: Array.isArray(parsed.nightRides) ? parsed.nightRides : fallback.nightRides,
      complaints: Array.isArray(parsed.complaints) ? parsed.complaints : fallback.complaints,
      auditLog: Array.isArray(parsed.auditLog) ? parsed.auditLog : fallback.auditLog,
    };
  } catch {
    return cloneSeed();
  }
}

export function saveState(state) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors in restricted webviews
  }
}

export function resetState() {
  const fresh = cloneSeed();
  saveState(fresh);
  return fresh;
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

export function nextId(prefix, list) {
  const num = 100 + (list ? list.length : 0) + 1;
  return `${prefix}-${num}`;
}

export function appendAudit(state, actor, action) {
  state.auditLog.unshift({
    time: nowTimestamp(),
    actor,
    action,
  });
  if (state.auditLog.length > 50) {
    state.auditLog = state.auditLog.slice(0, 50);
  }
}

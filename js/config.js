/**
 * ShramSaathi Suraksha (S.S.S.) — Site Configuration
 *
 * Fill WHATSAPP_NUMBER with your official WhatsApp Business number in international
 * digits-only format (e.g. '9198XXXXXXXX') once approved on Meta, then push to GitHub.
 * Leave blank until ready — the site will safely fall back to universal WhatsApp share
 * links and in-app guidance instead of showing a fake/test phone number.
 */
export const SITE_CONFIG = {
  version: '3.4.1',
  siteUrl: 'https://santoshujgare555-a11y.github.io/shramsaathi-suraksha/',
  // Official WhatsApp Business number (digits only, e.g. '9198XXXXXXXX'). Empty = not yet live.
  whatsappNumber: '',
  // Deployed 24/7 WhatsApp Cloud API Agent base URL on Render.
  whatsappAgentUrl: 'https://shramsaathi-suraksha.onrender.com',
  // Future Phase 3 (Supabase Auth + PostgreSQL RLS) placeholders.
  supabaseUrl: '',
  supabaseAnonKey: '',
  // Keep true while static GitHub Pages prototype uses on-screen demo OTP.
  enableDemoOtp: true,
};

const OVERRIDE_WA_KEY = 'sss_cfg_whatsapp_number';

export function sanitizePhoneDigits(raw) {
  const digits = String(raw || '').replace(/\D/g, '');
  if (digits.length === 10) return `91${digits}`;
  if (digits.length >= 11 && digits.length <= 15) return digits;
  return '';
}

export function getEffectiveWhatsAppNumber() {
  try {
    const saved = sanitizePhoneDigits(localStorage.getItem(OVERRIDE_WA_KEY) || '');
    if (saved) return saved;
  } catch {
    // Ignore storage access issues
  }
  return sanitizePhoneDigits(SITE_CONFIG.whatsappNumber);
}

export function setLocalWhatsAppNumber(raw) {
  const clean = String(raw || '').trim();
  if (!clean) {
    try { localStorage.removeItem(OVERRIDE_WA_KEY); } catch {}
    return '';
  }
  const digits = sanitizePhoneDigits(clean);
  if (!digits) return null;
  try { localStorage.setItem(OVERRIDE_WA_KEY, digits); } catch {}
  return digits;
}

export function buildWhatsAppUrl(phone, text = '') {
  const digits = sanitizePhoneDigits(phone);
  if (!digits) return '';
  const base = `https://wa.me/${digits}`;
  return text ? `${base}?text=${encodeURIComponent(text)}` : base;
}

export function buildWhatsAppShareUrl(text) {
  return `https://wa.me/?text=${encodeURIComponent(String(text || ''))}`;
}

export function getSiteIntegrationStatus() {
  const waDigits = getEffectiveWhatsAppNumber();
  const fromLocalOverride = (() => {
    try { return Boolean(sanitizePhoneDigits(localStorage.getItem(OVERRIDE_WA_KEY) || '')); } catch { return false; }
  })();
  return {
    version: SITE_CONFIG.version,
    whatsappConfigured: Boolean(waDigits),
    whatsappDigits: waDigits,
    whatsappSource: fromLocalOverride ? 'local' : (SITE_CONFIG.whatsappNumber ? 'config' : 'none'),
    agentConfigured: Boolean(SITE_CONFIG.whatsappAgentUrl),
    supabaseConfigured: Boolean(SITE_CONFIG.supabaseUrl && SITE_CONFIG.supabaseAnonKey),
    demoOtpActive: Boolean(SITE_CONFIG.enableDemoOtp),
  };
}

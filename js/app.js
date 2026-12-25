import {
  STATES,
  getText,
} from './i18n.js';
import {
  SITE_CONFIG,
  getEffectiveWhatsAppNumber,
  setLocalWhatsAppNumber,
  buildWhatsAppUrl,
  buildWhatsAppShareUrl,
  getSiteIntegrationStatus,
} from './config.js';
import {
  BRAND,
  PILOT_AREAS,
  SECTORS,
  VERIFICATION_TIERS,
  WORKER_RULES,
  EMPLOYER_RULES,
  COMMON_RULES,
  LEGAL_FRAMEWORKS,
  GOVT_BODIES,
  WELFARE_SCHEMES,
  COMPLAINT_TYPES_WORKER,
  COMPLAINT_TYPES_EMPLOYER,
  ASSISTANT_FAQS,
  LEGAL_SETUP_CHECKLIST,
  DPDP_PRIVACY_TEXT,
  GOVT_PROPOSAL_TEXT,
} from './data.js';
import {
  loadState,
  saveState,
  resetState,
  exportStateJson,
  validateAndImportStateJson,
  toCsv,
  maskMobile,
  maskMobileInText,
  nowTimestamp,
  todayDate,
  nextId,
  appendAudit,
  getAdminPin,
  setAdminPin,
} from './storage.js';

let state = loadState();
let deferredInstallPrompt = null;
let ui = {
  tab: 'home',
  regSubtab: 'worker',
  adminSubtab: 'control',
  rulesSubtab: 'worker',
  areaFilter: 'सर्व',
  sectorFilter: 'सर्व',
  jobSearch: '',
  jobAreaFilter: 'सर्व',
  jobSectorFilter: 'सर्व',
  dirSearch: '',
  complaintSide: 'कामगार',
  prefillComplaint: null,
  selectedState: localStorage.getItem('sss_pref_state') || 'MH',
  lang: localStorage.getItem('sss_pref_lang') || 'mr',
  pendingWorkerPhoto: '',
  pendingComplaintPhoto: '',
  generatedWorkerOtp: '',
  generatedEmployerOtp: '',
  lastSosLocationText: '',
  adminUnlocked: sessionStorage.getItem('sss_admin_unlocked') === '1',
};

const rootEl = document.getElementById('appRoot');
const modalEl = document.getElementById('appModal');
const modalTitleEl = document.getElementById('modalTitle');
const modalBodyEl = document.getElementById('modalBody');
const toastContainer = document.getElementById('toastContainer');

function esc(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function showToast(msg, type = 'info') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = msg;
  toastContainer.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function openModal(title, htmlContent) {
  modalTitleEl.textContent = title;
  modalBodyEl.innerHTML = htmlContent;
  modalEl.classList.remove('hidden');
}

function closeModal() {
  modalEl.classList.add('hidden');
  modalBodyEl.innerHTML = '';
}

function copyText(text) {
  const t = getText(ui.lang);
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text)
      .then(() => showToast(t.copySuccess, 'ok'))
      .catch(() => showToast(t.copyFail, 'err'));
  } else {
    showToast(t.copyFail, 'err');
  }
}

function downloadTextFile(filename, content, mime = 'text/plain;charset=utf-8') {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function openWhatsAppOfficialOrInfo(prefillText = '') {
  const waNum = getEffectiveWhatsAppNumber();
  const msg = prefillText || 'नमस्कार! मला श्रमसाथी सुरक्षा (S.S.S.) बाबत माहिती हवी आहे.';
  if (waNum) {
    window.open(buildWhatsAppUrl(waNum, msg), '_blank', 'noopener,noreferrer');
    return;
  }
  showToast(getText(ui.lang).waNotConfigured, 'info');
}

function shareOnWhatsApp(text) {
  window.open(buildWhatsAppShareUrl(text), '_blank', 'noopener,noreferrer');
}

function requestOneTapSosLocation(targetEl) {
  if (!navigator.geolocation) {
    showToast('या ब्राउझरमध्ये लोकेशन सुविधा उपलब्ध नाही.', 'err');
    return;
  }
  if (targetEl) {
    targetEl.innerHTML = '<div class="location-result">लोकेशन मिळवत आहे... कृपया परवानगी द्या.</div>';
  }
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const lat = pos.coords.latitude.toFixed(6);
      const lng = pos.coords.longitude.toFixed(6);
      const mapsUrl = `https://maps.google.com/?q=${lat},${lng}`;
      const sosMsg = `🚨 आपत्कालीन मदत (श्रमसाथी सुरक्षा S.S.S.)!\nमला तात्काळ मदतीची गरज आहे.\nवेळ: ${nowTimestamp()}\nमाझे सध्याचे लोकेशन: ${mapsUrl}\nआपत्कालीन हेल्पलाइन: 112 / 1091 / 181`;
      ui.lastSosLocationText = sosMsg;
      appendAudit(state, 'SOS लोकेशन शेअर', 'वापरकर्त्याच्या संमतीने आपत्कालीन लोकेशन लिंक तयार केली.');
      saveState(state);
      const officialWa = getEffectiveWhatsAppNumber();
      if (targetEl) {
        targetEl.innerHTML = `
          <div class="location-result">
            <strong>📍 सध्याचे लोकेशन तयार आहे (फक्त तुम्ही शेअर केल्यावरच जाईल):</strong>
            <div style="word-break:break-all;margin:4px 0;">
              <a href="${esc(mapsUrl)}" target="_blank" rel="noopener noreferrer">${esc(mapsUrl)}</a>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
              <a class="btn btn-sm btn-whatsapp" href="${esc(buildWhatsAppShareUrl(sosMsg))}" target="_blank" rel="noopener noreferrer">📲 विश्वासू व्यक्तीला WhatsApp करा</a>
              ${officialWa ? `<a class="btn btn-sm btn-navy" href="${esc(buildWhatsAppUrl(officialWa, sosMsg))}" target="_blank" rel="noopener noreferrer">💬 S.S.S. WhatsApp वर पाठवा</a>` : ''}
              <button class="btn btn-sm btn-outline" type="button" data-copy-sos-loc>📋 लिंक कॉपी करा</button>
            </div>
          </div>
        `;
        targetEl.querySelector('[data-copy-sos-loc]')?.addEventListener('click', () => copyText(sosMsg));
      }
      showToast('आपत्कालीन लोकेशन लिंक तयार झाली!', 'ok');
    },
    (err) => {
      const reason = err?.code === 1
        ? 'लोकेशन परवानगी नाकारली आहे. कृपया ब्राउझर सेटिंगमध्ये परवानगी द्या.'
        : 'लोकेशन मिळवता आले नाही. पुन्हा प्रयत्न करा किंवा थेट ११२ वर कॉल करा.';
      if (targetEl) {
        targetEl.innerHTML = `<div class="notice-box" style="margin-top:8px;background:#FEF2F2;border-color:#FCA5A5;">${esc(reason)}</div>`;
      }
      showToast(reason, 'err');
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
  );
}

function switchTab(tabName) {
  ui.tab = tabName;
  document.querySelectorAll('.nav-btn, .mnav-btn').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.tab === tabName);
  });
  render();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function tierBadge(tierKey) {
  const t = VERIFICATION_TIERS[tierKey] || VERIFICATION_TIERS.primary;
  return `<span class="badge ${t.badgeClass}" title="${esc(t.note)}">${esc(t.label)}</span>`;
}

function renderSelectWithCustom({ name, label, options, currentValue = '', placeholder = 'येथे हाताने लिहा...', customLabel = '✍️ इतर / हाताने लिहा' }) {
  const hasCur = Boolean(currentValue);
  const inList = hasCur && options.some((o) => o.value === currentValue);
  const useCustom = hasCur && !inList;
  return `
    <div class="field">
      <label>${esc(label)}</label>
      <select name="${esc(name)}" data-custom-select="${esc(name)}" required>
        ${options.map((opt) => `<option value="${esc(opt.value)}" ${(inList && opt.value === currentValue) ? 'selected' : ''}>${esc(opt.label)}</option>`).join('')}
        <option value="__custom__" ${useCustom ? 'selected' : ''}>${esc(customLabel)}</option>
      </select>
      <input type="text" name="${esc(name)}Custom" data-custom-input="${esc(name)}" value="${useCustom ? esc(currentValue) : ''}" placeholder="${esc(placeholder)}" style="display:${useCustom ? 'block' : 'none'};margin-top:6px;" ${useCustom ? 'required' : ''} />
    </div>
  `;
}

function readCustomSelectValue(fd, name) {
  const val = String(fd.get(name) || '').trim();
  if (val === '__custom__') {
    return String(fd.get(`${name}Custom`) || '').trim();
  }
  return val;
}

function resolveEmployerSelection(fd) {
  const rawId = String(fd.get('employerId') || '').trim();
  if (rawId === '__custom__') {
    const customName = String(fd.get('employerIdCustom') || '').trim();
    return { employerId: 'SSS-E-CUSTOM', employerName: customName || 'स्वतंत्र नियोक्ता' };
  }
  const emp = state.employers.find((x) => x.id === rawId);
  return { employerId: rawId, employerName: emp ? emp.orgName : rawId };
}

function bindCustomSelects() {
  rootEl.querySelectorAll('[data-custom-select]').forEach((sel) => {
    sel.addEventListener('change', () => {
      const inp = rootEl.querySelector(`[data-custom-input="${sel.dataset.customSelect}"]`);
      if (!inp) return;
      const isCustom = sel.value === '__custom__';
      inp.style.display = isCustom ? 'block' : 'none';
      inp.required = isCustom;
      if (isCustom) inp.focus();
    });
  });
}

function calcTotalAgreementPay(agr) {
  const base = Number(agr.workerCount || 0) * Number(agr.wagePerWorker || 0);
  const ot = Number(agr.overtimeHours || 0) * Number(agr.overtimeRatePerHour || 0) * Number(agr.workerCount || 1);
  return { base, ot, total: base + ot };
}

function triggerSosModal() {
  const t = getText(ui.lang);
  const officialWa = getEffectiveWhatsAppNumber();
  const baseSosMsg = `🚨 आपत्कालीन मदत (श्रमसाथी सुरक्षा S.S.S.)! वेळ: ${nowTimestamp()}. कृपया तात्काळ संपर्क साधा. हेल्पलाइन: 112 / 1091 / 181`;
  appendAudit(state, 'SOS मदत बटण', 'आपत्कालीन मदत व हेल्पलाइन पॅनेल उघडले.');
  saveState(state);
  openModal(
    t.sosModalTitle,
    `
      <div class="sos-banner">
        <div style="font-size:1.05rem;font-weight:800;margin-bottom:6px;">धोका जाणवल्यास काम तात्काळ थांबवा आणि सुरक्षित ठिकाणी जा.</div>
        <div style="font-size:0.88rem;">मंचाच्या बटणावर अवलंबून न राहता खालील अधिकृत आपत्कालीन हेल्पलाइनवर थेट कॉल करा (${esc(nowTimestamp())}):</div>
      </div>
      <div class="grid-2">
        <a class="btn btn-danger" href="tel:112">📞 ११२ — आपत्कालीन पोलिस मदत</a>
        <a class="btn btn-navy" href="tel:1091">📞 १०९१ — महिला हेल्पलाइन</a>
        <a class="btn btn-primary" href="tel:181">📞 १८१ — महिला संरक्षण केंद्र</a>
        <a class="btn btn-green" href="tel:15100">📞 १५१०० — विधी सेवा (मोफत वकील)</a>
      </div>
      <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-sm btn-whatsapp" id="sosShareLocationBtn" type="button">📍 माझे सध्याचे लोकेशन WhatsApp वर पाठवा</button>
        <a class="btn btn-sm btn-outline" href="${esc(officialWa ? buildWhatsAppUrl(officialWa, baseSosMsg) : buildWhatsAppShareUrl(baseSosMsg))}" target="_blank" rel="noopener noreferrer">📲 WhatsApp संदेश</a>
      </div>
      <div id="sosLocationBox"></div>
      <div class="notice-box" style="margin-top:12px;">
        <strong>महाराष्ट्र कामगार विभाग:</strong> 022-22025607 • <strong>ई-श्रम हेल्पलाइन:</strong> 14434
      </div>
      <button class="btn btn-outline" id="gotoSafetyFromSos" type="button">सुरक्षित प्रवास / गोपनीय POSH तक्रार विभागात जा</button>
    `
  );
  document.getElementById('sosShareLocationBtn')?.addEventListener('click', () => {
    requestOneTapSosLocation(document.getElementById('sosLocationBox'));
  });
  document.getElementById('gotoSafetyFromSos')?.addEventListener('click', () => {
    closeModal();
    switchTab('safety');
  });
}

function localizeSector(name, t = getText(ui.lang)) {
  return (t.sectorNames && t.sectorNames[name]) || name;
}

function renderHelplineStrip(t = getText(ui.lang)) {
  const items = Array.isArray(t.helplineItems) ? t.helplineItems : [];
  if (items.length === 0) return '';
  return `
    <div class="helpline-strip" role="region" aria-label="${esc(t.helplinesTitle)}">
      <div class="helpline-strip-title">${esc(t.helplinesTitle)}</div>
      <div class="helpline-pills">
        ${items.map((h) => `
          <a class="helpline-pill" href="tel:${esc(h.num.replace(/[^0-9+]/g, ''))}">
            <span class="helpline-pill-num">📞 ${esc(h.num)}</span>
            <span class="helpline-pill-lbl">${esc(h.label)}</span>
          </a>
        `).join('')}
      </div>
    </div>
  `;
}

function renderDemoNotice(t = getText(ui.lang)) {
  return `
    <div class="demo-disclaimer-bar">
      <span class="badge tier-primary" style="flex-shrink:0;">${esc(t.demoNoticeBadge)}</span>
      <span>${esc(t.demoNoticeText)}</span>
    </div>
  `;
}

function answerAssistantQuery(rawQuery, lang) {
  const q = String(rawQuery || '').toLowerCase().trim();
  const isEn = lang === 'en';
  const isHi = lang === 'hi';

  if (/वेतन|मजूर|मजूरी|किमान|मजूरी|पगार|minimum|wage|salary|pay|paisa|पैसे|कमाई/.test(q) && /किमान|minimum|rate|दर|किती|kitna|rules|नियम/.test(q)) {
    if (isEn) return 'Under the Code on Wages, 2019 & Maharashtra Minimum Wages rules, every worker is legally entitled to scheduled minimum wages based on skill/sector, plus overtime pay for work beyond 8 hours with prior consent. See "Admin → Rules & Laws" or file a shortfall draft in Grievance.';
    if (isHi) return 'Code on Wages, 2019 व राज्य न्यूनतम वेतन नियमों के अनुसार क्षेत्र व कौशल (अकुशल/अर्धकुशल/कुशल) के हिसाब से तय न्यूनतम वेतन और 8 घंटे से अधिक काम पर अलग ओवरटाइम मिलना कानूनी अधिकार है।';
    return 'Code on Wages, 2019 व महाराष्ट्र किमान वेतन नियमांनुसार प्रत्येक कामगाराला क्षेत्र व कौशल्याप्रमाणे किमान वेतन आणि ८ तासांपेक्षा जास्त कामासाठी ओव्हरटाइम मिळणे हा कायदेशीर हक्क आहे.';
  }

  if (/रोख|थकीत|थकबाकी|बाकी|due|unpaid|pending|withheld|not paid|delay|अटक|रोका|नहीं दिया/.test(q)) {
    if (isEn) return 'Wages for completed work cannot be arbitrarily withheld over middleman/contractor disputes. Go to "Grievance & Legal", register your complaint (attach payment/attendance proof), and generate a ready Labour Dept. Legal Draft or dial 15100 for free legal aid.';
    if (isHi) return 'किए गए काम का वेतन मध्यस्थ या ठेकेदार के विवाद में मनमाने ढंग से नहीं रोका जा सकता। तुरंत "शिकायत व कानून" टैब में शिकायत दर्ज कर श्रम विभाग ड्राफ्ट तैयार करें या 15100 (निशुल्क कानूनी मदद) पर कॉल करें।';
    return 'प्रत्यक्ष केलेल्या कामाचा पगार मध्यस्थाच्या वादात मनमानीपणे रोखता येत नाही. तात्काळ "तक्रार व कायदा" टॅबमध्ये पुरावासह तक्रार नोंदवा व कामगार विभाग मसुदा तयार करा, किंवा मोफत कायदेशीर मदतीसाठी १५१०० वर कॉल करा.';
  }

  if (/ओव्हर|overtime|ओवरटाइम|तास|extra|जास्त|hours|अतिरिक्त/.test(q)) {
    if (isEn) return 'Extra work beyond agreed shift hours requires separate worker consent and overtime payment. In Digital Contracts, employers record each overtime hour (+1 hr button) so total payable updates transparently.';
    if (isHi) return 'तय शिफ्ट समय से अधिक काम के लिए कामगार की अलग सहमति व प्रति घंटे ओवरटाइम दर अनिवार्य है। डिजिटल अनुबंध में +1 घंटा बटन से पारदर्शी हिसाब रखा जाता है।';
    return 'ठरलेल्या शिफ्ट वेळेपेक्षा जास्त कामासाठी कामगाराची स्वतंत्र संमती व प्रति तास ओव्हरटाइम दर आवश्यक असतो. डिजिटल करारात "+1 तास ओव्हरटाइम" बटनाने पारदर्शक हिशोब नोंदवला जातो.';
  }

  if (/रात्र|रात्री|night|महिला|women|posh|छळ|सतावण|harass|safe|सुरक्षा|1091|181|112|cab|पिकअप|ड्रॉप/.test(q)) {
    if (isEn) return 'For women on late/night shifts (9:30 PM – 7:00 AM where applicable), explicit opt-in consent, verified pickup-drop cab/driver details, lighting & washroom facilities are mandatory. Use "Women Safety" tab to log rides, share live location via WhatsApp, or dial 112 / 1091 / 181 immediately.';
    if (isHi) return 'रात्रि शिफ्ट (रात 9:30 से सुबह 7) में महिलाओं की स्पष्ट सहमति, सुरक्षित पिकअप-ड्रॉप वाहन/ड्राइवर सत्यापन व बुनियादी सुविधाएं आवश्यक हैं। "महिला सुरक्षा" टैब से लोकेशन शेयर करें या तुरंत 112 / 1091 / 181 पर कॉल करें।';
    return 'रात्रीच्या शिफ्टमध्ये महिला कामगारांची स्वेच्छेने लेखी संमती, वाहन-चालक पडताळणीसह सुरक्षित पिकअप-ड्रॉप व स्वच्छतागृह सुविधा आवश्यक असतात. असुरक्षित वाटल्यास ११२ / १०९१ / १८१ वर कॉल करा किंवा "महिला सुरक्षा" टॅबमधून लोकेशन शेअर करा.';
  }

  if (/करार|contract|agreement|sss\/job|अटी|terms|हजेरी|attendance/.test(q)) {
    if (isEn) return 'Every work engagement can create a 13-point Digital Contract (SSS/JOB) fixing wages, shift hours, meal breaks, overtime rate, transport & due date before work starts, with individual worker consent and check-in/check-out records.';
    if (isHi) return 'काम शुरू होने से पहले 13-बिंदु डिजिटल अनुबंध (SSS/JOB) बनाकर वेतन, समय, भोजन/ब्रेक, ओवरटाइम दर व भुगतान तारीख तय की जाती है, जिसमें हर कामगार की अलग सहमति दर्ज होती है।';
    return 'काम सुरू होण्याआधी १३-मुद्द्यांचा डिजिटल करार (SSS/JOB) तयार करून वेतन, वेळ, जेवण, ओव्हरटाइम दर व प्रवास निश्चित करता येतो; दोन्ही पक्षांच्या स्वतंत्र संमती व हजेरीसह तो पुरावा म्हणून वापरता येतो.';
  }

  if (/ई-?श्रम|eshram|14434|15100|योजना|scheme|bocw|id|ओळखपत्र|पहचान|card|नोंदणी|register/.test(q)) {
    if (isEn) return 'Worker registration on ShramSaathi Suraksha is 100% free — after registering you can download a PNG Digital ID Card with photo. For Govt schemes: e-Shram helpline is 14434 (eshram.gov.in) and free legal aid is 15100.';
    if (isHi) return 'श्रमसाथी सुरक्षा पर कामगार पंजीकरण 100% मुफ्त है और तुरंत फोटो सहित PNG डिजिटल पहचान पत्र मिलता है। ई-श्रम मदद 14434 (eshram.gov.in) और मुफ्त कानूनी सहायता 15100 पर उपलब्ध है।';
    return 'श्रमसाथी सुरक्षा वर कामगार नोंदणी पूर्णपणे मोफत आहे व फोटोसह PNG डिजिटल ओळखपत्र डाउनलोड करता येते. सरकारी योजनांसाठी ई-श्रम हेल्पलाइन १४४३४ (eshram.gov.in) व मोफत कायदेशीर मदत १५१०० वर उपलब्ध आहे.';
  }

  if (isEn) {
    return 'I can help with: Minimum Wages, Unpaid Salary, Overtime rules, Night Shift Women Safety (112/1091/181), Digital Contracts, Digital ID Cards, and e-Shram (14434) / Free Legal Aid (15100). Try typing one of these topics!';
  }
  if (isHi) {
    return 'मैं न्यूनतम वेतन, बकाया पगार, ओवरटाइम, रात्रि महिला सुरक्षा (112/1091/181), डिजिटल अनुबंध, पहचान पत्र और ई-श्रम (14434) / मुफ्त कानूनी मदद (15100) पर जानकारी दे सकता हूँ। कृपया इनमें से कोई विषय लिखें!';
  }
  return 'मी किमान वेतन, थकीत पगार, ओव्हरटाइम, रात्रीची महिला सुरक्षा (११२/१०९१/१८१), डिजिटल करार, ओळखपत्र आणि ई-श्रम (१४४३४) / मोफत कायदेशीर मदत (१५१००) बाबत माहिती देऊ शकतो. कृपया यापैकी विषय लिहून विचारा!';
}

function showAssistantModal() {
  const t = getText(ui.lang);
  openModal(
    t.assistantModalTitle,
    `
      <div class="notice-box">${esc(t.asstDisclaimer)}</div>
      <div class="asst-chat-box" id="asstChatBox">
        <div class="asst-msg asst-msg-bot">${esc(t.asstWelcome)}</div>
      </div>
      <form class="asst-input-row" id="asstChatForm">
        <input id="asstQueryInput" type="text" required placeholder="${esc(t.asstChatPlaceholder)}" autocomplete="off" />
        <button class="btn btn-sm btn-primary" type="submit">${esc(t.asstSendBtn)}</button>
      </form>
      <div style="font-size:0.8rem;font-weight:700;color:var(--navy);margin-bottom:6px;">${esc(t.asstFaqHeading)}</div>
      <div id="faqList">
        ${ASSISTANT_FAQS.map((f, idx) => `
          <button class="faq-btn" data-faq-idx="${idx}" type="button">❓ ${esc(f.q)}</button>
        `).join('')}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
        <button class="btn btn-sm btn-whatsapp" id="assistantWaBtn" type="button">${esc(t.waBtnLabel)}</button>
        <button class="btn btn-sm btn-outline" id="assistantGotoGrievance" type="button">${esc(t.asstGrievanceBtn)}</button>
      </div>
    `
  );

  const chatBox = document.getElementById('asstChatBox');
  const appendMsg = (text, who) => {
    if (!chatBox) return;
    const div = document.createElement('div');
    div.className = `asst-msg ${who === 'user' ? 'asst-msg-user' : 'asst-msg-bot'}`;
    div.textContent = text;
    chatBox.appendChild(div);
    chatBox.scrollTop = chatBox.scrollHeight;
  };

  document.getElementById('asstChatForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const inp = document.getElementById('asstQueryInput');
    const qText = (inp?.value || '').trim();
    if (!qText) return;
    appendMsg(qText, 'user');
    inp.value = '';
    appendMsg(answerAssistantQuery(qText, ui.lang), 'bot');
  });

  modalBodyEl.querySelectorAll('[data-faq-idx]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const f = ASSISTANT_FAQS[Number(btn.dataset.faqIdx)];
      if (!f) return;
      appendMsg(f.q, 'user');
      appendMsg(f.a, 'bot');
    });
  });
  document.getElementById('assistantWaBtn')?.addEventListener('click', () => openWhatsAppOfficialOrInfo());
  document.getElementById('assistantGotoGrievance')?.addEventListener('click', () => {
    closeModal();
    switchTab('grievance');
  });
}

function showPosterModal() {
  openModal(
    `${BRAND.mrTitle} — ${BRAND.enTitle}`,
    `
      <img src="./assets/poster.jpg" alt="श्रमसाथी सुरक्षा पोस्टर" style="width:100%;border-radius:10px;display:block;" />
      <p style="font-size:0.84rem;color:var(--muted);margin-top:8px;">${esc(BRAND.slogan)} — ${esc(BRAND.footerTag)}</p>
    `
  );
}

function showRulesAndPrivacyModal() {
  openModal(
    'नियमावली व गोपनीयता धोरण (DPDP Act, 2023)',
    `
      <div class="notice-box">${esc(DPDP_PRIVACY_TEXT).replace(/\n/g, '<br/>')}</div>
      <h4>कामगारांसाठी प्रमुख नियम</h4>
      <ul>${WORKER_RULES.slice(0, 5).map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
      <h4>मालकांसाठी प्रमुख नियम</h4>
      <ul>${EMPLOYER_RULES.slice(0, 5).map((r) => `<li>${esc(r)}</li>`).join('')}</ul>
      <p style="font-size:0.82rem;color:var(--amber);">संपूर्ण नियमावली 'प्रशासन व प्रकल्प' टॅबमध्ये उपलब्ध आहे.</p>
    `
  );
}

function resizeImageToDataUrl(file, maxW = 220, maxH = 260) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const scale = Math.min(maxW / img.width, maxH / img.height, 1);
        const w = Math.max(80, Math.round(img.width * scale));
        const h = Math.max(80, Math.round(img.height * scale));
        const canvas = document.createElement('canvas');
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL('image/jpeg', 0.82));
      };
      img.onerror = reject;
      img.src = reader.result;
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function loadImg(src) {
  return new Promise((resolve) => {
    if (!src) return resolve(null);
    const img = new Image();
    if (!String(src).startsWith('data:')) img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

async function downloadIdCardPng(w) {
  const canvas = document.createElement('canvas');
  canvas.width = 920;
  canvas.height = 560;
  const ctx = canvas.getContext('2d');

  // Card Background
  const grad = ctx.createLinearGradient(0, 0, 920, 560);
  grad.addColorStop(0, '#091B2C');
  grad.addColorStop(0.6, '#0F2942');
  grad.addColorStop(1, '#1E3A5F');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 920, 560);

  // Gold Border & Tricolor Top Stripe
  ctx.strokeStyle = '#FACC15';
  ctx.lineWidth = 8;
  ctx.strokeRect(10, 10, 900, 540);

  const stripe = ctx.createLinearGradient(14, 0, 906, 0);
  stripe.addColorStop(0, '#F97316');
  stripe.addColorStop(0.5, '#FACC15');
  stripe.addColorStop(1, '#16A34A');
  ctx.fillStyle = stripe;
  ctx.fillRect(14, 14, 892, 10);

  // Header Logo & Title
  const logoImg = await loadImg('./assets/app-logo.jpg');
  if (logoImg) {
    ctx.fillStyle = '#FFFFFF';
    ctx.fillRect(36, 40, 76, 76);
    ctx.drawImage(logoImg, 40, 44, 68, 68);
  }
  ctx.fillStyle = '#FFFFFF';
  ctx.font = 'bold 30px sans-serif';
  ctx.fillText('श्रमसाथी सुरक्षा | SHRAMSAATHI SURAKSHA (S.S.S.)', 130, 74);
  ctx.fillStyle = '#FDE68A';
  ctx.font = 'bold 20px sans-serif';
  ctx.fillText('कामगार हक्क व महिला सुरक्षा मंच  •  डिजिटल ओळखपत्र', 130, 106);

  // Tier Pill
  const tier = VERIFICATION_TIERS[w.tier] || VERIFICATION_TIERS.primary;
  ctx.fillStyle = '#DCFCE7';
  ctx.fillRect(670, 122, 212, 34);
  ctx.fillStyle = '#166534';
  ctx.font = 'bold 17px sans-serif';
  ctx.fillText(tier.label, 686, 145);

  ctx.strokeStyle = 'rgba(255,255,255,0.22)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(36, 134);
  ctx.lineTo(650, 134);
  ctx.stroke();

  // Photo Box
  ctx.fillStyle = '#E2E8F0';
  ctx.fillRect(40, 165, 190, 225);
  ctx.strokeStyle = '#FACC15';
  ctx.lineWidth = 4;
  ctx.strokeRect(40, 165, 190, 225);

  const photoImg = await loadImg(w.photo);
  if (photoImg) {
    ctx.drawImage(photoImg, 42, 167, 186, 221);
  } else {
    ctx.fillStyle = '#0F2942';
    ctx.font = 'bold 72px sans-serif';
    ctx.fillText(String(w.name || 'S').trim().charAt(0).toUpperCase(), 110, 300);
  }

  // ID Number Pill
  ctx.fillStyle = 'rgba(250, 204, 21, 0.2)';
  ctx.fillRect(40, 405, 190, 36);
  ctx.fillStyle = '#FDE68A';
  ctx.font = 'bold 20px sans-serif';
  ctx.fillText(w.id, 78, 430);

  // Worker Details (maxWidth prevents clipping on long names/skills)
  ctx.fillStyle = '#FFFFFF';
  ctx.font = 'bold 34px sans-serif';
  ctx.fillText(String(w.name || ''), 260, 202, 620);

  ctx.fillStyle = '#FDE68A';
  ctx.font = 'bold 22px sans-serif';
  ctx.fillText(`${w.skill || ''}`, 260, 238, 620);

  ctx.fillStyle = 'rgba(255,255,255,0.09)';
  ctx.fillRect(260, 260, 622, 182);

  ctx.fillStyle = '#E5E7EB';
  ctx.font = '21px sans-serif';
  ctx.fillText(`कार्यक्षेत्र: ${w.sector || ''}`, 280, 298, 584);
  ctx.fillText(`परिसर: ${w.area || ''}   |   लिंग: ${w.gender || ''}   |   वय: ${w.age || ''}   |   रेटिंग: ★ ${w.rating ?? 5}`, 280, 336, 584);
  ctx.fillText(`मोबाईल: ${w.mobile || ''}   |   नोंदणी दिनांक: ${w.createdAt || todayDate()}`, 280, 374, 584);
  ctx.fillText(`आपत्कालीन संपर्क: ${maskMobileInText(w.emergencyContact)}`, 280, 412, 584);

  // Footer
  ctx.fillStyle = 'rgba(0,0,0,0.35)';
  ctx.fillRect(14, 488, 892, 58);
  ctx.fillStyle = '#FDE68A';
  ctx.font = 'bold 18px sans-serif';
  ctx.fillText('कामाचा सन्मान, सुरक्षिततेची हमी, हक्काचा न्याय!  |  आपत्कालीन मदत: 112 / 1091 / 15100', 40, 524);

  const link = document.createElement('a');
  link.download = `${w.id}-ShramSaathi-Card.png`;
  link.href = canvas.toDataURL('image/png');
  link.click();
  showToast('व्हिजिटिंग कार्ड इमेज डाउनलोड झाली!', 'ok');
}

function showWorkerIdCardModal(workerId) {
  const w = state.workers.find((x) => x.id === workerId);
  if (!w) return;
  const t = getText(ui.lang);
  const initialChar = esc(String(w.name || 'S').trim().charAt(0).toUpperCase());
  openModal(
    `${t.idCardModalTitle} — ${w.id}`,
    `
      <div class="visiting-id-card">
        <div class="visiting-id-stripe"></div>
        <div class="visiting-id-top">
          <div class="visiting-id-brand">
            <img src="./assets/app-logo.jpg" alt="S.S.S. Logo" />
            <div>
              <div style="font-weight:800;font-size:0.95rem;line-height:1.2;">${esc(BRAND.mrTitle)} <span style="color:#FDE68A;">S.S.S.</span></div>
              <div style="font-size:0.7rem;color:#FDE68A;">${esc(BRAND.subTitle)}</div>
            </div>
          </div>
          ${tierBadge(w.tier)}
        </div>

        <div class="visiting-id-body">
          <div class="visiting-photo-box">
            ${w.photo
              ? `<img src="${esc(w.photo)}" alt="${esc(w.name)}" class="visiting-photo" />`
              : `<div class="visiting-photo">${initialChar}</div>`}
            <div class="visiting-id-no">${esc(w.id)}</div>
          </div>

          <div>
            <div class="visiting-name">${esc(w.name)}</div>
            <div class="visiting-role">${esc(w.skill)}</div>
            <div class="visiting-details">
              <div><strong>कार्यक्षेत्र:</strong> ${esc(w.sector)}</div>
              <div><strong>परिसर:</strong> ${esc(w.area)} • ⭐ ${esc(w.rating)}</div>
              <div><strong>लिंग / वय:</strong> ${esc(w.gender)}, ${esc(w.age)} वर्षे</div>
              <div><strong>मोबाईल:</strong> ${esc(w.mobile)}</div>
              <div><strong>आपत्कालीन:</strong> ${esc(maskMobileInText(w.emergencyContact))}</div>
            </div>
          </div>
        </div>

        <div class="visiting-id-footer">
          <span>कामाचा सन्मान, सुरक्षिततेची हमी, हक्काचा न्याय!</span>
          <span>दिनांक: ${esc(w.createdAt || todayDate())}</span>
        </div>
      </div>

      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
        <button class="btn btn-primary btn-sm" id="downloadCardPngBtn" type="button">⬇️ कार्ड डाउनलोड करा (PNG)</button>
        <button class="btn btn-whatsapp btn-sm" id="shareIdCardWaBtn" type="button">📲 WhatsApp वर शेअर</button>
        <button class="btn btn-outline btn-sm" id="printIdCardBtn" type="button">🖨️ प्रिंट</button>
        <label class="btn btn-navy btn-sm" style="cursor:pointer;">
          📷 फोटो जोडा / बदला
          <input type="file" id="modalPhotoUpload" accept="image/*" style="display:none;" />
        </label>
        <button class="btn btn-outline btn-sm" id="editFromIdCardBtn" type="button">✏️ माहिती दुरुस्त करा</button>
      </div>
      <p style="font-size:0.76rem;color:var(--muted);margin:8px 0 0;">टीप: पडताळणी स्तर केवळ कागदपत्र/OTP तपासणीचा दर्जा दर्शवतो; आधार क्रमांक व घराचा पत्ता सुरक्षित ठेवला आहे.</p>
    `
  );

  document.getElementById('downloadCardPngBtn')?.addEventListener('click', () => downloadIdCardPng(w));
  document.getElementById('printIdCardBtn')?.addEventListener('click', () => window.print());
  document.getElementById('shareIdCardWaBtn')?.addEventListener('click', () => {
    const summary = `श्रमसाथी सुरक्षा (S.S.S.) डिजिटल ओळखपत्र\nID: ${w.id}\nनाव: ${w.name}\nकौशल्य: ${w.skill}\nकार्यक्षेत्र: ${w.sector}\nपरिसर: ${w.area}\nसंपर्क (सुरक्षित): ${w.mobile}\nसाइट: ${SITE_CONFIG.siteUrl}`;
    shareOnWhatsApp(summary);
  });
  document.getElementById('editFromIdCardBtn')?.addEventListener('click', () => showEditWorkerModal(w.id, true));
  document.getElementById('modalPhotoUpload')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      w.photo = await resizeImageToDataUrl(file);
      appendAudit(state, 'ओळखपत्र फोटो', `${w.name} (${w.id}) यांचा फोटो अद्ययावत केला.`);
      saveState(state);
      showToast('फोटो कार्डवर जोडला गेला!', 'ok');
      showWorkerIdCardModal(w.id);
      render();
    } catch {
      showToast('फोटो वाचताना अडचण आली. कृपया दुसरी इमेज निवडा.', 'err');
    }
  });
}

function bindModalCustomSelects() {
  modalBodyEl.querySelectorAll('[data-custom-select]').forEach((sel) => {
    sel.addEventListener('change', () => {
      const inp = modalBodyEl.querySelector(`[data-custom-input="${sel.dataset.customSelect}"]`);
      if (!inp) return;
      const isCustom = sel.value === '__custom__';
      inp.style.display = isCustom ? 'block' : 'none';
      inp.required = isCustom;
      if (isCustom) inp.focus();
    });
  });
}

function showEditWorkerModal(workerId, reopenCardAfter = false) {
  const w = state.workers.find((x) => x.id === workerId);
  if (!w) return;
  openModal(
    `कामगार प्रोफाइल दुरुस्त करा — ${w.id}`,
    `
      <form id="editWorkerForm" class="form-grid">
        <div class="form-grid form-grid-2">
          <div class="field">
            <label>पूर्ण नाव *</label>
            <input name="name" value="${esc(w.name)}" required />
          </div>
          <div class="field">
            <label>नवीन मोबाईल नंबर (बदलायचा असल्यास १० अंकी)</label>
            <input name="newMobile" pattern="[0-9]{10}" maxlength="10" placeholder="सध्या: ${esc(w.mobile)}" />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>वय (किमान १८) *</label>
            <input name="age" type="number" min="18" max="75" value="${esc(w.age)}" required />
          </div>
          <div class="field">
            <label>लिंग *</label>
            <select name="gender" required>
              <option value="महिला" ${w.gender === 'महिला' ? 'selected' : ''}>महिला</option>
              <option value="पुरुष" ${w.gender === 'पुरुष' ? 'selected' : ''}>पुरुष</option>
              <option value="इतर" ${w.gender === 'इतर' ? 'selected' : ''}>इतर</option>
            </select>
          </div>
        </div>

        <div class="form-grid form-grid-2">
          ${renderSelectWithCustom({
            name: 'area',
            label: 'जिल्हा / तालुका / परिसर *',
            options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
            currentValue: w.area,
            placeholder: 'नेमके गाव / परिसर हाताने लिहा',
          })}
          ${renderSelectWithCustom({
            name: 'sector',
            label: 'कार्यक्षेत्र *',
            options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
            currentValue: w.sector,
            placeholder: 'कार्यक्षेत्र हाताने लिहा',
          })}
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>कामाचा प्रकार व कौशल्य *</label>
            <input name="skill" value="${esc(w.skill)}" required />
          </div>
          <div class="field">
            <label>उपलब्ध वेळ</label>
            <input name="availability" value="${esc(w.availability || '')}" />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>अपेक्षित वेतन (₹) *</label>
            <input name="expectedWage" type="number" min="300" value="${esc(w.expectedWage)}" required />
          </div>
          <div class="field">
            <label>वेतनाचा प्रकार *</label>
            <select name="wageUnit" required>
              <option value="दिवस" ${(w.wageUnit || 'दिवस') === 'दिवस' ? 'selected' : ''}>दैनिक / इव्हेंट मानधन</option>
              <option value="महिना" ${w.wageUnit === 'महिना' ? 'selected' : ''}>मासिक पगार</option>
            </select>
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>आपत्कालीन संपर्क (नाते व नंबर) *</label>
            <input name="emergencyContact" value="${esc(w.emergencyContact)}" required />
          </div>
          <div class="field">
            <label>पेमेंट पसंती / प्रमाणपत्र</label>
            <input name="paymentPref" value="${esc(w.paymentPref || '')}" />
          </div>
        </div>

        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button type="submit" class="btn btn-green">बदल सेव्ह करा ✓</button>
          <button type="button" class="btn btn-outline" id="cancelEditWorkerBtn">रद्द करा</button>
        </div>
      </form>
    `
  );
  bindModalCustomSelects();
  document.getElementById('cancelEditWorkerBtn')?.addEventListener('click', () => {
    if (reopenCardAfter) showWorkerIdCardModal(w.id);
    else closeModal();
  });
  document.getElementById('editWorkerForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    w.name = String(fd.get('name')).trim();
    const newMob = String(fd.get('newMobile') || '').trim();
    if (/^\d{10}$/.test(newMob)) w.mobile = maskMobile(newMob);
    w.age = Number(fd.get('age'));
    w.gender = String(fd.get('gender'));
    w.area = readCustomSelectValue(fd, 'area');
    w.sector = readCustomSelectValue(fd, 'sector');
    w.skill = String(fd.get('skill')).trim();
    w.availability = String(fd.get('availability') || '').trim();
    w.expectedWage = Number(fd.get('expectedWage'));
    w.wageUnit = String(fd.get('wageUnit'));
    w.emergencyContact = maskMobileInText(fd.get('emergencyContact'));
    w.paymentPref = String(fd.get('paymentPref') || '').trim();
    appendAudit(state, 'प्रोफाइल दुरुस्ती', `कामगार ${w.name} (${w.id}) यांची माहिती अद्ययावत केली.`);
    saveState(state);
    showToast('कामगार प्रोफाइल यशस्वीरीत्या दुरुस्त झाली!', 'ok');
    render();
    if (reopenCardAfter) showWorkerIdCardModal(w.id);
    else closeModal();
  });
}

function showEditEmployerModal(empId) {
  const emp = state.employers.find((x) => x.id === empId);
  if (!emp) return;
  openModal(
    `मालक / संस्था प्रोफाइल दुरुस्त करा — ${emp.id}`,
    `
      <form id="editEmployerForm" class="form-grid">
        <div class="form-grid form-grid-2">
          <div class="field">
            <label>व्यक्ती किंवा संस्थेचे नाव *</label>
            <input name="orgName" value="${esc(emp.orgName)}" required />
          </div>
          <div class="field">
            <label>अधिकृत प्रतिनिधी नाव *</label>
            <input name="ownerName" value="${esc(emp.ownerName)}" required />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          ${renderSelectWithCustom({
            name: 'area',
            label: 'व्यवसायाचा परिसर *',
            options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
            currentValue: emp.area,
            placeholder: 'नेमके ठिकाण हाताने लिहा',
          })}
          ${renderSelectWithCustom({
            name: 'sector',
            label: 'व्यवसायाचे स्वरूप *',
            options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
            currentValue: emp.sector,
            placeholder: 'व्यवसायाचे स्वरूप हाताने लिहा',
          })}
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>GST / Shop Act / नोंदणी</label>
            <input name="regInfo" value="${esc(emp.regInfo || '')}" />
          </div>
          <div class="field">
            <label>वेतन जबाबदार व्यक्ती *</label>
            <input name="paymentOfficer" value="${esc(emp.paymentOfficer || '')}" required />
          </div>
        </div>

        <div class="field">
          <label>महिला सुरक्षा व तक्रार अधिकारी *</label>
          <input name="grievanceOfficer" value="${esc(emp.grievanceOfficer || '')}" required />
        </div>

        <label class="check-row">
          <input type="checkbox" name="nightTransport" ${emp.nightTransport ? 'checked' : ''} />
          <span>रात्रीच्या कामासाठी सुरक्षित वाहतूक (पिकअप-ड्रॉप) सुविधा उपलब्ध आहे.</span>
        </label>

        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button type="submit" class="btn btn-green">बदल सेव्ह करा ✓</button>
          <button type="button" class="btn btn-outline" id="cancelEditEmpBtn">रद्द करा</button>
        </div>
      </form>
    `
  );
  bindModalCustomSelects();
  document.getElementById('cancelEditEmpBtn')?.addEventListener('click', closeModal);
  document.getElementById('editEmployerForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    emp.orgName = String(fd.get('orgName')).trim();
    emp.ownerName = String(fd.get('ownerName')).trim();
    emp.area = readCustomSelectValue(fd, 'area');
    emp.sector = readCustomSelectValue(fd, 'sector');
    emp.regInfo = String(fd.get('regInfo') || '').trim();
    emp.paymentOfficer = String(fd.get('paymentOfficer')).trim();
    emp.grievanceOfficer = String(fd.get('grievanceOfficer')).trim();
    emp.nightTransport = Boolean(fd.get('nightTransport'));
    appendAudit(state, 'प्रोफाइल दुरुस्ती', `संस्था ${emp.orgName} (${emp.id}) यांची माहिती अद्ययावत केली.`);
    saveState(state);
    closeModal();
    showToast('संस्था / मालक प्रोफाइल दुरुस्त झाली!', 'ok');
    render();
  });
}

function showDeleteMemberModal(kind, id) {
  const isWorker = kind === 'worker';
  const item = isWorker
    ? state.workers.find((x) => x.id === id)
    : state.employers.find((x) => x.id === id);
  if (!item) return;
  const displayName = isWorker ? item.name : item.orgName;
  openModal(
    `नोंद काढून टाकायची का? — ${id}`,
    `
      <p>तुम्हाला <strong>${esc(displayName)} (${esc(id)})</strong> ही नोंद काढून टाकायची आहे का? (चुकून दोनदा नोंदणी झाल्यास हे उपयुक्त आहे.)</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
        <button type="button" class="btn btn-danger btn-sm" id="confirmDeleteMemberBtn">होय, काढून टाका</button>
        <button type="button" class="btn btn-outline btn-sm" id="cancelDeleteMemberBtn">रद्द करा</button>
      </div>
    `
  );
  document.getElementById('cancelDeleteMemberBtn')?.addEventListener('click', closeModal);
  document.getElementById('confirmDeleteMemberBtn')?.addEventListener('click', () => {
    if (isWorker) state.workers = state.workers.filter((x) => x.id !== id);
    else state.employers = state.employers.filter((x) => x.id !== id);
    appendAudit(state, 'नोंद काढली', `${displayName} (${id}) ही नोंद हटवली.`);
    saveState(state);
    closeModal();
    showToast(`${displayName} (${id}) नोंद काढून टाकली.`, 'ok');
    render();
  });
}

function showFullContractModal(agrId) {
  const agr = state.agreements.find((a) => a.id === agrId);
  if (!agr) return;
  const pay = calcTotalAgreementPay(agr);
  const txt = `श्रमसाथी सुरक्षा (S.S.S.) — १७-मुद्दे डिजिटल काम करार
करार नोंदणी क्रमांक: ${agr.id}
--------------------------------------------------
१. काम देणाऱ्याचे नाव (मालक): ${agr.employerName} (${agr.employerId})
२. काम स्वीकारणारे कामगार: ${agr.assignedWorkers.map((w) => `${w.name} (${w.workerId}) [संमती: ${w.consent ? 'होय ✓' : 'प्रलंबित'}]`).join(', ')}
३. कामाचे स्वरूप व शीर्षक: ${agr.title} (${agr.sector})
४. कामाचे ठिकाण: ${agr.area}
५. कामाची तारीख: ${agr.workDate}
६. काम सुरू होण्याची वेळ: ${agr.startTime}
७. अपेक्षित समाप्तीची वेळ: ${agr.endTime}
८. निश्चित वेतन: प्रति कामगार ₹${agr.wagePerWorker} (एकूण नियोजित: ₹${pay.total})
९. पेमेंटची पद्धत: ${agr.paymentMethod || 'UPI / बँक / रोख पावती'}
१०. पेमेंटची अंतिम तारीख: ${agr.paymentDueDate}
११. ओव्हरटाइमचे नियम: ₹${agr.overtimeRatePerHour}/तास (सध्या नोंदवलेले: ${agr.overtimeHours} तास)
१२. जेवण आणि विश्रांतीची व्यवस्था: ${agr.mealBreak || 'करारानुसार जेवण व विश्रांती'}
१३. प्रवासाची व्यवस्था: ${agr.travelArrangement || (agr.nightTransportRequired ? 'रात्री सुरक्षित पिकअप-ड्रॉप' : 'स्वखर्चाने')}
१४. सुरक्षा आणि आपत्कालीन जबाबदारी: ${agr.safetyResponsibility || 'कार्यस्थळ सुरक्षितता व प्रथमोपचार'}
१५. काम रद्द झाल्यास लागू अटी: ${agr.cancellationTerms || 'पूर्वसूचना अनिवार्य; मनमानी कपात नाही'}
१६. दोन्ही पक्षांची संमती: मालक [${agr.employerConsent ? 'होय ✓' : 'प्रलंबित'}], कामगार स्वतंत्र संमती नोंदवलेली
१७. टीप: प्रत्यक्ष वेतन लागू किमान वेतन व कायदेशीर श्रेणीप्रमाणे राहील. मंचावरील बदलांची नोंद ठेवण्यात येते.`;

  openModal(
    `संपूर्ण डिजिटल करार प्रत — ${agr.id}`,
    `
      <pre class="draft-pre">${esc(txt)}</pre>
      <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
        <button class="btn btn-primary btn-sm" id="copyContractBtn" type="button">📋 करार प्रत कॉपी करा</button>
        <button class="btn btn-whatsapp btn-sm" id="shareContractWaBtn" type="button">📲 WhatsApp वर शेअर</button>
        <button class="btn btn-navy btn-sm" id="downloadContractBtn" type="button">⬇️ डाउनलोड (.txt)</button>
        <button class="btn btn-outline btn-sm" id="printContractBtn" type="button">🖨️ प्रिंट</button>
      </div>
    `
  );
  document.getElementById('copyContractBtn')?.addEventListener('click', () => copyText(txt));
  document.getElementById('shareContractWaBtn')?.addEventListener('click', () => shareOnWhatsApp(txt));
  document.getElementById('downloadContractBtn')?.addEventListener('click', () => {
    downloadTextFile(`${agr.id.replace(/\//g, '-')}.txt`, txt);
    showToast('करार प्रत डाउनलोड झाली!', 'ok');
  });
  document.getElementById('printContractBtn')?.addEventListener('click', () => window.print());
}

/* ---------------- RENDERERS ---------------- */

function applyChromeLanguage() {
  const t = getText(ui.lang);
  document.documentElement.lang = ui.lang;
  if (t.pageTitle) document.title = t.pageTitle;
  const titleEl = document.getElementById('hdrBrandTitle');
  const subEl = document.getElementById('hdrBrandSub');
  const asstEl = document.getElementById('assistantBtn');
  const installEl = document.getElementById('installPwaBtn');
  const sosEl = document.getElementById('topSosBtn');
  if (titleEl) titleEl.textContent = t.brandTitle;
  if (subEl) subEl.textContent = t.brandSub;
  if (asstEl) asstEl.textContent = t.assistantBtn;
  if (installEl) installEl.textContent = t.installBtn;
  if (sosEl) sosEl.textContent = t.sosBtn;

  document.querySelectorAll('#desktopNav .nav-btn').forEach((btn) => {
    const key = btn.dataset.tab;
    if (t.nav[key]) btn.textContent = t.nav[key];
  });
  document.querySelectorAll('#mobileNav .mnav-btn').forEach((btn) => {
    const key = btn.dataset.tab;
    const lbl = btn.querySelector('.mnav-lbl');
    if (lbl && t.mnav[key]) lbl.textContent = t.mnav[key];
  });

  const stateSel = document.getElementById('stateSelector');
  if (stateSel) {
    stateSel.innerHTML = STATES.map((st) => {
      const label = ui.lang === 'hi' ? st.nameHi : ui.lang === 'en' ? st.nameEn : st.nameMr;
      return `<option value="${esc(st.id)}" ${ui.selectedState === st.id ? 'selected' : ''}>${esc(label)}</option>`;
    }).join('');
  }
  const langSel = document.getElementById('langSelector');
  if (langSel) langSel.value = ui.lang;

  renderFooter();
}

function renderFooter() {
  const footerEl = document.getElementById('siteFooter');
  if (!footerEl) return;
  const t = getText(ui.lang);
  footerEl.innerHTML = `
    <div class="footer-inner">
      <div style="font-weight:700;color:var(--navy);">${esc(t.footerBanner)}</div>
      <div>${esc(t.footerDisclaimer)}</div>
      <div class="footer-links">
        <button class="btn btn-sm btn-danger" type="button" id="ftrSosBtn">${esc(t.footerSosBtn)}</button>
        <button class="btn btn-sm btn-whatsapp" type="button" id="ftrWaBtn">${esc(t.waBtnLabel)}</button>
        <button class="btn btn-sm btn-outline" type="button" id="ftrPrivacyBtn">${esc(t.footerPrivacyBtn)}</button>
        <button class="btn btn-sm btn-outline" type="button" id="ftrLegalBtn">${esc(t.footerLegalBtn)}</button>
      </div>
      <div class="footer-meta">
        <span>${esc(t.footerLocalNote)}</span>
        <span>${esc(t.brandTitle)} (S.S.S.) • v${esc(SITE_CONFIG.version)}</span>
      </div>
    </div>
  `;
  document.getElementById('ftrSosBtn')?.addEventListener('click', triggerSosModal);
  document.getElementById('ftrWaBtn')?.addEventListener('click', () => openWhatsAppOfficialOrInfo());
  document.getElementById('ftrPrivacyBtn')?.addEventListener('click', showRulesAndPrivacyModal);
  document.getElementById('ftrLegalBtn')?.addEventListener('click', () => {
    ui.adminSubtab = 'legal';
    switchTab('admin');
  });
}

function renderHome() {
  const t = getText(ui.lang);
  const activeStateObj = STATES.find((s) => s.id === ui.selectedState) || STATES[0];
  const stateDisplay = ui.lang === 'hi' ? activeStateObj.nameHi : ui.lang === 'en' ? activeStateObj.nameEn : activeStateObj.nameMr;

  const filteredAgreements = state.agreements.filter((a) => {
    const areaOk = ui.areaFilter === 'सर्व' || a.area === ui.areaFilter;
    const secOk = ui.sectorFilter === 'सर्व' || a.sector === ui.sectorFilter;
    return areaOk && secOk;
  });

  const paidCount = state.agreements.filter((a) => a.paymentStatus.includes('पूर्ण')).length;
  const openComplaints = state.complaints.filter((c) => c.status !== 'निकाली / समेट').length;

  return `
    <section class="hero">
      <div class="hero-grid">
        <div>
          <span class="hero-badge">${esc(t.brandTitle)} • ${esc(stateDisplay)} (${esc(t.pilotPill)})</span>
          <h1>${esc(t.slogan)}</h1>
          <p>${esc(t.mainMsg)} ${esc(t.heroDesc)}</p>
          <div class="hero-cta">
            <button class="btn btn-primary" data-goto="register" data-sub="worker" type="button">${esc(t.ctaWorker)}</button>
            <button class="btn btn-outline-light" data-goto="register" data-sub="employer" type="button">${esc(t.ctaEmployer)}</button>
            <button class="btn btn-green" data-goto="jobs" type="button">${esc(t.ctaJobs)}</button>
            <button class="btn btn-whatsapp" id="homeWaBtn" type="button">${esc(t.waBtnLabel)}</button>
          </div>
        </div>
        <div class="poster-card">
          <img src="./assets/poster.jpg" alt="श्रमसाथी सुरक्षा पोस्टर" class="poster-thumb" id="openPosterBtn" />
          <div class="poster-cap">${esc(t.footerBanner)}</div>
        </div>
      </div>
    </section>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-num">${state.workers.length}</div>
        <div class="kpi-label">${esc(t.kpiWorkers)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-num">${state.employers.length}</div>
        <div class="kpi-label">${esc(t.kpiEmployers)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-num">${state.agreements.length} <span style="font-size:0.85rem;color:var(--green);">(${paidCount} ${esc(t.paidSuffix)})</span></div>
        <div class="kpi-label">${esc(t.kpiAgreements)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-num" style="color:var(--red);">${openComplaints}</div>
        <div class="kpi-label">${esc(t.kpiComplaints)}</div>
      </div>
    </div>

    <div class="pillars">
      ${t.pillars.map((p) => `<div class="pillar">${esc(p)}</div>`).join('')}
    </div>

    ${renderHelplineStrip(t)}
    ${renderDemoNotice(t)}

    <div class="card">
      <div class="card-title">
        <span>${esc(t.sectorsHeading)}</span>
      </div>
      <div class="grid-3">
        ${SECTORS.map((s) => `
          <div class="item-card" style="margin:0;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;gap:6px;">
              <strong>${esc(s.id)} ${esc(localizeSector(s.name, t))}</strong>
              <span class="badge ${s.phase.includes('पायलट') ? 'tier-inst' : 'tier-primary'}">${esc(s.phase)}</span>
            </div>
            <div style="font-size:0.82rem;color:var(--muted);">${esc(s.roles.join(', '))}</div>
          </div>
        `).join('')}
      </div>
    </div>

    <div class="card">
      <div class="card-title">
        <span>${esc(t.activeAgreementsTitle)} (${filteredAgreements.length})</span>
        <button class="btn btn-sm btn-navy" data-goto="agreements" type="button">${esc(t.viewAllAgreementsBtn)}</button>
      </div>
      <div class="form-grid form-grid-2" style="margin-bottom:12px;">
        <div class="field">
          <label for="homeAreaFilter">${esc(t.filterAreaLabel)}</label>
          <select id="homeAreaFilter">
            <option value="सर्व" ${ui.areaFilter === 'सर्व' ? 'selected' : ''}>${esc(t.filterAreaAll)}</option>
            ${PILOT_AREAS.map((a) => `<option value="${esc(a)}" ${ui.areaFilter === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}
          </select>
        </div>
        <div class="field">
          <label for="homeSectorFilter">${esc(t.filterSectorLabel)}</label>
          <select id="homeSectorFilter">
            <option value="सर्व" ${ui.sectorFilter === 'सर्व' ? 'selected' : ''}>${esc(t.filterSectorAll)}</option>
            ${SECTORS.map((s) => `<option value="${esc(s.name)}" ${ui.sectorFilter === s.name ? 'selected' : ''}>${esc(localizeSector(s.name, t))}</option>`).join('')}
          </select>
        </div>
      </div>

      ${filteredAgreements.length === 0
        ? `<p style="color:var(--muted);">${esc(t.noFilteredAgreements)}</p>`
        : filteredAgreements.map((agr) => {
            const pay = calcTotalAgreementPay(agr);
            return `
              <div class="item-card">
                <div class="item-head">
                  <div>
                    <strong>${esc(agr.title)}</strong>
                    <div style="font-size:0.8rem;color:var(--muted);">${esc(agr.id)} • ${esc(agr.employerName)}</div>
                  </div>
                  <span class="badge ${agr.paymentStatus.includes('पूर्ण') ? 'badge-ok' : 'badge-warn'}">${esc(agr.paymentStatus)}</span>
                </div>
                <div class="meta-row">
                  <span>📍 ${esc(agr.area)}</span>
                  <span>📅 ${esc(agr.workDate)} (${esc(agr.startTime)}–${esc(agr.endTime)})</span>
                  <span>👷 ${agr.workerCount} ${esc(t.workersWord)}</span>
                  <span>💰 ${esc(t.totalWord)} ₹${pay.total.toLocaleString('en-IN')}</span>
                </div>
              </div>
            `;
          }).join('')}
    </div>

    <div class="card">
      <div class="card-title"><span>${esc(t.schemesHeading)}</span></div>
      <div class="grid-2">
        ${WELFARE_SCHEMES.map((ws) => `
          <div class="item-card" style="margin:0;">
            <strong>${esc(ws.name)}</strong>
            <p style="font-size:0.83rem;color:var(--muted);margin:4px 0 8px;">${esc(ws.desc)}</p>
            <a href="${esc(ws.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline">${esc(t.officialInfoBtn)}</a>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function getFilteredJobs() {
  const q = ui.jobSearch.trim().toLowerCase();
  return state.jobPosts.filter((jp) => {
    const areaOk = ui.jobAreaFilter === 'सर्व' || jp.area === ui.jobAreaFilter;
    const secOk = ui.jobSectorFilter === 'सर्व' || jp.sector === ui.jobSectorFilter;
    const qOk = !q || `${jp.id} ${jp.title} ${jp.employerName} ${jp.area} ${jp.sector} ${jp.wage}`.toLowerCase().includes(q);
    return areaOk && secOk && qOk;
  });
}

function renderJobListItems() {
  const jobs = getFilteredJobs();
  if (jobs.length === 0) {
    return '<p style="color:var(--muted);">निवडलेल्या शोधात सध्या रोजगार जाहिराती नाहीत.</p>';
  }
  return jobs.map((jp) => `
    <div class="item-card" style="background:#fff;">
      <div class="item-head">
        <div>
          <strong>${esc(jp.title)}</strong>
          <div style="font-size:0.8rem;color:var(--muted);">${esc(jp.id)} • ${esc(jp.employerName)}</div>
        </div>
        <span class="badge badge-ok">${esc(jp.status)}</span>
      </div>
      <div class="meta-row">
        <span>📍 ${esc(jp.area)}</span>
        <span>🏷️ ${esc(jp.sector)}</span>
        <span>📅 ${esc(jp.workDate)} (${esc(jp.shiftTime)})</span>
        <span>💰 <strong>${esc(jp.wage)}</strong></span>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px;">
        <button class="btn btn-sm btn-primary" data-apply-job="${esc(jp.id)}" type="button">काम स्वीकारा / अर्ज (${jp.applicants.length})</button>
        <button class="btn btn-sm btn-whatsapp" data-share-job="${esc(jp.id)}" type="button">📲 शेअर</button>
        <button class="btn btn-sm btn-outline" data-goto="agreements" type="button">करार →</button>
        <button class="btn btn-sm btn-danger" data-del-job="${esc(jp.id)}" type="button" title="जाहिरात काढा">🗑️</button>
      </div>
    </div>
  `).join('');
}

function renderJobs() {
  const t = getText(ui.lang);
  const filtered = getFilteredJobs();
  return `
    ${renderDemoNotice(t)}
    <div class="grid-2">
      <div class="card">
        <div class="card-title">
          <span>${esc(t.jobsPostHeading)}</span>
          <span class="badge tier-primary">नोंदणी अनिवार्य</span>
        </div>
        <form id="newJobPostForm" class="form-grid">
          <div class="field">
            <label>कामाचे शीर्षक व पदे *</label>
            <input name="title" required placeholder="उदा. लग्न समारंभ केटरिंग (५ मदतनीस)" />
          </div>
          <div class="form-grid form-grid-2">
            ${renderSelectWithCustom({
              name: 'employerId',
              label: 'मालक / संस्था *',
              options: state.employers.map((e) => ({ value: e.id, label: e.orgName })),
              placeholder: 'नवीन मालक / संस्थेचे नाव लिहा (उदा. साईराज केटरिंग)',
              customLabel: '✍️ इतर / नवीन मालकाचे नाव हाताने लिहा',
            })}
            ${renderSelectWithCustom({
              name: 'area',
              label: 'परिसर / गाव / शहर *',
              options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
              placeholder: 'नेमके ठिकाण हाताने लिहा (उदा. मरकळ, चाकण, वाघोली)',
            })}
          </div>
          ${renderSelectWithCustom({
            name: 'sector',
            label: 'कामाचे क्षेत्र *',
            options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
            placeholder: 'कामाचे क्षेत्र हाताने लिहा',
          })}
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>तारीख / सुरुवात *</label>
              <input name="workDate" required value="${esc(todayDate())}" />
            </div>
            <div class="field">
              <label>शिफ्ट वेळ *</label>
              <input name="shiftTime" required placeholder="उदा. सकाळी ९ ते संध्याकाळी ६" />
            </div>
          </div>
          <div class="field">
            <label>ठरलेले वेतन व सुविधा *</label>
            <input name="wage" required placeholder="उदा. ₹900/दिवस + जेवण + वाहतूक" />
          </div>
          <button type="submit" class="btn btn-navy">${esc(t.jobsSubmitBtn)}</button>
        </form>
      </div>

      <div class="card">
        <div class="card-title"><span id="jobsCountHeading">${esc(t.jobsListHeading)} (${filtered.length})</span></div>
        <div class="filter-bar">
          <input id="jobSearchInput" type="search" value="${esc(ui.jobSearch)}" placeholder="${esc(t.jobSearchPlaceholder)}" aria-label="${esc(t.jobsListHeading)}" />
          <select id="jobAreaFilter" aria-label="${esc(t.filterAreaLabel)}">
            <option value="सर्व" ${ui.jobAreaFilter === 'सर्व' ? 'selected' : ''}>${esc(t.filterAreaAll)}</option>
            ${PILOT_AREAS.map((a) => `<option value="${esc(a)}" ${ui.jobAreaFilter === a ? 'selected' : ''}>${esc(a)}</option>`).join('')}
          </select>
          <select id="jobSectorFilter" aria-label="${esc(t.filterSectorLabel)}">
            <option value="सर्व" ${ui.jobSectorFilter === 'सर्व' ? 'selected' : ''}>${esc(t.filterSectorAll)}</option>
            ${SECTORS.map((s) => `<option value="${esc(s.name)}" ${ui.jobSectorFilter === s.name ? 'selected' : ''}>${esc(localizeSector(s.name, t))}</option>`).join('')}
          </select>
        </div>
        <div id="jobsListWrap">${renderJobListItems()}</div>
      </div>
    </div>
  `;
}

function renderDirectoryLists() {
  const q = ui.dirSearch.trim().toLowerCase();
  const workers = state.workers.filter((w) => !q || `${w.id} ${w.name} ${w.skill} ${w.sector} ${w.area}`.toLowerCase().includes(q));
  const employers = state.employers.filter((e) => !q || `${e.id} ${e.orgName} ${e.ownerName} ${e.sector} ${e.area}`.toLowerCase().includes(q));
  return `
    <div class="grid-2">
      <div class="card">
        <div class="card-title"><span>नोंदणीकृत कामगार (${workers.length})</span></div>
        ${workers.length === 0 ? '<p style="color:var(--muted);">शोधाशी जुळणारे कामगार आढळले नाहीत.</p>' : workers.map((w) => `
          <div class="item-card">
            <div class="item-head">
              <div>
                <strong>${esc(w.name)}</strong> <span style="font-size:0.78rem;color:var(--muted);">(${esc(w.id)})</span>
                <div style="font-size:0.82rem;color:var(--navy);">${esc(w.sector)} — ${esc(w.skill)}</div>
              </div>
              ${tierBadge(w.tier)}
            </div>
            <div class="meta-row">
              <span>📍 ${esc(w.area)}</span>
              <span>📱 ${esc(w.mobile)}</span>
              <span>💰 ₹${Number(w.expectedWage).toLocaleString('en-IN')}/${esc(w.wageUnit || 'दिवस')}</span>
              <span>⭐ ${esc(w.rating)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn btn-sm btn-outline" data-view-id="${esc(w.id)}" type="button">🪪 ओळखपत्र पहा</button>
              <button class="btn btn-sm btn-navy" data-edit-worker="${esc(w.id)}" type="button">✏️ प्रोफाइल दुरुस्त करा</button>
              <button class="btn btn-sm btn-danger" data-del-worker="${esc(w.id)}" type="button">🗑️</button>
            </div>
          </div>
        `).join('')}
      </div>

      <div class="card">
        <div class="card-title"><span>नोंदणीकृत मालक / कंत्राटदार (${employers.length})</span></div>
        ${employers.length === 0 ? '<p style="color:var(--muted);">शोधाशी जुळणारे मालक आढळले नाहीत.</p>' : employers.map((e) => `
          <div class="item-card">
            <div class="item-head">
              <div>
                <strong>${esc(e.orgName)}</strong> <span style="font-size:0.78rem;color:var(--muted);">(${esc(e.id)})</span>
                <div style="font-size:0.82rem;color:var(--navy);">${esc(e.sector)} • ${esc(e.regInfo || 'नोंदणीकृत')}</div>
              </div>
              ${tierBadge(e.tier)}
            </div>
            <div class="meta-row">
              <span>📍 ${esc(e.area)}</span>
              <span>👤 ${esc(e.ownerName)}</span>
              <span>🚗 रात्री वाहतूक: ${e.nightTransport ? 'होय ✓' : 'नाही'}</span>
              <span>⭐ ${esc(e.rating)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn btn-sm btn-navy" data-edit-emp="${esc(e.id)}" type="button">✏️ प्रोफाइल दुरुस्त करा</button>
              <button class="btn btn-sm btn-danger" data-del-emp="${esc(e.id)}" type="button">🗑️</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderRegister() {
  const t = getText(ui.lang);
  return `
    <div class="subtabs">
      <button class="subtab ${ui.regSubtab === 'worker' ? 'active' : ''}" data-regsub="worker" type="button">${esc(t.regWorkerSub)}</button>
      <button class="subtab ${ui.regSubtab === 'employer' ? 'active' : ''}" data-regsub="employer" type="button">${esc(t.regEmployerSub)}</button>
      <button class="subtab ${ui.regSubtab === 'directory' ? 'active' : ''}" data-regsub="directory" type="button">${esc(t.regDirSub)} (${state.workers.length + state.employers.length})</button>
    </div>

    ${ui.regSubtab === 'worker' ? `
      <div class="card">
        <div class="card-title">
          <span>${esc(t.regWorkerTitle)}</span>
          <span class="badge badge-ok">${esc(t.regFreeBadge)}</span>
        </div>
        <div class="notice-box">
          ही नोंदणी केवळ मंचावरील कामांसाठी आहे; बाहेरील रोजगार स्वीकारण्याच्या स्वातंत्र्यावर कोणतेही बंधन नाही. स्मार्टफोन नसलेल्या कामगारांसाठी सहाय्यक नोंदणी केंद्र उपलब्ध केले जाईल.
        </div>
        <form id="workerRegForm" class="form-grid">
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>पूर्ण नाव *</label>
              <input name="name" required placeholder="उदा. सुनीता जाधव" />
            </div>
            <div class="field">
              <label>मोबाईल क्रमांक *</label>
              <div class="otp-box">
                <input name="mobile" id="wMobile" required pattern="[0-9]{10}" maxlength="10" placeholder="१० अंकी नंबर" />
                <button type="button" class="btn btn-sm btn-navy" id="sendWorkerOtpBtn">OTP पाठवा</button>
              </div>
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>OTP पडताळणी * <span style="font-weight:400;color:var(--muted);">(तात्पुरता वेब OTP)</span></label>
              <input name="otp" id="wOtpInput" required placeholder="४ अंकी OTP टाका" />
            </div>
            <div class="field">
              <label>वय (किमान १८ वर्षे) *</label>
              <input name="age" type="number" min="18" max="75" required placeholder="उदा. २८" />
            </div>
          </div>
          <div id="workerOtpBanner"></div>

          <div class="field">
            <label>${esc(t.regPhotoLbl)}</label>
            <div class="photo-upload-wrap">
              ${ui.pendingWorkerPhoto
                ? `<img src="${esc(ui.pendingWorkerPhoto)}" alt="फोटो प्रिव्ह्यू" class="photo-thumb-preview" id="wPhotoPreview" />`
                : `<div class="photo-thumb-preview" id="wPhotoPreview" style="display:flex;align-items:center;justify-content:center;font-size:1.4rem;">📷</div>`}
              <div>
                <label class="btn btn-sm btn-navy file-btn-label" for="wPhotoInput" id="wPhotoPickBtn">${esc(ui.pendingWorkerPhoto ? t.photoSelectedLabel : t.choosePhotoBtn)}</label>
                <input type="file" id="wPhotoInput" accept="image/*" style="display:none;" />
                <div style="font-size:0.76rem;color:var(--muted);margin-top:4px;">${esc(t.photoHint)}</div>
              </div>
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>लिंग *</label>
              <select name="gender" required>
                <option value="महिला">महिला (महिला सुरक्षा व वाहतूक लागू)</option>
                <option value="पुरुष">पुरुष</option>
                <option value="इतर">इतर</option>
              </select>
            </div>
            ${renderSelectWithCustom({
              name: 'area',
              label: 'जिल्हा / तालुका / परिसर *',
              options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
              placeholder: 'नेमके गाव / परिसर हाताने लिहा',
            })}
          </div>

          <div class="form-grid form-grid-2">
            ${renderSelectWithCustom({
              name: 'sector',
              label: 'पसंतीचे कार्यक्षेत्र *',
              options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
              placeholder: 'कामाचे क्षेत्र हाताने लिहा',
            })}
            <div class="field">
              <label>कामाचा प्रकार, कौशल्य व अनुभव *</label>
              <input name="skill" required placeholder="उदा. आचारी मदतनीस, मंडप, सेल्स, पॅकिंग" />
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>अपेक्षित वेतन (₹) *</label>
              <input name="expectedWage" type="number" min="300" required placeholder="उदा. 1000 किंवा 15000" />
            </div>
            <div class="field">
              <label>वेतनाचा प्रकार *</label>
              <select name="wageUnit" required>
                <option value="दिवस">दैनिक / इव्हेंट मानधन</option>
                <option value="महिना">मासिक पगार</option>
              </select>
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>कामासाठी उपलब्ध वेळ</label>
              <input name="availability" placeholder="उदा. सकाळी ९ ते रात्री १०" />
            </div>
            <div class="field">
              <label>आपत्कालीन संपर्क व्यक्ती व नंबर *</label>
              <input name="emergencyContact" required placeholder="उदा. भाऊ - 98XXXXXXXX" />
            </div>
          </div>

          <div class="field">
            <label>पेमेंट स्वीकारण्याची पसंती व कौशल्य प्रमाणपत्र (असल्यास)</label>
            <input name="paymentPref" placeholder="उदा. UPI / बँक खाते / रोख पावती" />
          </div>

          <label class="check-row">
            <input type="checkbox" name="acceptRules" required />
            <span>मी कामगार नियमावली व DPDP Act गोपनीयता धोरण वाचले आहे. <button type="button" class="btn btn-sm btn-outline" id="openRulesFromWorker">नियम व धोरण पहा</button></span>
          </label>

          <button type="submit" class="btn btn-primary">कामगार नोंदणी पूर्ण करा</button>
        </form>
      </div>
    ` : ''}

    ${ui.regSubtab === 'employer' ? `
      <div class="card">
        <div class="card-title">
          <span>मालक आणि कंत्राटदार नोंदणी</span>
          <span class="badge tier-inst">जबाबदारी स्पष्टीकरण आवश्यक</span>
        </div>
        <form id="employerRegForm" class="form-grid">
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>व्यक्ती किंवा संस्थेचे नाव *</label>
              <input name="orgName" required placeholder="उदा. ज्ञानेश मंगल कार्यालय / सह्याद्री मॉल" />
            </div>
            <div class="field">
              <label>अधिकृत प्रतिनिधीचे नाव *</label>
              <input name="ownerName" required placeholder="उदा. राजेंद्र देशमुख" />
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>मोबाईल क्रमांक *</label>
              <div class="otp-box">
                <input name="mobile" id="eMobile" required pattern="[0-9]{10}" maxlength="10" placeholder="१० अंकी नंबर" />
                <button type="button" class="btn btn-sm btn-navy" id="sendEmployerOtpBtn">OTP पाठवा</button>
              </div>
            </div>
            <div class="field">
              <label>OTP पडताळणी * <span style="font-weight:400;color:var(--muted);">(तात्पुरता वेब OTP)</span></label>
              <input name="otp" id="eOtpInput" required placeholder="४ अंकी OTP टाका" />
            </div>
          </div>
          <div id="employerOtpBanner"></div>

          <div class="form-grid form-grid-2">
            ${renderSelectWithCustom({
              name: 'area',
              label: 'व्यवसायाचा पत्ता / परिसर *',
              options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
              placeholder: 'व्यवसायाचे नेमके ठिकाण हाताने लिहा',
            })}
            ${renderSelectWithCustom({
              name: 'sector',
              label: 'व्यवसायाचे स्वरूप *',
              options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
              placeholder: 'व्यवसायाचे स्वरूप हाताने लिहा',
            })}
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>GST / Shop Act / परवाने (लागू असल्यास)</label>
              <input name="regInfo" placeholder="उदा. Shop Act / उद्यम / GST" />
            </div>
            <div class="field">
              <label>वेतन देण्यास व हजेरी मंजूर करण्यास जबाबदार व्यक्ती *</label>
              <input name="paymentOfficer" required placeholder="नाव व पद" />
            </div>
          </div>

          <div class="field">
            <label>महिला सुरक्षा व तक्रारींसाठी जबाबदार अधिकारी *</label>
            <input name="grievanceOfficer" required placeholder="नाव व संपर्क अधिकारी" />
          </div>

          <label class="check-row">
            <input type="checkbox" name="nightTransport" />
            <span>रात्रीच्या कामासाठी लागू कायद्यानुसार सुरक्षित वाहतूक (पिकअप-ड्रॉप) व स्वच्छतागृह सुविधा पुरवण्याची जबाबदारी स्वीकारतो.</span>
          </label>

          <label class="check-row">
            <input type="checkbox" name="womenSafetyPromise" required />
            <span>मालक नियमावली, किमान वेतन व महिला सुरक्षा अटी मान्य आहेत.</span>
          </label>

          <button type="submit" class="btn btn-navy">मालक नोंदणी पूर्ण करा</button>
        </form>
      </div>
    ` : ''}

    ${ui.regSubtab === 'directory' ? `
      <div class="card" style="padding:12px 14px;margin-bottom:12px;">
        <input id="dirSearchInput" type="search" value="${esc(ui.dirSearch)}" placeholder="🔎 नाव, ID, कौशल्य किंवा परिसर शोधा..." style="width:100%;padding:9px 12px;border:1.5px solid #D1D5DB;border-radius:10px;font-size:0.9rem;font-family:inherit;" aria-label="सदस्य शोधा" />
      </div>
      <div id="dirListWrap">${renderDirectoryLists()}</div>
    ` : ''}
  `;
}

function renderAgreements() {
  const t = getText(ui.lang);
  return `
    <div class="card">
      <div class="card-title">
        <span>${esc(t.agrCreateHeading)}</span>
        <span class="badge badge-ok">प्रत्येक कामगाराला स्वतंत्र करार प्रत</span>
      </div>
      <form id="newAgreementForm" class="form-grid">
        <div class="form-grid form-grid-2">
          <div class="field">
            <label>कामाचे स्वरूप / शीर्षक *</label>
            <input name="title" required placeholder="उदा. लग्न समारंभ केटरिंग / मॉल सेल्स / कारखाना शिफ्ट" />
          </div>
          ${renderSelectWithCustom({
            name: 'employerId',
            label: 'मालक / संस्था निवडा *',
            options: state.employers.map((e) => ({ value: e.id, label: `${e.orgName} (${e.area})` })),
            placeholder: 'नवीन मालक / संस्थेचे नाव लिहा (उदा. साईराज केटरिंग)',
            customLabel: '✍️ इतर / नवीन मालकाचे नाव हाताने लिहा',
          })}
        </div>

        <div class="form-grid form-grid-2">
          ${renderSelectWithCustom({
            name: 'area',
            label: 'कामाचे ठिकाण / परिसर *',
            options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
            placeholder: 'नेमके ठिकाण हाताने लिहा (उदा. मरकळ, वाघोली)',
          })}
          ${renderSelectWithCustom({
            name: 'sector',
            label: 'कामाचे क्षेत्र *',
            options: SECTORS.map((s) => ({ value: s.name, label: s.name })),
            placeholder: 'कामाचे क्षेत्र हाताने लिहा',
          })}
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>कामाची तारीख *</label>
            <input name="workDate" type="date" value="${esc(todayDate())}" required />
          </div>
          <div class="field">
            <label>पेमेंटची अंतिम तारीख *</label>
            <input name="paymentDueDate" type="date" value="${esc(todayDate())}" required />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>काम सुरू होण्याची वेळ *</label>
            <input name="startTime" type="time" value="14:00" required />
          </div>
          <div class="field">
            <label>अपेक्षित समाप्ती वेळ *</label>
            <input name="endTime" type="time" value="23:00" required />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>प्रति कामगार निश्चित वेतन (₹) *</label>
            <input name="wagePerWorker" type="number" min="300" value="1000" required />
          </div>
          <div class="field">
            <label>ओव्हरटाइम दर प्रति तास (₹) *</label>
            <input name="overtimeRatePerHour" type="number" min="50" value="150" required />
          </div>
        </div>

        <div class="form-grid form-grid-2">
          <div class="field">
            <label>जेवण व विश्रांतीची व्यवस्था</label>
            <input name="mealBreak" value="जेवण + ३० मिनिटे विश्रांती" />
          </div>
          <div class="field">
            <label>पेमेंटची पद्धत</label>
            <input name="paymentMethod" value="UPI / बँक खाते / रोख पावती" />
          </div>
        </div>

        <div class="field">
          <label>कामासाठी कामगार निवडा (प्रत्येकाची स्वतंत्र संमती नोंदवली जाईल) *</label>
          <div style="display:flex;flex-wrap:wrap;gap:8px;">
            ${state.workers.map((w) => `
              <label style="display:inline-flex;align-items:center;gap:6px;background:#F9FAFB;border:1px solid var(--border);padding:6px 10px;border-radius:8px;font-size:0.84rem;font-weight:600;">
                <input type="checkbox" name="workerIds" value="${esc(w.id)}" />
                ${esc(w.name)} (${esc(w.area)})
              </label>
            `).join('')}
          </div>
        </div>

        <label class="check-row">
          <input type="checkbox" name="nightTransportRequired" />
          <span>${esc(t.agrNightConsent)}</span>
        </label>

        <button type="submit" class="btn btn-primary">${esc(t.agrSubmitBtn)}</button>
      </form>
    </div>

    <div class="card">
      <div class="card-title">
        <span>वेतन संरक्षण, हजेरी व करार व्यवस्थापन (${state.agreements.length})</span>
      </div>
      ${state.agreements.map((agr) => {
        const pay = calcTotalAgreementPay(agr);
        const isPaid = agr.paymentStatus.includes('पूर्ण');
        return `
          <div class="item-card" style="background:#fff;">
            <div class="item-head">
              <div>
                <strong>${esc(agr.title)}</strong>
                <div style="font-size:0.8rem;color:var(--muted);">${esc(agr.id)} • मालक: ${esc(agr.employerName)}</div>
              </div>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <span class="badge tier-primary">${esc(agr.status)}</span>
                <span class="badge ${isPaid ? 'badge-ok' : 'badge-warn'}">${esc(agr.paymentStatus)}</span>
              </div>
            </div>

            <div class="meta-row">
              <span>📍 ${esc(agr.area)}</span>
              <span>📅 ${esc(agr.workDate)} (${esc(agr.startTime)} ते ${esc(agr.endTime)})</span>
              <span>💵 प्रति कामगार ₹${agr.wagePerWorker}</span>
              <span>⏱️ ओव्हरटाइम: ${agr.overtimeHours} तास (₹${agr.overtimeRatePerHour}/तास)</span>
              <span><strong>एकूण देय: ₹${pay.total.toLocaleString('en-IN')}</strong></span>
              <span>📆 पेमेंट अंतिम तारीख: ${esc(agr.paymentDueDate)}</span>
            </div>

            <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0;">
              <button class="btn btn-sm btn-outline" data-view-contract="${esc(agr.id)}" type="button">📄 संपूर्ण करार प्रत (१७ मुद्दे)</button>
              <button class="btn btn-sm ${agr.employerConsent ? 'btn-green' : 'btn-outline'}" data-toggle-emp-consent="${esc(agr.id)}" type="button">
                मालक संमती ${agr.employerConsent ? '✓' : '(मंजूर करा)'}
              </button>
              <button class="btn btn-sm btn-outline" data-add-ot="${esc(agr.id)}" type="button">+१ तास ओव्हरटाइम</button>
              ${!isPaid ? `
                <button class="btn btn-sm btn-navy" data-mark-paid="${esc(agr.id)}" type="button">💳 पेमेंट नोंदवा</button>
                <button class="btn btn-sm btn-danger" data-escalate-agr="${esc(agr.id)}" type="button">⚠️ थकबाकी तक्रार</button>
              ` : `<span style="font-size:0.82rem;color:var(--green);font-weight:700;">पुरावा: ${esc(agr.paymentProof)}</span>`}
            </div>

            <div style="margin-top:8px;">
              <div style="font-size:0.82rem;font-weight:700;color:var(--navy);margin-bottom:4px;">प्रत्येक कामगाराचा स्वतंत्र करार व हजेरी नोंद:</div>
              ${agr.assignedWorkers.map((aw) => `
                <div class="worker-consent-row">
                  <div>
                    <strong>${esc(aw.name)}</strong> (${esc(aw.workerId)})
                    <span style="color:var(--muted);font-size:0.78rem;">
                      • सुरू: ${esc(aw.checkIn || 'प्रलंबित')} | समाप्ती: ${esc(aw.checkOut || 'प्रलंबित')}
                    </span>
                  </div>
                  <div style="display:flex;gap:6px;flex-wrap:wrap;">
                    <button class="btn btn-sm ${aw.consent ? 'btn-green' : 'btn-outline'}" data-worker-consent="${esc(agr.id)}::${esc(aw.workerId)}" type="button">
                      संमती ${aw.consent ? '✓' : 'द्या'}
                    </button>
                    <button class="btn btn-sm btn-outline" data-checkin="${esc(agr.id)}::${esc(aw.workerId)}" type="button">हजेरी सुरू</button>
                    <button class="btn btn-sm btn-outline" data-checkout="${esc(agr.id)}::${esc(aw.workerId)}" type="button">काम पूर्ण</button>
                  </div>
                </div>
              `).join('')}
            </div>
          </div>
        `;
      }).join('')}
    </div>
  `;
}

function renderSafety() {
  const t = getText(ui.lang);
  return `
    <div class="sos-banner">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
        <div>
          <h2 style="margin:0 0 6px;font-size:1.25rem;">${esc(t.safetyHeading)}</h2>
          <p style="margin:0;font-size:0.9rem;color:#FEE2E2;">${esc(t.safetyDesc)}</p>
        </div>
        <button class="btn" style="background:#fff;color:var(--red);font-weight:800;" id="safetySosBtn" type="button">${esc(t.safetySosBtn)}</button>
      </div>
    </div>

    ${renderHelplineStrip(t)}

    <div class="notice-box">
      <strong>कायदेशीर व गोपनीयता तत्त्व:</strong> रात्रीच्या कामासाठी लागू कायद्यानुसार लेखी संमती व सुरक्षित वाहतूक आवश्यक आहे. तक्रारीची गोपनीयता राखली जाते व तक्रारदाराला प्रतिशोधापासून संरक्षण मिळते.
    </div>

    <div class="card">
      <div class="card-title">
        <span>${esc(t.safetyLocTitle)}</span>
        <span class="badge badge-ok">सतत ट्रॅकिंग नाही</span>
      </div>
      <p style="font-size:0.86rem;color:var(--muted);margin:0 0 10px;">गरज भासल्यास फक्त तुमच्या एका क्लिकवर सध्याची Google Maps लिंक तयार करून विश्वासू व्यक्तीला WhatsApp वर पाठवता येईल.</p>
      <button class="btn btn-sm btn-whatsapp" id="safetyLocationBtn" type="button">${esc(t.safetyLocBtn)}</button>
      <div id="safetyLocationBox"></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-title"><span>${esc(t.safetyRideTitle)}</span></div>
        <form id="nightRideForm" class="form-grid">
          <div class="field">
            <label>महिला कामगाराचे नाव *</label>
            <input name="workerName" required placeholder="उदा. प्रियांका कुलकर्णी" />
          </div>
          <div class="field">
            <label>करार क्रमांक (असल्यास)</label>
            <input name="agreementId" placeholder="उदा. SSS/JOB/0001" />
          </div>
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>कामाचे ठिकाण (Pickup) *</label>
              <input name="pickupArea" required placeholder="उदा. आळंदी / बाणेर" />
            </div>
            <div class="field">
              <label>घराचा परिसर (Drop) *</label>
              <input name="dropArea" required placeholder="उदा. कोथरूड / भोसरी" />
            </div>
          </div>
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>वाहन क्रमांक *</label>
              <input name="vehicleNo" required placeholder="उदा. MH-12-PQ-4521" />
            </div>
            <div class="field">
              <label>चालकाचे नाव व पडताळणी *</label>
              <input name="driverName" required placeholder="चालकाचे पूर्ण नाव" />
            </div>
          </div>
          <div class="field">
            <label>विश्वासू व्यक्तीला प्रवास माहिती शेअर (संपर्क) *</label>
            <input name="trustedContact" required placeholder="नाव व नंबर" />
          </div>
          <label class="check-row">
            <input type="checkbox" name="writtenConsent" required />
            <span>रात्रीच्या कामासाठी व प्रवास नोंदीसाठी महिला कामगाराची स्पष्ट संमती घेतली आहे.</span>
          </label>
          <button type="submit" class="btn btn-navy">${esc(t.safetyRideBtn)}</button>
        </form>
      </div>

      <div class="card">
        <div class="card-title">
          <span>नियोजित व सक्रिय प्रवास नोंदी (${state.nightRides.length})</span>
          <button class="btn btn-sm btn-danger" id="poshReportBtn" type="button">${esc(t.safetyPoshBtn)}</button>
        </div>
        ${state.nightRides.map((r) => `
          <div class="item-card">
            <div class="item-head">
              <div>
                <strong>${esc(r.workerName)}</strong> <span style="font-size:0.78rem;color:var(--muted);">(${esc(r.id)})</span>
                <div style="font-size:0.83rem;">${esc(r.pickupArea)} → ${esc(r.dropArea)}</div>
              </div>
              <span class="badge ${r.status.includes('सुरक्षित घरी') ? 'badge-ok' : 'badge-warn'}">${esc(r.status)}</span>
            </div>
            <div class="meta-row">
              <span>🚕 वाहन: ${esc(r.vehicleNo)}</span>
              <span>👤 चालक: ${esc(r.driverName)}</span>
              <span>👪 विश्वासू संपर्क: ${esc(r.trustedContact)}</span>
            </div>
            ${!r.status.includes('सुरक्षित घरी') ? `
              <button class="btn btn-sm btn-green" data-ride-done="${esc(r.id)}" type="button">✓ सुरक्षित घरी पोहोचल्याची नोंद करा</button>
            ` : ''}
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderGrievance() {
  const t = getText(ui.lang);
  const pre = ui.prefillComplaint || {};
  const side = pre.filedBy || ui.complaintSide;
  const cats = side === 'मालक' ? COMPLAINT_TYPES_EMPLOYER : COMPLAINT_TYPES_WORKER;

  return `
    <div class="grid-2">
      <div class="card">
        <div class="card-title">
          <span>${esc(t.grievanceFormTitle)}</span>
          <span class="badge tier-primary">पुरावा व उत्तराचा अधिकार</span>
        </div>
        <form id="complaintForm" class="form-grid">
          <div class="form-grid form-grid-2">
            <div class="field">
              <label>तक्रार कोण करत आहे? *</label>
              <select name="filedBy" id="cmpFiledBySelect" required>
                <option value="कामगार" ${side === 'कामगार' ? 'selected' : ''}>कामगार</option>
                <option value="मालक" ${side === 'मालक' ? 'selected' : ''}>मालक / कंत्राटदार</option>
              </select>
            </div>
            <div class="field">
              <label>संबंधित करार क्रमांक</label>
              <input name="agreementId" value="${esc(pre.agreementId || '')}" placeholder="उदा. SSS/JOB/0001" />
            </div>
          </div>

          <div class="form-grid form-grid-2">
            <div class="field">
              <label>तक्रारदाराचे नाव *</label>
              <input name="complainantName" value="${esc(pre.complainantName || '')}" required placeholder="तुमचे नाव" />
            </div>
            <div class="field">
              <label>विरुद्ध पक्ष *</label>
              <input name="againstName" value="${esc(pre.againstName || '')}" required placeholder="ज्यांच्याविरोधात तक्रार आहे" />
            </div>
          </div>

          <div class="field">
            <label>तक्रारीचा प्रकार *</label>
            <select name="category" required>
              ${cats.map((ct) => `<option value="${esc(ct)}" ${pre.category === ct ? 'selected' : ''}>${esc(ct)}</option>`).join('')}
            </select>
          </div>

          <div class="form-grid form-grid-2">
            ${renderSelectWithCustom({
              name: 'area',
              label: t.grievanceAreaLbl,
              options: PILOT_AREAS.map((a) => ({ value: a, label: a })),
              selected: pre.area || '',
              placeholder: 'जिल्हा / तालुका / परिसर लिहा (उदा. नाशिक, कोल्हापूर)',
            })}
            <div class="field">
              <label>थकबाकी / वादातील रक्कम (₹) (असल्यास)</label>
              <input name="pendingAmount" type="number" min="0" value="${esc(pre.pendingAmount || 0)}" />
            </div>
          </div>

          <div class="field">
            <label>सविस्तर घटना व पुरावा वर्णन *</label>
            <textarea name="description" rows="3" required placeholder="नेमके काय घडले, तारीख, वेळ व पुरावे लिहा...">${esc(pre.description || '')}</textarea>
          </div>

          <div class="field">
            <label>पुराव्याचा तपशील व फोटो (ऐच्छिक — पेमेंट स्लिप / हजेरी फोटो)</label>
            <input name="evidenceNote" value="${esc(pre.evidenceNote || '')}" placeholder="उदा. UPI स्क्रीनशॉट क्रमांक, हजेरी फोटो, साक्षीदार नाव" />
            <div class="photo-upload-wrap" style="margin-top:8px;">
              ${ui.pendingComplaintPhoto
                ? `<img src="${esc(ui.pendingComplaintPhoto)}" alt="पुरावा प्रिव्ह्यू" class="photo-thumb-preview" id="cmpEvidencePreview" />`
                : ''}
              <label class="btn btn-sm btn-outline file-btn-label" for="cmpEvidencePhotoInput" id="cmpEvidencePickBtn">${esc(ui.pendingComplaintPhoto ? t.photoSelectedLabel : t.grievanceEvidencePhotoBtn)}</label>
              <input type="file" id="cmpEvidencePhotoInput" accept="image/*" style="display:none;" />
            </div>
          </div>

          <label class="check-row">
            <input type="checkbox" name="confidential" ${pre.confidential ? 'checked' : ''} />
            <span>तक्रारदाराची ओळख गोपनीय ठेवावी (महिला सुरक्षा / POSH / धमकी प्रकरणांसाठी).</span>
          </label>

          <button type="submit" class="btn btn-danger">${esc(t.grievanceSubmitBtn)}</button>
        </form>
      </div>

      <div class="card">
        <div class="card-title"><span>${esc(t.grievanceListTitle)} (${state.complaints.length})</span></div>
        ${state.complaints.map((c) => `
          <div class="item-card" style="background:#fff;">
            <div class="item-head">
              <div>
                <strong>${esc(c.id)} — ${esc(c.category)}</strong>
                <div style="font-size:0.8rem;color:var(--muted);">
                  तक्रारदार (${esc(c.filedBy)}): ${c.confidential ? 'गोपनीय ठेवण्यात आले' : esc(c.complainantName)} → विरुद्ध: ${esc(c.againstName)}${c.area ? ` • 📍 ${esc(c.area)}` : ''}
                </div>
              </div>
              <span class="badge ${c.status === 'निकाली / समेट' ? 'badge-ok' : 'badge-danger'}">${esc(c.status)}</span>
            </div>
            <p style="margin:6px 0;font-size:0.86rem;">${esc(c.description)}</p>
            ${c.evidenceNote ? `<div style="font-size:0.8rem;color:var(--muted);margin-bottom:4px;"><strong>📎 पुरावा संदर्भ:</strong> ${esc(c.evidenceNote)}</div>` : ''}
            ${c.evidencePhoto ? `<div style="margin:6px 0;"><img src="${esc(c.evidencePhoto)}" alt="पुरावा फोटो" style="max-width:120px;border-radius:8px;border:1px solid var(--border);" /></div>` : ''}
            ${c.pendingAmount > 0 ? `<div style="font-size:0.84rem;font-weight:700;color:var(--red);">थकबाकी दावा: ₹${Number(c.pendingAmount).toLocaleString('en-IN')}</div>` : ''}
            ${c.replyText ? `<div class="notice-box" style="margin-top:6px;"><strong>समोरच्या पक्षाचे उत्तर:</strong> ${esc(c.replyText)}</div>` : ''}
            ${c.adminNote ? `<div style="font-size:0.82rem;color:var(--navy);margin-top:4px;"><strong>प्रशासन नोंद:</strong> ${esc(c.adminNote)}</div>` : ''}
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
              <button class="btn btn-sm btn-outline" data-reply-cmp="${esc(c.id)}" type="button">${esc(t.grievanceReplyBtn)}</button>
              <button class="btn btn-sm btn-navy" data-draft-cmp="${esc(c.id)}" type="button">${esc(t.grievanceDraftBtn)}</button>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderAdmin() {
  const t = getText(ui.lang);
  const paidCount = state.agreements.filter((a) => a.paymentStatus.includes('पूर्ण')).length;
  const resolvedCount = state.complaints.filter((c) => c.status === 'निकाली / समेट').length;

  return `
    <div class="subtabs">
      <button class="subtab ${ui.adminSubtab === 'control' ? 'active' : ''}" data-admsub="control" type="button">${esc(t.adminControlSub)}</button>
      <button class="subtab ${ui.adminSubtab === 'legal' ? 'active' : ''}" data-admsub="legal" type="button">${esc(t.adminLegalSub)}</button>
      <button class="subtab ${ui.adminSubtab === 'rules' ? 'active' : ''}" data-admsub="rules" type="button">${esc(t.adminRulesSub)}</button>
      <button class="subtab ${ui.adminSubtab === 'govt' ? 'active' : ''}" data-admsub="govt" type="button">${esc(t.adminGovtSub)}</button>
    </div>

    ${ui.adminSubtab === 'control' && !ui.adminUnlocked ? `
      <div class="card admin-lock-box">
        <div class="card-title">
          <span>${esc(t.adminLockTitle)}</span>
          <span class="badge badge-warn">PIN</span>
        </div>
        <p style="font-size:0.86rem;color:var(--muted);margin:0 0 12px;">${esc(t.adminLockDesc)}</p>
        <form id="adminUnlockForm" class="form-grid">
          <div class="field">
            <label>Admin PIN</label>
            <input name="pin" id="adminPinInput" type="password" inputmode="numeric" maxlength="8" required placeholder="${esc(t.adminPinPlaceholder)}" autocomplete="off" />
          </div>
          <button class="btn btn-navy" type="submit">${esc(t.adminUnlockBtn)}</button>
        </form>
      </div>
    ` : ''}

    ${ui.adminSubtab === 'control' && ui.adminUnlocked ? `
      <div class="card">
        <div class="card-title">
          <span>प्रकल्पाच्या यशाचे मोजमाप (भाग २१ सामाजिक परिणाम निर्देशांक)</span>
          <button class="btn btn-sm btn-outline" id="adminLockBtn" type="button">${esc(t.adminLockBtn)}</button>
        </div>
        <div class="kpi-grid" style="margin-bottom:0;">
          <div class="kpi-card"><div class="kpi-num">${state.workers.length}</div><div class="kpi-label">नोंदणीकृत कामगार</div></div>
          <div class="kpi-card"><div class="kpi-num">${state.employers.filter((e) => e.tier !== 'primary').length}/${state.employers.length}</div><div class="kpi-label">पडताळलेले मालक</div></div>
          <div class="kpi-card"><div class="kpi-num">${paidCount}/${state.agreements.length}</div><div class="kpi-label">वेळेवर वेतन पूर्ण</div></div>
          <div class="kpi-card"><div class="kpi-num">${resolvedCount}/${state.complaints.length}</div><div class="kpi-label">तक्रार निवारण</div></div>
        </div>
      </div>

      ${(() => {
        const st = getSiteIntegrationStatus();
        return `
          <div class="card">
            <div class="card-title">
              <span>डेटा बॅकअप, CSV एक्सपोर्ट व WhatsApp सेटिंग्ज</span>
              <span class="badge tier-primary">v${esc(st.version)}</span>
            </div>
            <div class="status-grid">
              <div class="status-pill-card">
                <strong>WhatsApp बिझनेस लिंक</strong>
                ${st.whatsappConfigured
                  ? `<span style="color:var(--green);font-weight:700;">सक्रिय (${esc(st.whatsappDigits)})</span>`
                  : `<span style="color:var(--amber);font-weight:700;">सेट केलेले नाही (share mode)</span>`}
              </div>
              <div class="status-pill-card">
                <strong>SMS OTP सेवा (Supabase)</strong>
                ${st.supabaseConfigured
                  ? '<span style="color:var(--green);font-weight:700;">जोडलेली</span>'
                  : '<span style="color:var(--amber);font-weight:700;">डेमो वेब OTP सुरू</span>'}
              </div>
              <div class="status-pill-card">
                <strong>डेटा साठवण</strong>
                <span style="color:var(--navy);font-weight:700;">स्थानिक डिव्हाइस (localStorage)</span>
              </div>
              <div class="status-pill-card">
                <strong>WhatsApp क्लाउड बॉट (Render 24/7)</strong>
                ${st.agentConfigured
                  ? `<span id="botLiveStatusTxt" style="color:var(--green);font-weight:700;">जोडलेला ✓</span>
                     <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">
                       <button class="btn btn-sm btn-outline" type="button" id="checkBotHealthBtn">🔄 सर्व्हर तपासा</button>
                       <a class="btn btn-sm btn-outline" href="${esc(SITE_CONFIG.whatsappAgentUrl)}/admin" target="_blank" rel="noopener noreferrer">बॉट Admin ↗</a>
                     </div>`
                  : '<span style="color:var(--amber);font-weight:700;">सेट केलेले नाही</span>'}
              </div>
            </div>

            <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
              <button class="btn btn-sm btn-outline" type="button" data-export-csv="workers">⬇️ कामगार CSV</button>
              <button class="btn btn-sm btn-outline" type="button" data-export-csv="employers">⬇️ मालक CSV</button>
              <button class="btn btn-sm btn-outline" type="button" data-export-csv="agreements">⬇️ करार CSV</button>
              <button class="btn btn-sm btn-outline" type="button" data-export-csv="complaints">⬇️ तक्रारी CSV</button>
              <button class="btn btn-sm btn-outline" type="button" data-export-csv="nightRides">⬇️ प्रवास CSV</button>
              <button class="btn btn-sm btn-navy" type="button" id="exportBackupJsonBtn">💾 पूर्ण बॅकअप (JSON)</button>
              <label class="btn btn-sm btn-primary" style="cursor:pointer;">
                📂 बॅकअप रिस्टोअर (JSON)
                <input type="file" id="importBackupJsonInput" accept="application/json,.json" style="display:none;" />
              </label>
            </div>

            <form id="waSettingsForm" class="form-grid" style="border-top:1px solid var(--border);padding-top:12px;">
              <div class="form-grid form-grid-2">
                <div class="field">
                  <label>अधिकृत WhatsApp बिझनेस नंबर (चाचणीसाठी या डिव्हाइसवर सेव्ह करा)</label>
                  <input name="whatsappNumber" value="${esc(st.whatsappDigits)}" placeholder="उदा. 9198XXXXXXXX (रिकामा ठेवल्यास share mode)" />
                </div>
                <div style="display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap;">
                  <button class="btn btn-sm btn-whatsapp" type="submit">WhatsApp नंबर सेव्ह करा</button>
                  <button class="btn btn-sm btn-outline" type="button" id="testWaLinkBtn">लिंक तपासा ↗</button>
                </div>
              </div>
              <div style="font-size:0.76rem;color:var(--muted);">कायमस्वरूपी सर्व वापरकर्त्यांसाठी नंबर लावायला <code>js/config.js</code> मधील <code>whatsappNumber</code> अपडेट करून GitHub वर push करा.</div>
            </form>
          </div>
        `;
      })()}

      <div class="grid-2">
        <div class="card">
          <div class="card-title"><span>पडताळणी स्तर अद्ययावत करा</span></div>
          ${state.workers.map((w) => `
            <div class="worker-consent-row">
              <div><strong>${esc(w.name)}</strong> (${esc(w.id)}) ${tierBadge(w.tier)}</div>
              <select class="btn-sm" data-verify-worker="${esc(w.id)}" style="padding:4px 8px;border-radius:6px;border:1px solid #CBD5E1;">
                <option value="primary" ${w.tier === 'primary' ? 'selected' : ''}>प्राथमिक नोंदणी</option>
                <option value="verified" ${w.tier === 'verified' ? 'selected' : ''}>पडताळलेली नोंदणी</option>
                <option value="institutional" ${w.tier === 'institutional' ? 'selected' : ''}>संस्थात्मक नोंदणी</option>
              </select>
            </div>
          `).join('')}
          <hr style="border:none;border-top:1px solid var(--border);margin:12px 0;" />
          ${state.employers.map((e) => `
            <div class="worker-consent-row">
              <div><strong>${esc(e.orgName)}</strong> (${esc(e.id)}) ${tierBadge(e.tier)}</div>
              <select class="btn-sm" data-verify-emp="${esc(e.id)}" style="padding:4px 8px;border-radius:6px;border:1px solid #CBD5E1;">
                <option value="primary" ${e.tier === 'primary' ? 'selected' : ''}>प्राथमिक नोंदणी</option>
                <option value="verified" ${e.tier === 'verified' ? 'selected' : ''}>पडताळलेली नोंदणी</option>
                <option value="institutional" ${e.tier === 'institutional' ? 'selected' : ''}>संस्थात्मक नोंदणी</option>
              </select>
            </div>
          `).join('')}
        </div>

        <div class="card">
          <div class="card-title">
            <span>तक्रार निवारण व ऑडिट लॉग</span>
            <button class="btn btn-sm btn-outline" id="resetDemoBtn" type="button">डेमो डेटा रीसेट करा</button>
          </div>
          ${state.complaints.map((c) => `
            <div class="item-card">
              <div class="item-head">
                <strong>${esc(c.id)} — ${esc(c.status)}</strong>
                ${c.status !== 'निकाली / समेट' ? `<button class="btn btn-sm btn-green" data-resolve-cmp="${esc(c.id)}" type="button">कारणासह निकाली काढा</button>` : ''}
              </div>
              <div style="font-size:0.82rem;color:var(--muted);">${esc(c.category)}</div>
            </div>
          `).join('')}

          <h4 style="margin:14px 0 8px;color:var(--navy);">ऑडिट लॉग (प्रत्येक बदलाची नोंद)</h4>
          <div style="max-height:220px;overflow-y:auto;font-size:0.8rem;border:1px solid var(--border);border-radius:8px;padding:8px;background:#F8FAFC;">
            ${state.auditLog.map((l) => `<div style="margin-bottom:6px;border-bottom:1px dashed #E2E8F0;padding-bottom:4px;"><strong>${esc(l.time)}</strong> [${esc(l.actor)}]: ${esc(l.action)}</div>`).join('')}
          </div>
          <form id="adminChangePinForm" class="form-grid" style="border-top:1px solid var(--border);margin-top:12px;padding-top:10px;">
            <div class="form-grid form-grid-2">
              <div class="field">
                <label>${esc(t.adminChangePinTitle)} (४ ते ८ अंक)</label>
                <input name="newPin" type="password" inputmode="numeric" pattern="[0-9]{4,8}" maxlength="8" required placeholder="उदा. 4829" />
              </div>
              <div style="display:flex;align-items:flex-end;">
                <button class="btn btn-sm btn-navy" type="submit">${esc(t.adminChangePinBtn)}</button>
              </div>
            </div>
          </form>
        </div>
      </div>
    ` : ''}

    ${ui.adminSubtab === 'legal' ? `
      <div class="card">
        <div class="card-title"><span>प्रकल्प कायदेशीर व संस्थात्मक रचना (भाग १६, १७, २३)</span></div>
        <div class="grid-2">
          ${LEGAL_SETUP_CHECKLIST.map((item) => `
            <div class="item-card" style="margin:0;background:#fff;">
              <strong style="color:var(--navy);">${esc(item.step)}</strong>
              <p style="font-size:0.86rem;margin:6px 0 0;color:var(--muted);">${esc(item.detail)}</p>
            </div>
          `).join('')}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;">
          <a href="https://ipindia.gov.in/" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-navy">IP India ट्रेडमार्क शोध ↗</a>
          <a href="https://www.mca.gov.in/" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline">MCA (Section 8 कंपनी) ↗</a>
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>गोपनीयता धोरण आणि अटी (DPDP Act, 2023)</span>
          <button class="btn btn-sm btn-primary" id="copyPrivacyBtn" type="button">धोरण कॉपी करा</button>
        </div>
        <pre class="draft-pre">${esc(DPDP_PRIVACY_TEXT)}</pre>
      </div>
    ` : ''}

    ${ui.adminSubtab === 'rules' ? `
      <div class="card">
        <div class="subtabs">
          <button class="subtab ${ui.rulesSubtab === 'worker' ? 'active' : ''}" data-rulessub="worker" type="button">कामगारांचे १० नियम</button>
          <button class="subtab ${ui.rulesSubtab === 'employer' ? 'active' : ''}" data-rulessub="employer" type="button">मालकांचे १२ नियम</button>
          <button class="subtab ${ui.rulesSubtab === 'common' ? 'active' : ''}" data-rulessub="common" type="button">समान ८ नियम</button>
        </div>
        ${ui.rulesSubtab === 'worker' ? `<ol>${WORKER_RULES.map((r) => `<li style="margin-bottom:6px;">${esc(r)}</li>`).join('')}</ol>` : ''}
        ${ui.rulesSubtab === 'employer' ? `<ol>${EMPLOYER_RULES.map((r) => `<li style="margin-bottom:6px;">${esc(r)}</li>`).join('')}</ol>` : ''}
        ${ui.rulesSubtab === 'common' ? `<ol>${COMMON_RULES.map((r) => `<li style="margin-bottom:6px;">${esc(r)}</li>`).join('')}</ol>` : ''}
      </div>

      <div class="card">
        <div class="card-title"><span>कायदेशीर चौकट (तज्ज्ञ वकिलाकडून पडताळणीसाठी)</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>कायदा / संहिता</th><th>प्रकल्पातील उपयोग</th></tr></thead>
            <tbody>
              ${LEGAL_FRAMEWORKS.map((lf) => `<tr><td><strong>${esc(lf.law)}</strong></td><td>${esc(lf.use)}</td></tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    ` : ''}

    ${ui.adminSubtab === 'govt' ? `
      <div class="card">
        <div class="card-title"><span>सरकारी विभाग, आयोग व सामाजिक संस्था समन्वय</span></div>
        <div class="grid-2">
          ${GOVT_BODIES.map((g) => `
            <div class="item-card" style="margin:0;">
              <strong>${esc(g.name)}</strong>
              <p style="font-size:0.84rem;margin:4px 0;color:var(--muted);">${esc(g.role)}</p>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;">
                <span class="badge tier-primary">${esc(g.contact)}</span>
                <a href="${esc(g.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-outline">अधिकृत साइट ↗</a>
              </div>
            </div>
          `).join('')}
        </div>
      </div>

      <div class="card">
        <div class="card-title">
          <span>शासनासमोर सादर करावयाचा प्रस्ताव (भाग २२)</span>
          <button class="btn btn-sm btn-primary" id="copyProposalBtn" type="button">प्रस्ताव कॉपी करा</button>
        </div>
        <pre class="draft-pre">${esc(GOVT_PROPOSAL_TEXT)}</pre>
      </div>
    ` : ''}
  `;
}

function render() {
  applyChromeLanguage();
  if (ui.tab === 'home') rootEl.innerHTML = renderHome();
  else if (ui.tab === 'jobs') rootEl.innerHTML = renderJobs();
  else if (ui.tab === 'register') rootEl.innerHTML = renderRegister();
  else if (ui.tab === 'agreements') rootEl.innerHTML = renderAgreements();
  else if (ui.tab === 'safety') rootEl.innerHTML = renderSafety();
  else if (ui.tab === 'grievance') rootEl.innerHTML = renderGrievance();
  else if (ui.tab === 'admin') rootEl.innerHTML = renderAdmin();

  bindDynamicEvents();
}

/* ---------------- EVENTS ---------------- */

function bindDynamicEvents() {
  bindCustomSelects();

  rootEl.querySelectorAll('[data-goto]').forEach((el) => {
    el.addEventListener('click', () => {
      if (el.dataset.sub) ui.regSubtab = el.dataset.sub;
      if (el.dataset.admsub) ui.adminSubtab = el.dataset.admsub;
      switchTab(el.dataset.goto);
    });
  });

  document.getElementById('openPosterBtn')?.addEventListener('click', showPosterModal);
  document.getElementById('homeWaBtn')?.addEventListener('click', () => openWhatsAppOfficialOrInfo());
  document.getElementById('homeAreaFilter')?.addEventListener('change', (e) => {
    ui.areaFilter = e.target.value;
    render();
  });
  document.getElementById('homeSectorFilter')?.addEventListener('change', (e) => {
    ui.sectorFilter = e.target.value;
    render();
  });

  // Jobs marketplace filters (update list only so typing never loses focus)
  const bindJobListActions = () => {
    const listWrap = document.getElementById('jobsListWrap');
    const scope = listWrap || rootEl;
    scope.querySelectorAll('[data-goto]').forEach((el) => {
      if (listWrap) {
        el.addEventListener('click', () => {
          if (el.dataset.sub) ui.regSubtab = el.dataset.sub;
          if (el.dataset.admsub) ui.adminSubtab = el.dataset.admsub;
          switchTab(el.dataset.goto);
        });
      }
    });
    scope.querySelectorAll('[data-apply-job]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const jp = state.jobPosts.find((x) => x.id === btn.dataset.applyJob);
        if (!jp) return;
        if (state.workers.length === 0) {
          showToast('अर्ज करण्यासाठी आधी कामगार नोंदणी करा.', 'info');
          ui.regSubtab = 'worker';
          switchTab('register');
          return;
        }
        openModal(
          `रोजगार अर्ज — ${jp.id}`,
          `
            <p style="font-size:0.88rem;margin-top:0;"><strong>${esc(jp.title)}</strong> (${esc(jp.area)} • ${esc(jp.wage)})</p>
            <form id="applyJobPickerForm" class="form-grid">
              <div class="field">
                <label>कोणता नोंदणीकृत कामगार अर्ज करत आहे? *</label>
                <select name="workerId" required>
                  ${state.workers.map((w) => `<option value="${esc(w.id)}">${esc(w.name)} (${esc(w.id)} — ${esc(w.area)})</option>`).join('')}
                </select>
              </div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <button type="submit" class="btn btn-primary btn-sm">अर्ज नोंदवा ✓</button>
                <button type="button" class="btn btn-outline btn-sm" id="gotoRegFromApply">नवीन कामगार नोंदणी करा</button>
              </div>
            </form>
          `
        );
        document.getElementById('gotoRegFromApply')?.addEventListener('click', () => {
          closeModal();
          ui.regSubtab = 'worker';
          switchTab('register');
        });
        document.getElementById('applyJobPickerForm')?.addEventListener('submit', (e) => {
          e.preventDefault();
          const wid = String(new FormData(e.target).get('workerId') || '');
          const w = state.workers.find((x) => x.id === wid);
          if (!jp.applicants.includes(wid)) {
            jp.applicants.push(wid);
            appendAudit(state, 'रोजगार अर्ज', `${w ? w.name : wid} यांनी ${jp.id} साठी अर्ज केला.`);
            saveState(state);
            showToast(`${jp.title} साठी ${w ? w.name : wid} यांचा अर्ज नोंदवला गेला!`, 'ok');
          } else {
            showToast(`${w ? w.name : wid} यांनी आधीच या कामासाठी अर्ज केला आहे.`, 'info');
          }
          closeModal();
          render();
        });
      });
    });
    scope.querySelectorAll('[data-share-job]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const jp = state.jobPosts.find((x) => x.id === btn.dataset.shareJob);
        if (!jp) return;
        const msg = `💼 रोजगार संधी (श्रमसाथी सुरक्षा S.S.S.)\n${jp.title}\nमालक: ${jp.employerName}\nपरिसर: ${jp.area}\nक्षेत्र: ${jp.sector}\nवेळ: ${jp.workDate} (${jp.shiftTime})\nवेतन: ${jp.wage}\nअधिक माहिती: ${SITE_CONFIG.siteUrl}`;
        shareOnWhatsApp(msg);
      });
    });
    scope.querySelectorAll('[data-del-job]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const jp = state.jobPosts.find((x) => x.id === btn.dataset.delJob);
        if (!jp) return;
        openModal(
          `जाहिरात काढायची का? — ${jp.id}`,
          `
            <p><strong>${esc(jp.title)}</strong> (${esc(jp.id)}) ही रोजगार जाहिरात काढून टाकायची का?</p>
            <div style="display:flex;gap:8px;margin-top:12px;">
              <button type="button" class="btn btn-danger btn-sm" id="confirmDelJobBtn">होय, काढा</button>
              <button type="button" class="btn btn-outline btn-sm" id="cancelDelJobBtn">रद्द करा</button>
            </div>
          `
        );
        document.getElementById('cancelDelJobBtn')?.addEventListener('click', closeModal);
        document.getElementById('confirmDelJobBtn')?.addEventListener('click', () => {
          state.jobPosts = state.jobPosts.filter((x) => x.id !== jp.id);
          appendAudit(state, 'रोजगार जाहिरात हटवली', `${jp.id} (${jp.title}) काढली.`);
          saveState(state);
          closeModal();
          showToast('जाहिरात काढून टाकली.', 'ok');
          render();
        });
      });
    });
  };

  const refreshJobListOnly = () => {
    const wrap = document.getElementById('jobsListWrap');
    const heading = document.getElementById('jobsCountHeading');
    if (wrap) wrap.innerHTML = renderJobListItems();
    if (heading) heading.textContent = `उपलब्ध रोजगार संधी (${getFilteredJobs().length})`;
    bindJobListActions();
  };

  document.getElementById('jobSearchInput')?.addEventListener('input', (e) => {
    ui.jobSearch = e.target.value;
    refreshJobListOnly();
  });
  document.getElementById('jobAreaFilter')?.addEventListener('change', (e) => {
    ui.jobAreaFilter = e.target.value;
    refreshJobListOnly();
  });
  document.getElementById('jobSectorFilter')?.addEventListener('change', (e) => {
    ui.jobSectorFilter = e.target.value;
    refreshJobListOnly();
  });

  // Jobs marketplace
  document.getElementById('newJobPostForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const title = String(fd.get('title')).trim();
    if (title.length < 2) return showToast('कृपया कामाचे योग्य शीर्षक लिहा.', 'err');
    const { employerId, employerName } = resolveEmployerSelection(fd);
    const areaVal = readCustomSelectValue(fd, 'area');
    const sectorVal = readCustomSelectValue(fd, 'sector');
    const jp = {
      id: nextId('SSS-VAC', state.jobPosts, { sep: '-', start: 0, pad: 2 }),
      title,
      employerId,
      employerName,
      area: areaVal,
      sector: sectorVal,
      workDate: String(fd.get('workDate')).trim(),
      shiftTime: String(fd.get('shiftTime')).trim(),
      wage: String(fd.get('wage')).trim(),
      applicants: [],
      status: 'भरती सुरू',
    };
    state.jobPosts.unshift(jp);
    appendAudit(state, 'रोजगार जाहिरात', `${jp.id} (${jp.title}) प्रसिद्ध केली.`);
    saveState(state);
    showToast('कामाची जाहिरात यशस्वीरीत्या प्रसिद्ध झाली!', 'ok');
    render();
  });

  if (document.getElementById('jobsListWrap')) bindJobListActions();

  // Subtabs
  rootEl.querySelectorAll('[data-regsub]').forEach((el) => {
    el.addEventListener('click', () => {
      ui.regSubtab = el.dataset.regsub;
      render();
    });
  });
  rootEl.querySelectorAll('[data-admsub]').forEach((el) => {
    el.addEventListener('click', () => {
      ui.adminSubtab = el.dataset.admsub;
      render();
    });
  });
  rootEl.querySelectorAll('[data-rulessub]').forEach((el) => {
    el.addEventListener('click', () => {
      ui.rulesSubtab = el.dataset.rulessub;
      render();
    });
  });

  // Digital ID Card, Profile Edit/Delete & Contract Print
  const bindDirectoryActions = (scope = rootEl) => {
    scope.querySelectorAll('[data-view-id]').forEach((btn) => {
      btn.addEventListener('click', () => showWorkerIdCardModal(btn.dataset.viewId));
    });
    scope.querySelectorAll('[data-edit-worker]').forEach((btn) => {
      btn.addEventListener('click', () => showEditWorkerModal(btn.dataset.editWorker, false));
    });
    scope.querySelectorAll('[data-del-worker]').forEach((btn) => {
      btn.addEventListener('click', () => showDeleteMemberModal('worker', btn.dataset.delWorker));
    });
    scope.querySelectorAll('[data-edit-emp]').forEach((btn) => {
      btn.addEventListener('click', () => showEditEmployerModal(btn.dataset.editEmp));
    });
    scope.querySelectorAll('[data-del-emp]').forEach((btn) => {
      btn.addEventListener('click', () => showDeleteMemberModal('employer', btn.dataset.delEmp));
    });
  };
  bindDirectoryActions(rootEl);

  document.getElementById('dirSearchInput')?.addEventListener('input', (e) => {
    ui.dirSearch = e.target.value;
    const wrap = document.getElementById('dirListWrap');
    if (wrap) {
      wrap.innerHTML = renderDirectoryLists();
      bindDirectoryActions(wrap);
    }
  });

  rootEl.querySelectorAll('[data-view-contract]').forEach((btn) => {
    btn.addEventListener('click', () => showFullContractModal(btn.dataset.viewContract));
  });

  document.getElementById('wPhotoInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      ui.pendingWorkerPhoto = await resizeImageToDataUrl(file);
      const prev = document.getElementById('wPhotoPreview');
      if (prev) {
        if (prev.tagName === 'IMG') {
          prev.src = ui.pendingWorkerPhoto;
        } else {
          const img = document.createElement('img');
          img.src = ui.pendingWorkerPhoto;
          img.alt = 'फोटो प्रिव्ह्यू';
          img.className = 'photo-thumb-preview';
          img.id = 'wPhotoPreview';
          prev.replaceWith(img);
        }
      }
      const btn = document.getElementById('wPhotoPickBtn');
      if (btn) btn.textContent = getText(ui.lang).photoSelectedLabel;
      showToast('पासपोर्ट फोटो निवडला गेला!', 'ok');
    } catch {
      showToast('फोटो वाचता आला नाही. दुसरी इमेज निवडा.', 'err');
    }
  });

  document.getElementById('sendWorkerOtpBtn')?.addEventListener('click', () => {
    const mob = (document.getElementById('wMobile')?.value || '').trim();
    if (!/^\d{10}$/.test(mob)) return showToast('कृपया १० अंकी वैध मोबाईल नंबर टाका.', 'err');
    const code = String(Math.floor(1000 + Math.random() * 9000));
    ui.generatedWorkerOtp = code;
    const banner = document.getElementById('workerOtpBanner');
    if (banner) {
      banner.innerHTML = `
        <div class="otp-inline-banner">
          <div>
            <strong>मोबाईल ${esc(maskMobile(mob))} साठी पडताळणी कोड: <span style="font-size:1.1rem;letter-spacing:2px;">${esc(code)}</span></strong>
            <div style="font-size:0.76rem;">टीप: सध्या मोफत वेब अ‍ॅप असल्यामुळे SMS न पाठवता स्क्रीनवर कोड दिला आहे (लवकरच थेट SMS सेवा जोडली जाईल).</div>
          </div>
          <button type="button" class="btn btn-sm btn-green" id="autoFillWorkerOtpBtn">कोड भरा ✓</button>
        </div>
      `;
      document.getElementById('autoFillWorkerOtpBtn')?.addEventListener('click', () => {
        const inp = document.getElementById('wOtpInput');
        if (inp) inp.value = code;
      });
    }
    showToast(`तुमचा पडताळणी OTP कोड: ${code}`, 'ok');
  });

  document.getElementById('sendEmployerOtpBtn')?.addEventListener('click', () => {
    const mob = (document.getElementById('eMobile')?.value || '').trim();
    if (!/^\d{10}$/.test(mob)) return showToast('कृपया १० अंकी वैध मोबाईल नंबर टाका.', 'err');
    const code = String(Math.floor(1000 + Math.random() * 9000));
    ui.generatedEmployerOtp = code;
    const banner = document.getElementById('employerOtpBanner');
    if (banner) {
      banner.innerHTML = `
        <div class="otp-inline-banner">
          <div>
            <strong>मोबाईल ${esc(maskMobile(mob))} साठी पडताळणी कोड: <span style="font-size:1.1rem;letter-spacing:2px;">${esc(code)}</span></strong>
            <div style="font-size:0.76rem;">टीप: सध्या मोफत वेब अ‍ॅप असल्यामुळे स्क्रीनवर कोड दिला आहे.</div>
          </div>
          <button type="button" class="btn btn-sm btn-green" id="autoFillEmployerOtpBtn">कोड भरा ✓</button>
        </div>
      `;
      document.getElementById('autoFillEmployerOtpBtn')?.addEventListener('click', () => {
        const inp = document.getElementById('eOtpInput');
        if (inp) inp.value = code;
      });
    }
    showToast(`तुमचा पडताळणी OTP कोड: ${code}`, 'ok');
  });
  document.getElementById('openRulesFromWorker')?.addEventListener('click', showRulesAndPrivacyModal);

  document.getElementById('workerRegForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const name = String(fd.get('name')).trim();
    const mob = String(fd.get('mobile') || '').trim();
    if (name.length < 2) return showToast('कृपया पूर्ण नाव लिहा (किमान २ अक्षरे).', 'err');
    if (!/^\d{10}$/.test(mob)) return showToast('कृपया १० अंकी वैध मोबाईल नंबर टाका.', 'err');
    const enteredOtp = String(fd.get('otp')).trim();
    if (enteredOtp !== ui.generatedWorkerOtp && !(SITE_CONFIG.enableDemoOtp && enteredOtp === '1234')) {
      return showToast('कृपया "OTP पाठवा" दाबून मिळालेला ४ अंकी कोड टाका.', 'err');
    }
    const age = Number(fd.get('age'));
    if (age < 18) return showToast('नोंदणीसाठी किमान १८ वर्षे वय आवश्यक आहे.', 'err');

    const worker = {
      id: nextId('SSS-W', state.workers),
      name,
      mobile: maskMobile(mob),
      age,
      gender: String(fd.get('gender')),
      area: readCustomSelectValue(fd, 'area'),
      sector: readCustomSelectValue(fd, 'sector'),
      skill: String(fd.get('skill')).trim(),
      expectedWage: Number(fd.get('expectedWage')),
      wageUnit: String(fd.get('wageUnit') || 'दिवस'),
      availability: String(fd.get('availability') || 'लवचिक शिफ्ट').trim(),
      emergencyContact: maskMobileInText(fd.get('emergencyContact')),
      paymentPref: String(fd.get('paymentPref') || 'UPI / बँक खाते').trim(),
      photo: ui.pendingWorkerPhoto || '',
      tier: 'primary',
      rating: 5.0,
      createdAt: todayDate(),
    };
    state.workers.unshift(worker);
    ui.pendingWorkerPhoto = '';
    ui.generatedWorkerOtp = '';
    appendAudit(state, 'कामगार नोंदणी', `${worker.name} (${worker.id}) यांची मोफत नोंदणी पूर्ण.`);
    saveState(state);
    showToast(`${worker.name} यांची मोफत कामगार नोंदणी पूर्ण झाली! (${worker.id})`, 'ok');
    ui.regSubtab = 'directory';
    render();
    showWorkerIdCardModal(worker.id);
  });

  document.getElementById('employerRegForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const orgName = String(fd.get('orgName')).trim();
    const mob = String(fd.get('mobile') || '').trim();
    if (orgName.length < 2) return showToast('कृपया संस्थेचे / मालकाचे पूर्ण नाव लिहा.', 'err');
    if (!/^\d{10}$/.test(mob)) return showToast('कृपया १० अंकी वैध मोबाईल नंबर टाका.', 'err');
    const enteredOtp = String(fd.get('otp')).trim();
    if (enteredOtp !== ui.generatedEmployerOtp && !(SITE_CONFIG.enableDemoOtp && enteredOtp === '1234')) {
      return showToast('कृपया "OTP पाठवा" दाबून मिळालेला ४ अंकी कोड टाका.', 'err');
    }
    const emp = {
      id: nextId('SSS-E', state.employers, { sep: '-', start: 200 }),
      orgName,
      ownerName: String(fd.get('ownerName')).trim(),
      mobile: maskMobile(mob),
      area: readCustomSelectValue(fd, 'area'),
      sector: readCustomSelectValue(fd, 'sector'),
      regInfo: String(fd.get('regInfo') || 'वैयक्तिक व्यवसाय').trim(),
      paymentOfficer: String(fd.get('paymentOfficer')).trim(),
      grievanceOfficer: String(fd.get('grievanceOfficer')).trim(),
      nightTransport: Boolean(fd.get('nightTransport')),
      womenSafetyPromise: Boolean(fd.get('womenSafetyPromise')),
      tier: 'primary',
      rating: 5.0,
      createdAt: todayDate(),
    };
    state.employers.unshift(emp);
    ui.generatedEmployerOtp = '';
    appendAudit(state, 'मालक नोंदणी', `${emp.orgName} (${emp.id}) नोंदणीकृत.`);
    saveState(state);
    showToast(`${emp.orgName} नोंदणी पूर्ण झाली! (${emp.id})`, 'ok');
    ui.regSubtab = 'directory';
    render();
  });

  document.getElementById('newAgreementForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const selectedIds = fd.getAll('workerIds').map(String);
    if (selectedIds.length === 0) {
      return showToast('कृपया किमान एक कामगार निवडा.', 'err');
    }
    const { employerId, employerName } = resolveEmployerSelection(fd);
    const assignedWorkers = selectedIds.map((wid) => {
      const w = state.workers.find((x) => x.id === wid);
      return {
        workerId: wid,
        name: w ? w.name : wid,
        consent: false,
        checkIn: '',
        checkOut: '',
        nightConsent: Boolean(fd.get('nightTransportRequired')),
      };
    });

    const agrId = nextId('SSS/JOB', state.agreements, { sep: '/', start: 0, pad: 4 });
    const agr = {
      id: agrId,
      title: String(fd.get('title')).trim(),
      area: readCustomSelectValue(fd, 'area'),
      sector: readCustomSelectValue(fd, 'sector'),
      employerId,
      employerName,
      workDate: String(fd.get('workDate')),
      startTime: String(fd.get('startTime')),
      endTime: String(fd.get('endTime')),
      workerCount: assignedWorkers.length,
      wagePerWorker: Number(fd.get('wagePerWorker')),
      overtimeRatePerHour: Number(fd.get('overtimeRatePerHour')),
      overtimeHours: 0,
      paymentMethod: String(fd.get('paymentMethod') || 'UPI / बँक खाते').trim(),
      paymentDueDate: String(fd.get('paymentDueDate')),
      mealBreak: String(fd.get('mealBreak') || 'करारानुसार जेवण व विश्रांती').trim(),
      travelArrangement: Boolean(fd.get('nightTransportRequired')) ? 'रात्री सुरक्षित पिकअप-ड्रॉप' : 'नियमित प्रवास',
      safetyResponsibility: 'कार्यस्थळ सुरक्षितता व प्रथमोपचार मालकाची जबाबदारी',
      cancellationTerms: 'पूर्वसूचना अनिवार्य; मनमानी कपात नाही',
      nightTransportRequired: Boolean(fd.get('nightTransportRequired')),
      employerConsent: true,
      status: 'संमती प्रलंबित',
      paymentStatus: 'प्रलंबित',
      paymentProof: '',
      assignedWorkers,
      createdAt: todayDate(),
    };
    state.agreements.unshift(agr);
    appendAudit(state, 'डिजिटल करार', `${agr.id} (${agr.title}) तयार केला.`);
    saveState(state);
    showToast(`डिजिटल करार ${agr.id} तयार झाला! प्रत्येक कामगाराची संमती नोंदवा.`, 'ok');
    render();
  });

  rootEl.querySelectorAll('[data-toggle-emp-consent]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const agr = state.agreements.find((a) => a.id === btn.dataset.toggleEmpConsent);
      if (!agr) return;
      agr.employerConsent = !agr.employerConsent;
      appendAudit(state, 'करार संमती', `${agr.id} मालक संमती: ${agr.employerConsent ? 'होय' : 'नाही'}`);
      saveState(state);
      render();
    });
  });

  rootEl.querySelectorAll('[data-add-ot]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const agr = state.agreements.find((a) => a.id === btn.dataset.addOt);
      if (!agr) return;
      agr.overtimeHours = Number(agr.overtimeHours || 0) + 1;
      appendAudit(state, 'ओव्हरटाइम', `${agr.id} मध्ये १ तास ओव्हरटाइम जोडला.`);
      saveState(state);
      showToast(`${agr.id}: ओव्हरटाइम अद्ययावत (${agr.overtimeHours} तास).`, 'ok');
      render();
    });
  });

  rootEl.querySelectorAll('[data-worker-consent]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const [aid, wid] = btn.dataset.workerConsent.split('::');
      const agr = state.agreements.find((a) => a.id === aid);
      const aw = agr?.assignedWorkers.find((x) => x.workerId === wid);
      if (!aw) return;
      aw.consent = !aw.consent;
      if (agr.employerConsent && agr.assignedWorkers.every((x) => x.consent)) {
        agr.status = 'करार निश्चित';
      }
      saveState(state);
      render();
    });
  });

  rootEl.querySelectorAll('[data-checkin]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const [aid, wid] = btn.dataset.checkin.split('::');
      const agr = state.agreements.find((a) => a.id === aid);
      const aw = agr?.assignedWorkers.find((x) => x.workerId === wid);
      if (!aw) return;
      aw.checkIn = nowTimestamp().slice(11);
      agr.status = 'काम सुरू';
      saveState(state);
      showToast(`${aw.name} यांची हजेरी (${aw.checkIn}) नोंदवली.`, 'ok');
      render();
    });
  });

  rootEl.querySelectorAll('[data-checkout]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const [aid, wid] = btn.dataset.checkout.split('::');
      const agr = state.agreements.find((a) => a.id === aid);
      const aw = agr?.assignedWorkers.find((x) => x.workerId === wid);
      if (!aw) return;
      aw.checkOut = nowTimestamp().slice(11);
      if (agr.assignedWorkers.every((x) => x.checkOut)) {
        agr.status = 'काम पूर्ण';
      }
      saveState(state);
      showToast(`${aw.name} यांचे काम पूर्ण (${aw.checkOut}) नोंदवले.`, 'ok');
      render();
    });
  });

  rootEl.querySelectorAll('[data-mark-paid]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const agr = state.agreements.find((a) => a.id === btn.dataset.markPaid);
      if (!agr) return;
      const pay = calcTotalAgreementPay(agr);
      openModal(
        `पेमेंट पुरावा नोंदवा — ${agr.id}`,
        `
          <p>एकूण देय रक्कम: <strong>₹${pay.total.toLocaleString('en-IN')}</strong></p>
          <form id="payProofForm" class="form-grid">
            <div class="field">
              <label>पेमेंट माध्यम व संदर्भ क्रमांक *</label>
              <input name="proof" required placeholder="उदा. UPI Ref: 432198765432 किंवा बँक पावती" />
            </div>
            <button type="submit" class="btn btn-green">पेमेंट पूर्ण झाल्याची नोंद करा ✓</button>
          </form>
        `
      );
      document.getElementById('payProofForm')?.addEventListener('submit', (e) => {
        e.preventDefault();
        const proof = new FormData(e.target).get('proof');
        agr.paymentStatus = 'पूर्ण (Paid)';
        agr.paymentProof = String(proof).trim();
        agr.status = 'काम पूर्ण';
        appendAudit(state, 'वेतन नोंद', `${agr.id} साठी पेमेंट नोंदवले: ${agr.paymentProof}`);
        saveState(state);
        closeModal();
        showToast('पेमेंट पुरावा सुरक्षित नोंदवला गेला!', 'ok');
        render();
      });
    });
  });

  rootEl.querySelectorAll('[data-escalate-agr]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const agr = state.agreements.find((a) => a.id === btn.dataset.escalateAgr);
      if (!agr) return;
      const pay = calcTotalAgreementPay(agr);
      ui.complaintSide = 'कामगार';
      ui.prefillComplaint = {
        filedBy: 'कामगार',
        agreementId: agr.id,
        againstName: agr.employerName,
        category: COMPLAINT_TYPES_WORKER[0],
        pendingAmount: pay.total,
        description: `${agr.workDate} रोजी '${agr.title}' चे काम पूर्ण करूनही देय तारीख ${agr.paymentDueDate} उलटून गेली आहे, अद्याप वेतन मिळाले नाही.`,
      };
      switchTab('grievance');
    });
  });

  document.getElementById('safetySosBtn')?.addEventListener('click', triggerSosModal);
  document.getElementById('safetyLocationBtn')?.addEventListener('click', () => {
    requestOneTapSosLocation(document.getElementById('safetyLocationBox'));
  });
  document.getElementById('poshReportBtn')?.addEventListener('click', () => {
    ui.complaintSide = 'कामगार';
    ui.prefillComplaint = {
      filedBy: 'कामगार',
      category: COMPLAINT_TYPES_WORKER[3],
      confidential: true,
      description: 'कामाच्या ठिकाणी असुरक्षित वर्तन / छळ — POSH कायद्यानुसार गोपनीय तपासणीची विनंती.',
    };
    switchTab('grievance');
  });

  document.getElementById('nightRideForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const ride = {
      id: nextId('SSS-RIDE', state.nightRides, { sep: '-', start: 0, pad: 2 }),
      workerName: String(fd.get('workerName')).trim(),
      agreementId: String(fd.get('agreementId') || '-').trim(),
      pickupArea: String(fd.get('pickupArea')).trim(),
      dropArea: String(fd.get('dropArea')).trim(),
      vehicleNo: String(fd.get('vehicleNo')).trim(),
      driverName: String(fd.get('driverName')).trim(),
      trustedContact: maskMobileInText(fd.get('trustedContact')),
      writtenConsent: Boolean(fd.get('writtenConsent')),
      status: 'नियोजित (चालक पडताळलेला)',
      updatedAt: nowTimestamp(),
    };
    state.nightRides.unshift(ride);
    appendAudit(state, 'महिला सुरक्षा', `${ride.workerName} यांच्यासाठी सुरक्षित प्रवास (${ride.vehicleNo}) नोंदवला.`);
    saveState(state);
    showToast('सुरक्षित प्रवास नोंदवला गेला!', 'ok');
    render();
  });

  rootEl.querySelectorAll('[data-ride-done]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const r = state.nightRides.find((x) => x.id === btn.dataset.rideDone);
      if (!r) return;
      r.status = `सुरक्षित घरी पोहोचली ✓ (${nowTimestamp().slice(11)})`;
      appendAudit(state, 'महिला सुरक्षा', `${r.workerName} सुरक्षित घरी पोहोचल्याची नोंद.`);
      saveState(state);
      showToast('सुरक्षित पोहोचल्याची नोंद झाली!', 'ok');
      render();
    });
  });

  document.getElementById('cmpFiledBySelect')?.addEventListener('change', (e) => {
    ui.complaintSide = e.target.value;
    ui.prefillComplaint = null;
    render();
  });

  document.getElementById('cmpEvidencePhotoInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      ui.pendingComplaintPhoto = await resizeImageToDataUrl(file, 420, 420);
      const btn = document.getElementById('cmpEvidencePickBtn');
      if (btn) btn.textContent = getText(ui.lang).photoSelectedLabel;
      let prev = document.getElementById('cmpEvidencePreview');
      if (prev) {
        prev.src = ui.pendingComplaintPhoto;
      } else if (btn?.parentElement) {
        prev = document.createElement('img');
        prev.src = ui.pendingComplaintPhoto;
        prev.alt = 'पुरावा प्रिव्ह्यू';
        prev.className = 'photo-thumb-preview';
        prev.id = 'cmpEvidencePreview';
        btn.parentElement.prepend(prev);
      }
      showToast('पुराव्याचा फोटो जोडला गेला!', 'ok');
    } catch {
      showToast('फोटो वाचता आला नाही. दुसरी इमेज निवडा.', 'err');
    }
  });

  document.getElementById('complaintForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const cmp = {
      id: nextId('SSS-CMP', state.complaints, { sep: '-', start: 0, pad: 3 }),
      filedBy: String(fd.get('filedBy')),
      agreementId: String(fd.get('agreementId') || '').trim(),
      area: readCustomSelectValue(fd, 'area'),
      complainantName: String(fd.get('complainantName')).trim(),
      againstName: String(fd.get('againstName')).trim(),
      category: String(fd.get('category')),
      pendingAmount: Number(fd.get('pendingAmount') || 0),
      description: String(fd.get('description')).trim(),
      evidenceNote: String(fd.get('evidenceNote') || '').trim(),
      evidencePhoto: ui.pendingComplaintPhoto || '',
      confidential: Boolean(fd.get('confidential')),
      status: 'बाजू मांडण्याची प्रतीक्षा',
      replyText: '',
      adminNote: '',
      createdAt: todayDate(),
    };
    state.complaints.unshift(cmp);
    ui.prefillComplaint = null;
    ui.pendingComplaintPhoto = '';
    appendAudit(state, 'तक्रार निवारण', `${cmp.id} (${cmp.filedBy}) तक्रार नोंदवली.`);
    saveState(state);
    showToast(`तक्रार ${cmp.id} नोंदवली गेली. दोन्ही पक्षांना उत्तर देण्याची संधी मिळेल.`, 'ok');
    render();
  });

  rootEl.querySelectorAll('[data-reply-cmp]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const c = state.complaints.find((x) => x.id === btn.dataset.replyCmp);
      if (!c) return;
      openModal(
        `बाजू मांडा / उत्तर नोंदवा — ${c.id}`,
        `
          <form id="replyForm" class="form-grid">
            <div class="field">
              <label>तुमची बाजू / पुरावे लिहा *</label>
              <textarea name="replyText" rows="4" required placeholder="पेमेंट तपशील, हजेरी किंवा स्पष्टीकरण लिहा...">${esc(c.replyText || '')}</textarea>
            </div>
            <button type="submit" class="btn btn-navy">उत्तर नोंदवा</button>
          </form>
        `
      );
      document.getElementById('replyForm')?.addEventListener('submit', (e) => {
        e.preventDefault();
        c.replyText = String(new FormData(e.target).get('replyText')).trim();
        c.status = 'तपासणी सुरू';
        appendAudit(state, 'विवाद निवारण', `${c.id} वर समोरच्या पक्षाने उत्तर नोंदवले.`);
        saveState(state);
        closeModal();
        showToast('उत्तर नोंदवले गेले!', 'ok');
        render();
      });
    });
  });

  rootEl.querySelectorAll('[data-draft-cmp]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const c = state.complaints.find((x) => x.id === btn.dataset.draftCmp);
      if (!c) return;
      const linkedAgr = state.agreements.find((a) => a.id === c.agreementId);
      const stObj = STATES.find((s) => s.id === ui.selectedState) || STATES[0];
      const placeArea = c.area || linkedAgr?.area || '';
      const placeLine = placeArea ? `${placeArea} (${stObj.nameMr})` : stObj.nameMr;
      const draft = `प्रति,
मा. सहाय्यक कामगार आयुक्त / महाराष्ट्र कामगार विभाग
(तसेच संदर्भ: जिल्हा विधी सेवा प्राधिकरण, हेल्पलाइन १५१००)

विषय: थकीत वेतन / कामगार हक्क व सुरक्षा उल्लंघनाबाबत तक्रार अर्ज (संदर्भ: ${c.id})

महोदय,
मी, ${c.confidential ? '[गोपनीय अर्जदार - ओळख प्राधिकरणासमोर सादर केली जाईल]' : c.complainantName}, खालीलप्रमाणे विनंतीपूर्वक तक्रार सादर करत आहे:

१. विरुद्ध पक्ष (मालक / संस्था / संबंधित): ${c.againstName}
२. डिजिटल करार नोंदणी क्रमांक: ${c.agreementId || 'लागू नाही'}
३. तक्रारीचा प्रकार: ${c.category}
४. थकीत / वादातील रक्कम: ₹${Number(c.pendingAmount || 0).toLocaleString('en-IN')}
५. घटनेचा तपशील: ${c.description}${c.evidenceNote ? `\n६. पुरावा संदर्भ: ${c.evidenceNote}` : ''}

Code on Wages, 2019 व लागू कामगार कायद्यानुसार प्रत्यक्ष केलेल्या कामाचे वेतन वेळेवर मिळणे हा कामगाराचा कायदेशीर हक्क आहे. तरी कृपया या अर्जाची दखल घेऊन योग्य ती समेट व कायदेशीर कारवाई करावी, ही विनंती.

दिनांक: ${todayDate()}
ठिकाण: ${placeLine} (${BRAND.mrTitle} - ${BRAND.enTitle} डिजिटल तक्रार मसुदा)`;

      openModal(
        `कायदेशीर तक्रार मसुदा — ${c.id}`,
        `
          <pre class="draft-pre">${esc(draft)}</pre>
          <div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;">
            <button class="btn btn-primary btn-sm" id="copyLegalDraftBtn" type="button">📋 मसुदा कॉपी करा</button>
            <button class="btn btn-whatsapp btn-sm" id="shareLegalDraftWaBtn" type="button">📲 WhatsApp वर शेअर</button>
            <button class="btn btn-navy btn-sm" id="downloadLegalDraftBtn" type="button">⬇️ डाउनलोड (.txt)</button>
            <button class="btn btn-outline btn-sm" id="printLegalDraftBtn" type="button">🖨️ प्रिंट</button>
            <a class="btn btn-outline btn-sm" href="https://labour.maharashtra.gov.in/" target="_blank" rel="noopener noreferrer">कामगार विभाग पोर्टल ↗</a>
          </div>
        `
      );
      document.getElementById('copyLegalDraftBtn')?.addEventListener('click', () => copyText(draft));
      document.getElementById('shareLegalDraftWaBtn')?.addEventListener('click', () => shareOnWhatsApp(draft));
      document.getElementById('downloadLegalDraftBtn')?.addEventListener('click', () => {
        downloadTextFile(`${c.id}-Legal-Draft.txt`, draft);
        showToast('तक्रार मसुदा डाउनलोड झाला!', 'ok');
      });
      document.getElementById('printLegalDraftBtn')?.addEventListener('click', () => window.print());
    });
  });

  rootEl.querySelectorAll('[data-verify-worker]').forEach((sel) => {
    sel.addEventListener('change', () => {
      const w = state.workers.find((x) => x.id === sel.dataset.verifyWorker);
      if (!w) return;
      w.tier = sel.value;
      appendAudit(state, 'प्रशासक (Admin)', `${w.name} (${w.id}) पडताळणी स्तर '${VERIFICATION_TIERS[w.tier].label}' केला.`);
      saveState(state);
      showToast('पडताळणी स्तर अद्ययावत केला.', 'ok');
      render();
    });
  });

  rootEl.querySelectorAll('[data-verify-emp]').forEach((sel) => {
    sel.addEventListener('change', () => {
      const emp = state.employers.find((x) => x.id === sel.dataset.verifyEmp);
      if (!emp) return;
      emp.tier = sel.value;
      appendAudit(state, 'प्रशासक (Admin)', `${emp.orgName} (${emp.id}) पडताळणी स्तर '${VERIFICATION_TIERS[emp.tier].label}' केला.`);
      saveState(state);
      showToast('संस्था पडताळणी स्तर अद्ययावत केला.', 'ok');
      render();
    });
  });

  rootEl.querySelectorAll('[data-resolve-cmp]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const c = state.complaints.find((x) => x.id === btn.dataset.resolveCmp);
      if (!c) return;
      openModal(
        `तक्रार बंद करण्यापूर्वी कारण नोंदवा — ${c.id}`,
        `
          <form id="resolveCmpForm" class="form-grid">
            <div class="field">
              <label>निकाली / समेट निर्णय कारण (ऑडिटसाठी अनिवार्य) *</label>
              <textarea name="adminNote" rows="3" required placeholder="उदा. संस्थेने थकीत वेतन UPI ने अदा केले व दोन्ही पक्षांनी समेट मान्य केला."></textarea>
            </div>
            <button type="submit" class="btn btn-green">तक्रार निकाली काढा ✓</button>
          </form>
        `
      );
      document.getElementById('resolveCmpForm')?.addEventListener('submit', (e) => {
        e.preventDefault();
        c.adminNote = String(new FormData(e.target).get('adminNote')).trim();
        c.status = 'निकाली / समेट';
        appendAudit(state, 'प्रशासक (Admin)', `${c.id} निकाली काढली: ${c.adminNote}`);
        saveState(state);
        closeModal();
        showToast(`${c.id} कारणासह निकाली काढली.`, 'ok');
        render();
      });
    });
  });

  rootEl.querySelectorAll('[data-export-csv]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const kind = btn.dataset.exportCsv;
      let csv = '';
      if (kind === 'workers') {
        csv = toCsv(
          ['ID', 'Name', 'Mobile', 'Age', 'Gender', 'Area', 'Sector', 'Skill', 'ExpectedWage', 'WageUnit', 'Tier', 'Rating', 'EmergencyContact', 'CreatedAt'],
          state.workers.map((w) => [w.id, w.name, w.mobile, w.age, w.gender, w.area, w.sector, w.skill, w.expectedWage, w.wageUnit || 'दिवस', w.tier, w.rating, w.emergencyContact, w.createdAt || ''])
        );
      } else if (kind === 'employers') {
        csv = toCsv(
          ['ID', 'OrgName', 'OwnerName', 'Mobile', 'Area', 'Sector', 'RegInfo', 'PaymentOfficer', 'GrievanceOfficer', 'NightTransport', 'Tier', 'Rating', 'CreatedAt'],
          state.employers.map((e) => [e.id, e.orgName, e.ownerName, e.mobile, e.area, e.sector, e.regInfo || '', e.paymentOfficer || '', e.grievanceOfficer || '', e.nightTransport ? 'होय' : 'नाही', e.tier, e.rating, e.createdAt || ''])
        );
      } else if (kind === 'agreements') {
        csv = toCsv(
          ['ID', 'Title', 'Employer', 'Area', 'Sector', 'WorkDate', 'StartTime', 'EndTime', 'Workers', 'WagePerWorker', 'OvertimeHrs', 'OvertimeRate', 'TotalPay', 'PaymentStatus', 'PaymentProof', 'Status'],
          state.agreements.map((a) => [a.id, a.title, a.employerName, a.area, a.sector, a.workDate, a.startTime, a.endTime, a.workerCount, a.wagePerWorker, a.overtimeHours, a.overtimeRatePerHour, calcTotalAgreementPay(a).total, a.paymentStatus, a.paymentProof || '', a.status])
        );
      } else if (kind === 'complaints') {
        csv = toCsv(
          ['ID', 'FiledBy', 'Complainant', 'Against', 'AgreementID', 'Category', 'PendingAmount', 'Confidential', 'Status', 'EvidenceNote', 'Description', 'Reply', 'AdminNote', 'CreatedAt'],
          state.complaints.map((c) => [c.id, c.filedBy, c.confidential ? '[Confidential]' : c.complainantName, c.againstName, c.agreementId || '', c.category, c.pendingAmount || 0, c.confidential ? 'होय' : 'नाही', c.status, c.evidenceNote || '', c.description, c.replyText || '', c.adminNote || '', c.createdAt || ''])
        );
      } else if (kind === 'nightRides') {
        csv = toCsv(
          ['ID', 'WorkerName', 'AgreementID', 'Pickup', 'Drop', 'VehicleNo', 'DriverName', 'TrustedContact', 'WrittenConsent', 'Status', 'UpdatedAt'],
          state.nightRides.map((r) => [r.id, r.workerName, r.agreementId || '', r.pickupArea, r.dropArea, r.vehicleNo, r.driverName, r.trustedContact, r.writtenConsent ? 'होय' : 'नाही', r.status, r.updatedAt || ''])
        );
      }
      if (!csv) return;
      downloadTextFile(`sss-${kind}-${todayDate()}.csv`, csv, 'text/csv;charset=utf-8');
      showToast(`sss-${kind}-${todayDate()}.csv डाउनलोड झाली!`, 'ok');
    });
  });

  document.getElementById('exportBackupJsonBtn')?.addEventListener('click', () => {
    downloadTextFile(`shramsaathi-backup-${todayDate()}.json`, exportStateJson(state), 'application/json;charset=utf-8');
    appendAudit(state, 'डेटा बॅकअप', 'पूर्ण JSON बॅकअप डाउनलोड केला.');
    saveState(state);
    showToast('पूर्ण JSON बॅकअप डाउनलोड झाला!', 'ok');
  });

  document.getElementById('importBackupJsonInput')?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const restored = validateAndImportStateJson(text);
      openModal(
        'बॅकअप रिस्टोअर करायचा का?',
        `
          <p>फाइलमधील डेटा सध्याच्या ब्राउझर डेटाला बदलेल:</p>
          <ul style="font-size:0.86rem;">
            <li>कामगार: <strong>${restored.workers.length}</strong></li>
            <li>मालक: <strong>${restored.employers.length}</strong></li>
            <li>करार: <strong>${restored.agreements.length}</strong></li>
            <li>तक्रारी: <strong>${restored.complaints.length}</strong></li>
          </ul>
          <div style="display:flex;gap:8px;margin-top:12px;">
            <button class="btn btn-green btn-sm" id="confirmImportBtn" type="button">होय, रिस्टोअर करा</button>
            <button class="btn btn-outline btn-sm" id="cancelImportBtn" type="button">रद्द करा</button>
          </div>
        `
      );
      document.getElementById('cancelImportBtn')?.addEventListener('click', closeModal);
      document.getElementById('confirmImportBtn')?.addEventListener('click', () => {
        state = restored;
        appendAudit(state, 'डेटा रिस्टोअर', `JSON बॅकअप (${file.name}) रिस्टोअर केला.`);
        saveState(state);
        closeModal();
        showToast('बॅकअप यशस्वीरीत्या रिस्टोअर झाला!', 'ok');
        render();
      });
    } catch (err) {
      showToast(err?.message || 'बॅकअप फाइल वाचता आली नाही.', 'err');
    } finally {
      e.target.value = '';
    }
  });

  document.getElementById('waSettingsForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const raw = String(new FormData(e.target).get('whatsappNumber') || '').trim();
    const saved = setLocalWhatsAppNumber(raw);
    if (saved === null) {
      return showToast('कृपया १० ते १५ अंकी वैध WhatsApp नंबर टाका (उदा. 9198XXXXXXXX).', 'err');
    }
    appendAudit(state, 'साइट सेटिंग', saved ? `WhatsApp नंबर स्थानिक चाचणीसाठी सेट केला (${saved}).` : 'स्थानिक WhatsApp नंबर काढला.');
    saveState(state);
    showToast(saved ? `WhatsApp नंबर सेव्ह झाला: ${saved}` : 'WhatsApp नंबर काढला (share mode सुरू).', 'ok');
    render();
  });

  document.getElementById('testWaLinkBtn')?.addEventListener('click', () => openWhatsAppOfficialOrInfo());

  document.getElementById('checkBotHealthBtn')?.addEventListener('click', async () => {
    const statusEl = document.getElementById('botLiveStatusTxt');
    const url = `${SITE_CONFIG.whatsappAgentUrl}/health`;
    if (statusEl) statusEl.textContent = 'तपासत आहे...';
    try {
      const resp = await fetch(url, { cache: 'no-store' });
      const data = await resp.json();
      if (data && data.ok) {
        const msg = `लाईव्ह ✓ (Token: ${data.token_configured ? '✓' : '✗'}, Signature: ${data.signature_enforced ? '✓' : '✗'}, Alert: ${data.alert_phone_configured ? '✓' : '✗'})`;
        if (statusEl) statusEl.textContent = msg;
        showToast('Render WhatsApp सर्व्हर लाईव्ह आहे!', 'ok');
      } else {
        if (statusEl) statusEl.textContent = 'प्रतिसाद अपूर्ण';
        showToast('सर्व्हर तपासणी पूर्ण झाली नाही.', 'err');
      }
    } catch {
      if (statusEl) statusEl.textContent = 'स्लीप मोड / संपर्क त्रुटी (पुन्हा दाबा)';
      showToast('Render सर्व्हर जागा होत आहे किंवा संपर्क होऊ शकला नाही.', 'err');
    }
  });

  document.getElementById('resetDemoBtn')?.addEventListener('click', () => {
    openModal(
      'डेमो डेटा रीसेट करायचा का?',
      `
        <p>यामुळे या ब्राउझरमध्ये जोडलेल्या सर्व नोंदी पुसून मूळ नमुना डेटा परत येईल. आधी <strong>पूर्ण बॅकअप (JSON)</strong> घेणे योग्य ठरेल.</p>
        <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap;">
          <button type="button" class="btn btn-danger btn-sm" id="confirmResetDemoBtn">होय, रीसेट करा</button>
          <button type="button" class="btn btn-outline btn-sm" id="cancelResetDemoBtn">रद्द करा</button>
        </div>
      `
    );
    document.getElementById('cancelResetDemoBtn')?.addEventListener('click', closeModal);
    document.getElementById('confirmResetDemoBtn')?.addEventListener('click', () => {
      state = resetState();
      closeModal();
      showToast('पायलट डेमो डेटा मूळ स्थितीत रीसेट केला.', 'ok');
      render();
    });
  });

  document.getElementById('adminUnlockForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const entered = String(new FormData(e.target).get('pin') || '').trim();
    if (entered === getAdminPin()) {
      ui.adminUnlocked = true;
      sessionStorage.setItem('sss_admin_unlocked', '1');
      showToast('प्रशासन पॅनेल अनलॉक झाले!', 'ok');
      render();
    } else {
      showToast('चुकीचा Admin PIN. कृपया तपासा.', 'err');
    }
  });

  document.getElementById('adminLockBtn')?.addEventListener('click', () => {
    ui.adminUnlocked = false;
    sessionStorage.removeItem('sss_admin_unlocked');
    showToast('प्रशासन पॅनेल लॉक केले.', 'ok');
    render();
  });

  document.getElementById('adminChangePinForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const newPin = String(new FormData(e.target).get('newPin') || '').trim();
    if (setAdminPin(newPin)) {
      appendAudit(state, 'प्रशासक (Admin)', 'प्रशासक PIN बदलला.');
      saveState(state);
      showToast('नवीन प्रशासक PIN सुरक्षित सेव्ह झाला!', 'ok');
      e.target.reset();
    } else {
      showToast('कृपया फक्त ४ ते ८ अंकी PIN टाका.', 'err');
    }
  });

  document.getElementById('copyProposalBtn')?.addEventListener('click', () => copyText(GOVT_PROPOSAL_TEXT));
  document.getElementById('copyPrivacyBtn')?.addEventListener('click', () => copyText(DPDP_PRIVACY_TEXT));
}

/* ---------------- INIT ---------------- */

document.querySelectorAll('.nav-btn, .mnav-btn').forEach((btn) => {
  btn.addEventListener('click', () => switchTab(btn.dataset.tab));
});
const brandBtn = document.getElementById('brandHomeBtn');
brandBtn?.addEventListener('click', () => switchTab('home'));
brandBtn?.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') {
    e.preventDefault();
    switchTab('home');
  }
});
document.getElementById('topSosBtn')?.addEventListener('click', triggerSosModal);
document.getElementById('assistantBtn')?.addEventListener('click', showAssistantModal);
document.getElementById('modalCloseBtn')?.addEventListener('click', closeModal);
modalEl?.addEventListener('click', (e) => {
  if (e.target === modalEl) closeModal();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && modalEl && !modalEl.classList.contains('hidden')) {
    closeModal();
  }
});

// PWA install prompt support
const installBtn = document.getElementById('installPwaBtn');
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  installBtn?.classList.remove('hidden');
});
installBtn?.addEventListener('click', async () => {
  if (!deferredInstallPrompt) return;
  deferredInstallPrompt.prompt();
  await deferredInstallPrompt.userChoice.catch(() => {});
  deferredInstallPrompt = null;
  installBtn.classList.add('hidden');
});
window.addEventListener('appinstalled', () => {
  deferredInstallPrompt = null;
  installBtn?.classList.add('hidden');
  showToast('श्रमसाथी सुरक्षा अ‍ॅप इन्स्टॉल झाले!', 'ok');
});

document.getElementById('stateSelector')?.addEventListener('change', (e) => {
  const newStateId = e.target.value;
  ui.selectedState = newStateId;
  const stObj = STATES.find((s) => s.id === newStateId);
  if (stObj) {
    ui.lang = stObj.defaultLang;
    localStorage.setItem('sss_pref_state', newStateId);
    localStorage.setItem('sss_pref_lang', ui.lang);
    showToast(getText(ui.lang).stateChangedMsg, 'ok');
  }
  render();
});

document.getElementById('langSelector')?.addEventListener('change', (e) => {
  ui.lang = e.target.value;
  localStorage.setItem('sss_pref_lang', ui.lang);
  render();
});

if ('serviceWorker' in navigator) {
  let refreshing = false;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (refreshing) return;
    refreshing = true;
    window.location.reload();
  });
  navigator.serviceWorker.register('./sw.js?v=3.4.1').then((reg) => {
    reg.update().catch(() => {});
  }).catch(() => {});
}

render();

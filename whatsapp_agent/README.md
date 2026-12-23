# श्रमसाथी सुरक्षा (S.S.S.) — WhatsApp Cloud API बोट

**AI खर्चाशिवाय (₹0)** चालणारा पूर्णपणे मोफत, मेन्यू-आधारित Python 3.11+ WhatsApp बोट. कोणत्याही बाह्य पॅकेजशिवाय (`Flask`/`Pillow` शिवायही) थेट Python मानक लायब्ररीवर चालतो!

## वैशिष्ट्ये
- **शून्य खर्च**: मेन्यू, बटणे, मोफत मदत कॉल स्लॉट बुकिंग (आज / उद्या निवड), आणि तिकीट PNG इमेज जनरेशन साठी कोणतेही AI API शुल्क नाही.
- **पूर्ण त्रिभाषिक (मराठी / हिन्दी / English)**: सर्व ९ मेन्यू पर्याय, सर्व फॉर्म प्रश्न, कॉल बुकिंग, तक्रारी आणि भाषा बदलण्याची सोय (हिन्दी/English मधून पुन्हा मराठीमध्ये परत येण्यासह).
- **सुरक्षा व विश्वासार्हता**:
  - `X-Hub-Signature-256` HMAC पडताळणी (`APP_ENV=production` किंवा `REQUIRE_SIGNATURE=1` असल्यास Secret शिवाय `403` fail-closed!).
  - Thread-safe atomic file writes (`leads.jsonl`, `handovers.jsonl`, `bookings.json`, `chats.json`, `sessions.json`, `seen_ids.json`, `media_cache.json`).
  - `Content-Length` मर्यादा, डुप्लिकेट/जुने (>५ मिनिटे) मेसेज फिल्टर, rate-limit, `.env` वर `0600` परवानगी.
  - २५-दिवसांचा Meta `media_id` TTL कॅश व expire झाल्यावर आपोआप re-upload.
  - Delivery status error logging (`failed`, उदा. `131030`/`131047`).
- **महिला सुरक्षा व मानवी हँडओव्हर**:
  - SOS, POSH छळ, थकीत पगार वाद व **WhatsApp Location Pin** (`maps_url` सह!) थेट `data/handovers.jsonl` मध्ये नोंदवले जातात.
  - तक्रार फ्लोमध्ये पुरावा फोटो/PDF (`image`/`document`) स्वीकारून `media_id` जतन केला जातो.
  - `HANDOVER_ALERT_PHONE` भरल्यास तात्काळ WhatsApp अलर्ट जातो.
- **स्थानिक Admin डॅशबोर्ड (`/admin`)**:
  - `http://127.0.0.1:8000/admin` (किंवा दूरस्थ होस्टिंगवर `Authorization: Bearer <ADMIN_TOKEN>` सह) वर Handovers `resolved` करणे, कॉल बुकिंग `completed`/`cancelled` करणे, Leads पाहणे व **CSV डाउनलोड** करता येते.

## १. ऑफलाइन टेस्ट व टर्मिनल चॅट
```bash
cd whatsapp_agent
python3 tests/test_flows.py   # सर्व स्वयंचलित टेस्ट चालवा
python3 app.py chat           # टर्मिनलवर थेट चॅट करून पहा
```

## २. स्थानिक सर्व्हर व डॅशबोर्ड
```bash
python3 app.py serve
```
- **Health**: `http://127.0.0.1:8000/health`
- **सुरक्षित `.env` सेटअप (फक्त localhost)**: `http://127.0.0.1:8000/local-setup`
- **Admin डॅशबोर्ड व CSV (फक्त localhost / `ADMIN_TOKEN`)**: `http://127.0.0.1:8000/admin`

## ३. २४/७ कायमस्वरूपी होस्टिंग (No more changing `trycloudflare.com` URLs!)
- **Render.com**: `render.yaml` तयार आहे (Blueprints → GitHub repo निवडा → `.env` मधील Secrets भरा). *टीप: मोफत Render टियरवर `data/` फाइल्स restart वर रीसेट होऊ शकतात; कायमस्वरूपी नोंदींसाठी Persistent Disk किंवा VPS वापरा.*
- **Docker**: `docker build -t sss-whatsapp whatsapp_agent && docker run -p 8000:8000 --env-file whatsapp_agent/.env -v $(pwd)/data:/app/data sss-whatsapp`
- **VPS (systemd + Caddy Auto-HTTPS)**: `deploy/sss-whatsapp.service` आणि `deploy/Caddyfile.example` पहा.

## ४. Go-Live तपासणी यादी (Checklist)
- [ ] System User Permanent Token (expiry Never)
- [ ] `WHATSAPP_APP_SECRET` `.env` मध्ये भरलेले + `REQUIRE_SIGNATURE=1`
- [ ] `HANDOVER_ALERT_PHONE` (SOS/तक्रार अलर्ट नंबर) भरलेले
- [ ] Fixed HTTPS URL + `/webhook` Verified + `messages` Subscribed
- [ ] App WABA ला लिंक केलेले (`subscribed_apps`)
- [ ] स्वतःचा बिझनेस नंबर Add & Verify केलेला + Display Name मंजूर
- [ ] मराठी, हिन्दी व English मध्ये एंड-टू-एंड चॅट टेस्ट पूर्ण
- [ ] `data/` फोल्डरचा नियमित बॅकअप / CSV एक्सपोर्ट सुरू

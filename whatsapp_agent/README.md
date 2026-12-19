# श्रमसाथी सुरक्षा (S.S.S.) — WhatsApp Cloud API बोट

**AI खर्चाशिवाय (₹0)** चालणारा पूर्णपणे मोफत, मेन्यू-आधारित Python 3.11+ WhatsApp बोट. कोणत्याही बाह्य पॅकेजशिवाय (`Flask`/`Pillow` शिवायही) थेट Python मानक लायब्ररीवर चालतो!

## वैशिष्ट्ये
- **शून्य खर्च**: मेन्यू, बटणे, मोफत मदत कॉल स्लॉट बुकिंग, आणि तिकीट PNG इमेज जनरेशन साठी कोणतेही AI API शुल्क नाही. २४ तासांच्या ग्राहक विंडोमध्ये Meta Cloud API उत्तरेही मोफत असतात.
- **सुरक्षा व नियम**: `X-Hub-Signature-256` HMAC पडताळणी, डुप्लिकेट/जुने (>५ मिनिटे) मेसेज फिल्टर, प्रति वापरकर्ता रेट-लिमिट, ६० मेसेजनंतर हिस्ट्री रीसेट, आणि WhatsApp यादी/बटण अक्षर मर्यादा तपासणी.
- **तिन्ही भाषा**: मराठी, हिन्दी व English.
- **मानवी हँडओव्हर**: महिला सुरक्षा SOS / POSH छळ व थकीत पगार तक्रारी थेट `data/handovers.jsonl` मध्ये नोंदवून मानवी टीमकडे वर्ग होतात.

## १. लगेच ऑफलाइन टेस्ट व टर्मिनल चॅट कसे चालवावे?
```bash
cd whatsapp_agent
python3 tests/test_flows.py   # सर्व स्वयंचलित टेस्ट चालवा
python3 app.py chat           # टर्मिनलवर थेट चॅट करून पहा
```

## २. Meta WhatsApp Cloud API सोबत लाईव्ह जोडणी (Stage 4 & 5)
1. `.env` फाइलमध्ये तुमचे `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_VERIFY_TOKEN` (तुम्ही बनवलेला पासवर्ड) आणि `WHATSAPP_APP_SECRET` भरा. *(कधीही `.env` किंवा `data/` GitHub वर अपलोड करू नका — `.gitignore` मध्ये ते ब्लॉक केले आहेत.)*
2. सर्व्हर सुरू करा:
   ```bash
   python3 app.py serve
   ```
3. स्थानिक चाचणीसाठी टनेल सुरू करा (`cloudflared tunnel --url http://localhost:8000`) किंवा कायमस्वरूपी २४/७ साठी VPS (systemd + Caddy/Nginx HTTPS) वर होस्ट करा.
4. Meta Developer → WhatsApp → Configuration मध्ये:
   - **Callback URL**: `https://<tumcha-domain>/webhook`
   - **Verify Token**: `.env` मधील `WHATSAPP_VERIFY_TOKEN`
   - `messages` फील्ड **Subscribe** करा आणि app WABA ला लिंक करा (`POST /{WABA_ID}/subscribed_apps`).

## ३. Go-Live तपासणी यादी (Checklist)
- [ ] System User Permanent Token (expiry Never)
- [ ] App Secret `.env` मध्ये भरलेले व `X-Hub-Signature-256` तपासलेले
- [ ] Fixed HTTPS URL + `/webhook` Verified + `messages` Subscribed
- [ ] App WABA ला लिंक केलेले (`subscribed_apps`)
- [ ] स्वतःचा बिझनेस नंबर Add & Verify केलेला + Display Name मंजूर
- [ ] मराठी, हिन्दी व English मध्ये १० एंड-टू-एंड चॅट टेस्ट पूर्ण
- [ ] `data/` फोल्डरचा नियमित बॅकअप सुरू

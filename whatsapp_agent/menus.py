"""Fully Trilingual (मराठी / हिन्दी / English) Scripted State-Machine Menus & WhatsApp Limits Enforcer."""

from __future__ import annotations

import json
import threading
from datetime import timedelta
from pathlib import Path

from booking import (
    CALL_TYPES,
    _now_ist,
    cancel_booking,
    confirm_free_booking,
    get_available_slots,
    get_user_bookings,
    hold_slot,
)
from brain import (
    atomic_write_text,
    check_guardrails_or_intent,
    detect_lang,
    get_web_app_url,
    is_first_contact,
    is_urgent_text,
    log_handover,
    record_message,
    save_lead,
)
from images import generate_ticket_png

DATA_DIR = Path(__file__).resolve().parent / "data"
SESSIONS_FILE = DATA_DIR / "sessions.json"
_SESSIONS_LOCK = threading.RLock()

CANCEL_WORDS = {"cancel", "back", "stop", "रद्द", "मागे", "बंद", "रदद", "पीछे", "बंद करा", "रुको"}
MENU_WORDS = {"hi", "hello", "hey", "menu", "start", "0", "नमस्कार", "नमस्ते", "मेन्यू", "मेनू"}

SECTION_TITLES = {"mr": "पर्याय", "hi": "विकल्प", "en": "Options"}
PICK_BUTTON_LABELS = {"mr": "पर्याय निवडा", "hi": "विकल्प चुनें", "en": "Choose Option"}
SLOT_BUTTON_LABELS = {"mr": "वेळ निवडा", "hi": "समय चुनें", "en": "Select Slot"}

COPY = {
    "mr": {
        "welcome_intro": (
            "नमस्कार! मी *श्रमसाथी सुरक्षा (S.S.S.)* चा स्वयंचलित मदत बोट आहे.\n"
            "_कामाचा सन्मान, सुरक्षिततेची हमी, हक्काचा न्याय!_\n\n"
            "कृपया खालीलपैकी एक पर्याय निवडा (किंवा नंबर पाठवा):"
        ),
        "menu_short": "*श्रमसाथी सुरक्षा (S.S.S.) — मुख्य मेन्यू:*",
        "rows": {
            "menu_1": ("1. कामगार नोंदणी (मोफत)", "नाव नोंदवा व डिजिटल व्हिजिटिंग ID कार्ड मिळवा"),
            "menu_2": ("2. मालक / करार नोंदणी", "कर्मचारी शोध व १७-मुद्दे डिजिटल करार"),
            "menu_3": ("3. अ‍ॅप लिंक व पोस्टर", "वेब अ‍ॅप, योजना व सर्व ८ कार्यक्षेत्रे पहा"),
            "menu_4": ("4. मोफत मदत कॉल (₹0)", "सकाळी ९ ते रात्री ९ स्लॉट बुक करा"),
            "menu_5": ("5. सुरक्षा व तक्रार", "24/7 SOS (112/1091) व थकबाकी तक्रार"),
            "menu_6": ("6. मानवी मदत (Agent)", "थेट मानवी टीमकडे संपर्क हस्तांतरित करा"),
            "menu_7": ("7. माझा कॉल / रद्द करा", "बुक केलेला मदत कॉल पहा किंवा रद्द करा"),
            "lang_hi": ("हिन्दी भाषा", "हिन्दी भाषा में जारी रखें"),
            "lang_en": ("English Language", "Switch assistant to English"),
        },
        "reg_start": "👷 *मोफत कामगार नोंदणी (₹0)*\nसुरुवातीला तुमचे *पूर्ण नाव* लिहा:\n_(रद्द करण्यासाठी CANCEL लिहा)_",
        "reg_area": "तुमचे *गाव / शहर / परिसर* लिहा (उदा. आळंदी, पुणे, नाशिक, मुंबई):",
        "reg_skill": "तुम्हाला *कोणते काम येते* ते लिहा (उदा. आचारी मदतनीस, सेल्स, पॅकिंग, वॉर्ड मदतनीस, सुरक्षा रक्षक):",
        "reg_done": "✅ धन्यवाद *{name}*! तुमची प्राथमिक नोंदणी विनंती जतन झाली आहे ({area} — {skill}).\n\nफोटोसह *डिजिटल व्हिजिटिंग ID कार्ड* लगेच तयार करण्यासाठी अ‍ॅप उघडा:\n{url}\n\nमुख्य मेन्यूसाठी *MENU* लिहा.",
        "employer_info": "🏢 *मालक / संस्था नोंदणी व १७-मुद्दे डिजिटल करार*\nतुम्ही खालील वेब पोर्टलवर मोफत संस्था नोंदणी करून कामाची जाहिरात प्रसिद्ध करू शकता आणि प्रत्येक कामगारासोबत स्वतंत्र डिजिटल करार तयार करू शकता:\n{url}\n\nमदत कॉलसाठी *4* पाठवा.",
        "app_info": "📱 *श्रमसाथी सुरक्षा (S.S.S.) अ‍ॅप लिंक व माहिती*\nसर्व ८ क्षेत्रे (केटरिंग, मॉल, हॉस्पिटल, कॉल सेंटर, कारखाने, बांधकाम, शेती, घरकाम) व डिजिटल व्हिजिटिंग ID कार्डसाठी लिंक:\n{url}",
        "book_type_body": "📞 *मोफत मदत कॉल बुक करा (₹0 शुल्क — सकाळी ९ ते रात्री ९)*\nतुम्हाला कोणत्या विषयावर मदत हवी आहे?",
        "book_type_btns": [("1", "1. नोंदणी मदत"), ("2", "2. पगार तक्रार"), ("3", "3. मालक मदत")],
        "book_type_bad": "कृपया 1, 2 किंवा 3 निवडा (किंवा रद्द करण्यासाठी CANCEL लिहा).",
        "book_day_body": "📅 तुम्हाला कोणत्या दिवशी मोफत कॉल हवा आहे?",
        "book_day_today": "आज ({date})",
        "book_day_tomorrow": "उद्या ({date})",
        "no_slots": "सध्या उपलब्ध कॉल स्लॉट भरले आहेत (वेळ: सकाळी ९ ते रात्री ९). कृपया *6* पाठवून मानवी टीमकडे संदेश सोडा.",
        "slots_body": "📅 {day_label} उपलब्ध मोफत मदत कॉल स्लॉट ({date}):\nतुमचा स्लॉट निवडताच १० मिनिटांसाठी आरक्षित केला जाईल.",
        "today": "आजचे",
        "tomorrow": "उद्याचे",
        "slot_desc": "{date} • शुल्क: ₹0 (मोफत)",
        "slot_held": "⏳ तुमचा *{slot} IST* स्लॉट १० मिनिटांसाठी राखून ठेवला आहे (शुल्क: ₹0).\nकन्फर्म करण्यासाठी तुमचे *पूर्ण नाव* लिहा:",
        "booking_done": "🎟️ *मोफत मदत कॉल कन्फर्म झाला!*\n• तिकीट क्रमांक: *{ticket_id}*\n• नाव: {name}\n• विषय: {call_type}\n• तारीख व वेळ: *{date} — {slot} IST*\n• शुल्क: *₹0 (मोफत)*\n\nहा कॉल पाहण्यासाठी किंवा रद्द करण्यासाठी *7* पाठवा. मुख्य मेन्यूसाठी *MENU* लिहा.",
        "complaint_prompt": "🛡️ *महिला सुरक्षा व तक्रार केंद्र*\nजर तात्काळ धोका असेल तर आत्ताच *112 (पोलिस)* किंवा *1091 / 181 (महिला हेल्पलाइन)* वर कॉल करा.\n\nतक्रार नोंदवण्यासाठी *संबंधित मालक/संस्थेचे नाव, थकीत रक्कम व घटना* एका मेसेजमध्ये लिहून पाठवा (किंवा पुराव्याचा फोटो/Location Pin पाठवा):\n_(रद्द करण्यासाठी CANCEL लिहा)_",
        "complaint_done": "✅ तुमची तक्रार आमच्या *मानवी निवारण टीमकडे* नोंदवली आहे (संदर्भ: *{hid}*).\nतातडीच्या सुरक्षिततेसाठी *112 / 1091* वर कॉल करा. कामगार विभाग तक्रार मसुदा तयार करण्यासाठी: {url}",
        "handover_done": "🤝 तुमचा संदेश *मानवी प्रतिनिधीकडे* पाठवला आहे (संदर्भ: *{hid}*).\nआमची टीम सकाळी ९ ते रात्री ९ दरम्यान संपर्क करेल. मोफत कॉल वेळ निश्चित करण्यासाठी *4* पाठवा.",
        "no_bookings": "📭 तुमच्या नंबरवर सध्या कोणताही सक्रिय मदत कॉल बुक नाही.\nमोफत कॉल बुक करण्यासाठी *4* पाठवा.",
        "my_bookings_header": "🎟️ *तुमचे सक्रिय मोफत मदत कॉल:*\n",
        "my_bookings_footer": "\nकॉल रद्द करण्यासाठी तिकीट क्रमांक लिहा (उदा. *SSS-CALL-001*) किंवा *MENU* लिहा.",
        "cancel_ok": "✅ तुमचा कॉल स्लॉट *{ticket_id}* ({date} {slot} IST) यशस्वीरीत्या रद्द केला आहे.\nनवीन स्लॉट बुक करण्यासाठी *4* पाठवा.",
        "cancelled_flow": "↩️ सध्याची प्रक्रिया रद्द केली आहे. मुख्य मेन्यू पाहण्यासाठी *MENU* लिहा.",
        "invalid_short": "कृपया किमान २ अक्षरांची वैध माहिती लिहा (किंवा रद्द करण्यासाठी *CANCEL* लिहा).",
        "fallback": "मला तुमचा निरोप समजण्यासाठी कृपया मुख्य मेन्यूमधून नंबर निवडा (*1* ते *7*) किंवा *MENU* लिहा.\nमानवी प्रतिनिधीशी बोलण्यासाठी *6* पाठवा.",
        "unsupported": "कृपया टेक्स्ट मेसेज लिहा किंवा दिलेल्या बटणांमधून पर्याय निवडा ({mtype} समर्थित नाही). मुख्य मेन्यूसाठी *MENU* लिहा.",
        "location_sos": (
            "📍 *तुमचे Location Pin नोंदवले आहे!*\n"
            "• संदर्भ: *{hid}*\n"
            "• नकाशा लिंक: {maps}\n\n"
            "तातडीचा धोका असल्यास लगेच कॉल करा:\n• *112* (पोलिस) • *1091 / 181* (महिला हेल्पलाइन) • *15100* (मोफत विधी सेवा)\n"
            "आमच्या मानवी सुरक्षा टीमला हा संदेश वर्ग केला आहे."
        ),
    },
    "hi": {
        "welcome_intro": (
            "नमस्ते! मैं *श्रमसाथी सुरक्षा (S.S.S.)* का स्वचालित सहायक बोट हूँ।\n"
            "_काम का सम्मान, सुरक्षा की गारंटी, हक का न्याय!_\n\n"
            "कृपया नीचे से एक विकल्प चुनें (या नंबर भेजें):"
        ),
        "menu_short": "*श्रमसाथी सुरक्षा (S.S.S.) — मुख्य मेन्यू:*",
        "rows": {
            "menu_1": ("1. कामगार पंजीकरण", "मुफ्त रजिस्ट्रेशन और डिजिटल ID कार्ड"),
            "menu_2": ("2. नियोक्ता / अनुबंध", "कर्मचारी खोजें और 17-सूत्रीय अनुबंध"),
            "menu_3": ("3. ऐप लिंक और पोस्टर", "वेब ऐप, योजनाएं व सभी 8 कार्यक्षेत्र"),
            "menu_4": ("4. मुफ्त सहायता कॉल", "सुबह 9 से रात 9 स्लॉट बुक करें (₹0)"),
            "menu_5": ("5. सुरक्षा व शिकायत", "24/7 SOS (112/1091) व बकाया वेतन"),
            "menu_6": ("6. मानवीय मदद (Agent)", "सीधे हमारी टीम से जुड़ें"),
            "menu_7": ("7. मेरी कॉल / रद्द", "बुक की गई कॉल देखें या रद्द करें"),
            "lang_mr": ("मराठी भाषा", "मराठी भाषेत सुरू ठेवा"),
            "lang_en": ("English Language", "Switch assistant to English"),
        },
        "reg_start": "👷 *मुफ्त कामगार पंजीकरण (₹0)*\nकृपया अपना *पूरा नाम* लिखें:\n_(रद्द करने के लिए CANCEL लिखें)_",
        "reg_area": "अपना *गाँव / शहर / क्षेत्र* लिखें (जैसे: आळंदी, पुणे, नासिक, मुंबई):",
        "reg_skill": "आपको *कौन सा काम आता है* लिखें (जैसे: रसोइया हेल्पर, सेल्स, पैकिंग, गार्ड):",
        "reg_done": "✅ धन्यवाद *{name}*! आपका प्राथमिक पंजीकरण सहेजा गया है ({area} — {skill})।\n\nफोटो के साथ *डिजिटल ID कार्ड* बनाने के लिए ऐप खोलें:\n{url}\n\nमुख्य मेन्यू के लिए *MENU* लिखें।",
        "employer_info": "🏢 *नियोक्ता पंजीकरण और 17-सूत्रीय डिजिटल अनुबंध*\nवेब पोर्टल पर मुफ्त रजिस्टर करें और डिजिटल अनुबंध बनाएं:\n{url}\n\nकॉल सहायता के लिए *4* भेजें।",
        "app_info": "📱 *श्रमसाथी सुरक्षा (S.S.S.) ऐप लिंक*\nसभी 8 कार्यक्षेत्र और डिजिटल विजिटिंग ID कार्ड के लिए:\n{url}",
        "book_type_body": "📞 *मुफ्त सहायता कॉल बुक करें (₹0 — सुबह 9 से रात 9)*\nआपको किस विषय पर मदद चाहिए?",
        "book_type_btns": [("1", "1. पंजीकरण मदद"), ("2", "2. वेतन शिकायत"), ("3", "3. नियोक्ता मदद")],
        "book_type_bad": "कृपया 1, 2 या 3 चुनें (या रद्द करने के लिए CANCEL लिखें)।",
        "book_day_body": "📅 आप किस दिन मुफ्त सहायता कॉल चाहते हैं?",
        "book_day_today": "आज ({date})",
        "book_day_tomorrow": "कल ({date})",
        "no_slots": "अभी उपलब्ध स्लॉट भर चुके हैं (सुबह 9 से रात 9)। कृपया *6* भेजकर टीम को संदेश दें।",
        "slots_body": "📅 {day_label} उपलब्ध मुफ्त कॉल स्लॉट ({date}):\nचुनते ही स्लॉट 10 मिनट के लिए आरक्षित होगा।",
        "today": "आज के",
        "tomorrow": "कल के",
        "slot_desc": "{date} • शुल्क: ₹0 (मुफ्त)",
        "slot_held": "⏳ आपका *{slot} IST* स्लॉट 10 मिनट के लिए आरक्षित है (शुल्क: ₹0)।\nकन्फर्म करने के लिए अपना *पूरा नाम* लिखें:",
        "booking_done": "🎟️ *मुफ्त सहायता कॉल कन्फर्म हुई!*\n• टिकट: *{ticket_id}*\n• नाम: {name}\n• विषय: {call_type}\n• तारीख व समय: *{date} — {slot} IST*\n• शुल्क: *₹0 (मुफ्त)*\n\nदेखने या रद्द करने के लिए *7* भेजें। मेन्यू के लिए *MENU* लिखें।",
        "complaint_prompt": "🛡️ *महिला सुरक्षा व शिकायत केंद्र*\nतत्काल खतरे में तुरंत *112 (पुलिस)* या *1091 / 181 (महिला हेल्पलाइन)* पर कॉल करें।\n\nशिकायत के लिए *नियोक्ता का नाम, बकाया राशि व घटना* लिखकर भेजें (या सबूत की फोटो/Location Pin भेजें):\n_(रद्द करने के लिए CANCEL लिखें)_",
        "complaint_done": "✅ आपकी शिकायत हमारी *मानवीय टीम* के पास दर्ज हुई है (संदर्भ: *{hid}*)।\nआपात स्थिति में *112 / 1091* पर कॉल करें। पोर्टल: {url}",
        "handover_done": "🤝 आपका संदेश *मानवीय प्रतिनिधि* को भेज दिया गया है (संदर्भ: *{hid}*)।\nहमारी टीम सुबह 9 से रात 9 के बीच संपर्क करेगी। कॉल के लिए *4* भेजें।",
        "no_bookings": "📭 आपके नंबर पर अभी कोई सक्रिय सहायता कॉल बुक नहीं है।\nमुफ्त कॉल बुक करने के लिए *4* भेजें।",
        "my_bookings_header": "🎟️ *आपकी सक्रिय मुफ्त सहायता कॉल:*\n",
        "my_bookings_footer": "\nरद्द करने के लिए टिकट नंबर भेजें (जैसे *SSS-CALL-001*) या *MENU* लिखें।",
        "cancel_ok": "✅ आपका कॉल स्लॉट *{ticket_id}* ({date} {slot} IST) रद्द कर दिया गया है।\nनया स्लॉट लेने के लिए *4* भेजें।",
        "cancelled_flow": "↩️ वर्तमान प्रक्रिया रद्द कर दी गई है। मुख्य मेन्यू के लिए *MENU* लिखें।",
        "invalid_short": "कृपया कम से कम 2 अक्षरों की सही जानकारी लिखें (या *CANCEL* लिखें)।",
        "fallback": "कृपया मुख्य मेन्यू से नंबर चुनें (*1* से *7*) या *MENU* लिखें।\nमानवीय प्रतिनिधि से बात करने के लिए *6* भेजें।",
        "unsupported": "कृपया टेक्स्ट संदेश लिखें या दिए गए बटन चुनें ({mtype} समर्थित नहीं है)। मेन्यू के लिए *MENU* लिखें।",
        "location_sos": (
            "📍 *आपका Location Pin दर्ज कर लिया गया है!*\n"
            "• संदर्भ: *{hid}*\n"
            "• मैप लिंक: {maps}\n\n"
            "तत्काल खतरे में कॉल करें: *112* (पुलिस) • *1091 / 181* (महिला) • *15100* (कानूनी मदद)\n"
            "हमारी सुरक्षा टीम को यह अलर्ट भेज दिया गया है।"
        ),
    },
    "en": {
        "welcome_intro": (
            "Hello! I am the automated assistant for *ShramSaathi Suraksha (S.S.S.)*.\n"
            "_Dignity of Work, Guarantee of Safety, Right to Justice!_\n\n"
            "Please choose an option below (or reply with its number):"
        ),
        "menu_short": "*ShramSaathi Suraksha (S.S.S.) — Main Menu:*",
        "rows": {
            "menu_1": ("1. Worker Registration", "Free signup & Digital Visiting ID card"),
            "menu_2": ("2. Employer / Contract", "Post jobs & 17-point digital contract"),
            "menu_3": ("3. App Link & Poster", "Web app, schemes & all 8 sectors"),
            "menu_4": ("4. Free Help Call (₹0)", "Book 30-min call (9 AM – 9 PM IST)"),
            "menu_5": ("5. Safety & Complaint", "24/7 SOS (112/1091) & unpaid wages"),
            "menu_6": ("6. Human Agent", "Transfer chat to our support team"),
            "menu_7": ("7. My Call / Cancel", "View or cancel your booked help call"),
            "lang_mr": ("मराठी भाषा (Marathi)", "मराठी भाषेत सुरू ठेवा"),
            "lang_hi": ("हिन्दी भाषा (Hindi)", "हिन्दी भाषा में जारी रखें"),
        },
        "reg_start": "👷 *Free Worker Registration (₹0)*\nPlease enter your *full name*:\n_(Type CANCEL anytime to exit)_",
        "reg_area": "Enter your *village / city / area* (e.g., Alandi, Pune, Nashik, Mumbai):",
        "reg_skill": "What *type of work/skill* do you do? (e.g., Kitchen Helper, Sales, Packing, Security Guard):",
        "reg_done": "✅ Thank you *{name}*! Your basic registration request is saved ({area} — {skill}).\n\nOpen the app to generate your *Digital Visiting ID Card* with photo:\n{url}\n\nType *MENU* for main options.",
        "employer_info": "🏢 *Employer Signup & 17-Point Digital Contract*\nRegister free on our portal to post jobs and generate digital agreements:\n{url}\n\nReply *4* to book a free help call.",
        "app_info": "📱 *ShramSaathi Suraksha (S.S.S.) Web App*\nAll 8 sectors & Digital Visiting ID Card:\n{url}",
        "book_type_body": "📞 *Book Free Help Call (₹0 — 9 AM to 9 PM IST)*\nWhat do you need help with?",
        "book_type_btns": [("1", "1. Signup Help"), ("2", "2. Wage Dispute"), ("3", "3. Employer Help")],
        "book_type_bad": "Please choose 1, 2, or 3 (or type CANCEL to exit).",
        "book_day_body": "📅 Which day would you like your free callback?",
        "book_day_today": "Today ({date})",
        "book_day_tomorrow": "Tomorrow ({date})",
        "no_slots": "All slots are currently full (9 AM – 9 PM IST). Reply *6* to leave a message for our human team.",
        "slots_body": "📅 {day_label} available free call slots ({date}):\nSelecting a slot holds it for 10 minutes.",
        "today": "Today's",
        "tomorrow": "Tomorrow's",
        "slot_desc": "{date} • Fee: ₹0 (Free)",
        "slot_held": "⏳ Your *{slot} IST* slot is held for 10 minutes (Fee: ₹0).\nPlease reply with your *full name* to confirm:",
        "booking_done": "🎟️ *Free Help Call Confirmed!*\n• Ticket: *{ticket_id}*\n• Name: {name}\n• Topic: {call_type}\n• Date & Time: *{date} — {slot} IST*\n• Fee: *₹0 (Free)*\n\nReply *7* to view/cancel. Type *MENU* for main menu.",
        "complaint_prompt": "🛡️ *Women Safety & Grievance Center*\nIf you are in immediate danger, call *112 (Police)* or *1091 / 181 (Women Helpline)* right now.\n\nTo log a complaint, send the *employer/venue name, unpaid amount & details* in one message (or share photo proof / Location Pin):\n_(Type CANCEL to exit)_",
        "complaint_done": "✅ Your complaint has been logged for our *Human Resolution Team* (Ref: *{hid}*).\nFor urgent safety call *112 / 1091*. Legal draft tool: {url}",
        "handover_done": "🤝 Your request has been forwarded to our *Human Team* (Ref: *{hid}*).\nOur team responds 9 AM – 9 PM IST. Reply *4* to book a free callback.",
        "no_bookings": "📭 You have no active help-call bookings on this number.\nReply *4* to book a free slot.",
        "my_bookings_header": "🎟️ *Your Active Free Help Calls:*\n",
        "my_bookings_footer": "\nReply with a ticket ID (e.g. *SSS-CALL-001*) to cancel, or type *MENU*.",
        "cancel_ok": "✅ Booking *{ticket_id}* ({date} {slot} IST) has been cancelled.\nReply *4* to book a new slot.",
        "cancelled_flow": "↩️ Current flow cancelled. Type *MENU* to see options.",
        "invalid_short": "Please enter at least 2 valid characters (or type *CANCEL* to exit).",
        "fallback": "Please choose a number from the menu (*1* to *7*) or type *MENU*.\nReply *6* to speak with a human team member.",
        "unsupported": "Please send a text message or use the buttons ({mtype} is not supported). Type *MENU* for options.",
        "location_sos": (
            "📍 *Your Location Pin has been logged!*\n"
            "• Ref: *{hid}*\n"
            "• Map link: {maps}\n\n"
            "If unsafe, call immediately: *112* (Police) • *1091 / 181* (Women) • *15100* (Legal Aid)\n"
            "Our Human Safety Team has been alerted."
        ),
    },
}


def _load_sessions() -> dict:
    with _SESSIONS_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not SESSIONS_FILE.exists():
            return {}
        try:
            data = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


def _save_sessions(sessions: dict) -> None:
    with _SESSIONS_LOCK:
        atomic_write_text(SESSIONS_FILE, json.dumps(sessions, ensure_ascii=False, indent=2))


def get_session_lang(phone: str) -> str:
    sess = _load_sessions().get(phone, {})
    lang = sess.get("lang", "mr")
    return lang if lang in COPY else "mr"


def get_session_step(phone: str) -> str:
    return _load_sessions().get(phone, {}).get("step", "idle")


def enforce_whatsapp_limits(payload: dict) -> dict:
    """Enforce Meta WhatsApp interactive limits (<=10 list rows, <=24 title, <=72 desc, <=3 buttons <=20)."""
    if payload.get("type") == "list":
        payload["button"] = str(payload.get("button", "Options"))[:20]
        if payload.get("section_title"):
            payload["section_title"] = str(payload["section_title"])[:24]
        rows = payload.get("rows", [])[:10]
        payload["rows"] = [
            {
                "id": str(r["id"])[:200],
                "title": str(r["title"])[:24],
                "description": str(r.get("description", ""))[:72],
            }
            for r in rows
        ]
    elif payload.get("type") == "buttons":
        btns = payload.get("buttons", [])[:3]
        payload["buttons"] = [
            {"id": str(b["id"])[:256], "title": str(b["title"])[:20]}
            for b in btns
        ]
    return payload


def _welcome_menu(lang: str, include_bot_intro: bool = True, include_poster: bool = True) -> dict:
    lang = lang if lang in COPY else "mr"
    c = COPY[lang]
    rows = [
        {"id": rid, "title": title, "description": desc}
        for rid, (title, desc) in c["rows"].items()
    ]
    return enforce_whatsapp_limits({
        "type": "list",
        "body": c["welcome_intro"] if include_bot_intro else c["menu_short"],
        "button": PICK_BUTTON_LABELS[lang],
        "section_title": SECTION_TITLES[lang],
        "rows": rows,
        "attachment": "poster.jpg" if (include_bot_intro and include_poster) else None,
    })


def _send_slots_menu(phone: str, sess: dict, sessions: dict, lang: str, target_date: str, day_label_key: str) -> list[dict]:
    c = COPY[lang]
    now_dt = _now_ist()
    slots = get_available_slots(target_date, "any", now=now_dt)
    if not slots:
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["no_slots"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    sess["data"]["date"] = target_date
    sess["step"] = "book_slot"
    sessions[phone] = sess
    _save_sessions(sessions)

    rows = [
        {"id": f"slot_{s}", "title": f"{s} IST (30 min)", "description": c["slot_desc"].format(date=target_date)}
        for s in slots[:10]
    ]
    out = enforce_whatsapp_limits({
        "type": "list",
        "body": c["slots_body"].format(day_label=c[day_label_key], date=target_date),
        "button": SLOT_BUTTON_LABELS[lang],
        "section_title": SECTION_TITLES[lang],
        "rows": rows,
    })
    record_message(phone, "bot", out["body"])
    return [out]


def handle_unsupported_media(phone: str, mtype: str, media_id: str = "", caption: str = "") -> list[dict]:
    """Accept image/document as complaint evidence if inside complaint_details, else reply politely."""
    sessions = _load_sessions()
    sess = sessions.get(phone, {"lang": "mr", "step": "idle", "data": {}})
    lang = sess.get("lang", "mr") if sess.get("lang", "mr") in COPY else "mr"
    c = COPY[lang]

    if sess.get("step") == "complaint_details" and mtype in ("image", "document"):
        summary = f"[MEDIA:{mtype} id={media_id}] {caption}".strip()
        ho = log_handover(
            phone,
            "WHATSAPP_COMPLAINT",
            summary,
            urgent=is_urgent_text(caption),
            extra={"media_type": mtype, "media_id": media_id},
        )
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {
            "type": "text",
            "text": c["complaint_done"].format(hid=ho["handover_id"], url=get_web_app_url()),
            "handover": ho,
        }
        record_message(phone, "user", f"[{mtype}] {caption[:100]}")
        record_message(phone, "bot", msg["text"])
        return [msg]

    msg = {"type": "text", "text": c["unsupported"].format(mtype=mtype)}
    record_message(phone, "bot", msg["text"])
    return [msg]


def handle_location_message(phone: str, lat: float | str, lng: float | str, name: str = "", address: str = "") -> list[dict]:
    """Log shared WhatsApp location pin as an urgent Safety SOS handover with Maps link."""
    lang = get_session_lang(phone)
    c = COPY[lang]
    maps_url = f"https://maps.google.com/?q={lat},{lng}"
    desc = f"Location Pin: {lat},{lng}"
    if name:
        desc += f" ({name})"
    if address:
        desc += f" - {address}"
    desc += f" | {maps_url}"

    ho = log_handover(
        phone,
        "WOMEN_SAFETY_LOCATION_SOS",
        desc,
        urgent=True,
        extra={"lat": lat, "lng": lng, "maps_url": maps_url},
    )
    with _SESSIONS_LOCK:
        sessions = _load_sessions()
        sess = sessions.get(phone, {"lang": lang, "step": "idle", "data": {}})
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)

    msg = {
        "type": "text",
        "text": c["location_sos"].format(hid=ho["handover_id"], maps=maps_url),
        "tag": "location_sos_handover",
        "handover": ho,
    }
    record_message(phone, "user", f"[location] {lat},{lng}")
    record_message(phone, "bot", msg["text"])
    return [msg]


def handle_user_input(phone: str, raw_text: str, interactive_id: str | None = None) -> list[dict]:
    """Process one user message/tap and return list of outbound WhatsApp payload dicts."""
    sessions = _load_sessions()
    sess = sessions.get(phone, {"lang": "mr", "step": "idle", "data": {}})
    if sess.get("lang") not in COPY:
        sess["lang"] = "mr"
    first_ever = is_first_contact(phone)
    text = (interactive_id or raw_text or "").strip()
    record_message(phone, "user", text)

    step = sess.get("step", "idle")
    low = text.lower()
    app_url = get_web_app_url()

    # Language switch shortcuts (works anytime when idle or tapped from menu)
    if text in ("lang_mr", "lang_hi", "lang_en"):
        new_lang = text.split("_", 1)[1]
        sess["lang"] = new_lang
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        out = _welcome_menu(new_lang, include_bot_intro=True, include_poster=False)
        record_message(phone, "bot", out["body"])
        return [out]

    # Only auto-detect language when idle (never flip mid-form input like name/area/skill)
    if step == "idle":
        sess["lang"] = detect_lang(text, sess.get("lang", "mr"))
    lang = sess["lang"]
    c = COPY[lang]

    # Reset to main menu anytime
    if low in MENU_WORDS:
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        out = _welcome_menu(lang, include_bot_intro=True, include_poster=True)
        record_message(phone, "bot", out["body"])
        return [out]

    # Cancel/back out of any active state-machine step
    if step != "idle" and low in CANCEL_WORDS:
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["cancelled_flow"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    # Always check urgent SOS / bot identity / off-topic / human handover / FAQs
    guard = check_guardrails_or_intent(phone, text, lang)
    if guard and step == "idle":
        record_message(phone, "bot", guard["text"])
        return [guard]
    if guard and guard["tag"] in ("sos_handover", "identity", "off_topic_refusal"):
        if guard["tag"] == "sos_handover":
            sess["step"] = "idle"
            sess["data"] = {}
            sessions[phone] = sess
            _save_sessions(sessions)
        record_message(phone, "bot", guard["text"])
        return [guard]

    # ---- STATE MACHINE: WORKER REGISTRATION LEAD ----
    if step == "reg_name":
        if len(text) < 2:
            return [{"type": "text", "text": c["invalid_short"]}]
        sess["data"]["name"] = text
        sess["step"] = "reg_area"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["reg_area"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "reg_area":
        if len(text) < 2:
            return [{"type": "text", "text": c["invalid_short"]}]
        sess["data"]["area"] = text
        sess["step"] = "reg_skill"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["reg_skill"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "reg_skill":
        if len(text) < 2:
            return [{"type": "text", "text": c["invalid_short"]}]
        sess["data"]["skill"] = text
        save_lead({"phone": phone, "type": "worker_registration", "lang": lang, **sess["data"]})
        name = sess["data"].get("name", "")
        area = sess["data"].get("area", "")
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["reg_done"].format(name=name, area=area, skill=text, url=app_url)}
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- STATE MACHINE: FREE HELP-CALL BOOKING (₹0) ----
    if step == "book_type":
        mapping = {"1": "reg_help", "2": "wage_help", "3": "employer_help"}
        call_type = mapping.get(text, text if text in CALL_TYPES else None)
        if not call_type:
            return [{"type": "text", "text": c["book_type_bad"]}]
        now_dt = _now_ist()
        today_str = now_dt.strftime("%Y-%m-%d")
        tmrw_str = (now_dt + timedelta(days=1)).strftime("%Y-%m-%d")
        today_slots = get_available_slots(today_str, "any", now=now_dt)

        sess["data"]["call_type"] = call_type
        if not today_slots:
            return _send_slots_menu(phone, sess, sessions, lang, tmrw_str, "tomorrow")

        sess["step"] = "book_day"
        sessions[phone] = sess
        _save_sessions(sessions)
        out = enforce_whatsapp_limits({
            "type": "buttons",
            "body": c["book_day_body"],
            "buttons": [
                {"id": f"day_{today_str}", "title": c["book_day_today"].format(date=today_str[5:])},
                {"id": f"day_{tmrw_str}", "title": c["book_day_tomorrow"].format(date=tmrw_str[5:])},
            ],
        })
        record_message(phone, "bot", out["body"])
        return [out]

    if step == "book_day":
        now_dt = _now_ist()
        today_str = now_dt.strftime("%Y-%m-%d")
        tmrw_str = (now_dt + timedelta(days=1)).strftime("%Y-%m-%d")
        if text in (f"day_{today_str}", "1", "today", "आज"):
            return _send_slots_menu(phone, sess, sessions, lang, today_str, "today")
        if text in (f"day_{tmrw_str}", "2", "tomorrow", "उद्या", "कल"):
            return _send_slots_menu(phone, sess, sessions, lang, tmrw_str, "tomorrow")
        if text.startswith("day_"):
            picked = text.replace("day_", "").strip()
            return _send_slots_menu(phone, sess, sessions, lang, picked, "today" if picked == today_str else "tomorrow")
        return [{"type": "text", "text": c["book_type_bad"]}]

    if step == "book_slot":
        chosen = text.replace("slot_", "").strip()
        ok, res = hold_slot(phone, sess["data"].get("call_type", "reg_help"), sess["data"].get("date", ""), chosen)
        if not ok:
            return [{"type": "text", "text": str(res)}]
        sess["data"]["slot"] = chosen
        sess["step"] = "book_name"
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["slot_held"].format(slot=chosen)}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if step == "book_name":
        if len(text) < 2:
            return [{"type": "text", "text": c["invalid_short"]}]
        ct_id = sess["data"].get("call_type", "reg_help")
        ct_label = CALL_TYPES.get(ct_id, CALL_TYPES["reg_help"])["titles"].get(lang, CALL_TYPES["reg_help"]["title"])
        ok, ticket = confirm_free_booking(phone, text, ct_label)
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        if not ok:
            return [{"type": "text", "text": str(ticket)}]
        print(f"[booking] confirmed {ticket['ticket_id']} slot={ticket['date']} {ticket['slot']}")
        png_path = generate_ticket_png(ticket["ticket_id"], ticket["date"], ticket["slot"], name_hint=ticket["name"])
        msg = {
            "type": "text",
            "text": c["booking_done"].format(
                ticket_id=ticket["ticket_id"],
                name=ticket["name"],
                call_type=ct_label,
                date=ticket["date"],
                slot=ticket["slot"],
            ),
            "attachment_path": str(png_path),
        }
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- STATE MACHINE: COMPLAINT / HANDOVER DETAILS ----
    if step == "complaint_details":
        if len(text) < 3:
            return [{"type": "text", "text": c["invalid_short"]}]
        ho = log_handover(phone, "WHATSAPP_COMPLAINT", text, urgent=is_urgent_text(text))
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["complaint_done"].format(hid=ho["handover_id"], url=app_url), "handover": ho}
        record_message(phone, "bot", msg["text"])
        return [msg]

    # ---- STATE MACHINE: VIEW / CANCEL MY BOOKING ----
    if step == "my_bookings":
        tid = text.upper().strip()
        if tid.startswith("SSS-CALL-"):
            ok, res = cancel_booking(tid, phone=phone)
            sess["step"] = "idle"
            sess["data"] = {}
            sessions[phone] = sess
            _save_sessions(sessions)
            if not ok:
                return [{"type": "text", "text": str(res)}]
            msg = {"type": "text", "text": c["cancel_ok"].format(ticket_id=res["ticket_id"], date=res["date"], slot=res["slot"])}
            record_message(phone, "bot", msg["text"])
            return [msg]
        sess["step"] = "idle"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        return [{"type": "text", "text": c["fallback"]}]

    # ---- MAIN MENU DISPATCH ----
    if text in ("menu_1", "1"):
        sess["step"] = "reg_name"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["reg_start"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_2", "2"):
        msg = {"type": "text", "text": c["employer_info"].format(url=app_url)}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_3", "3"):
        msg = {"type": "text", "text": c["app_info"].format(url=app_url), "attachment": "poster.jpg"}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_4", "4"):
        sess["step"] = "book_type"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        out = enforce_whatsapp_limits({
            "type": "buttons",
            "body": c["book_type_body"],
            "buttons": [{"id": bid, "title": btitle} for bid, btitle in c["book_type_btns"]],
        })
        record_message(phone, "bot", out["body"])
        return [out]

    if text in ("menu_5", "5"):
        sess["step"] = "complaint_details"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": c["complaint_prompt"]}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_6", "6"):
        ho = log_handover(phone, "MANUAL_HANDOVER", "User selected option 6 (Talk to human)", urgent=False)
        msg = {"type": "text", "text": c["handover_done"].format(hid=ho["handover_id"]), "handover": ho}
        record_message(phone, "bot", msg["text"])
        return [msg]

    if text in ("menu_7", "7") or low in ("mycall", "my call", "माझा कॉल", "मेरी कॉल"):
        items = get_user_bookings(phone, active_only=True)
        if not items:
            msg = {"type": "text", "text": c["no_bookings"]}
            record_message(phone, "bot", msg["text"])
            return [msg]
        lines = [c["my_bookings_header"]]
        for b in items[:5]:
            lines.append(f"• *{b['ticket_id']}* — {b['date']} {b['slot']} IST ({b['call_type']})")
        lines.append(c["my_bookings_footer"])
        sess["step"] = "my_bookings"
        sess["data"] = {}
        sessions[phone] = sess
        _save_sessions(sessions)
        msg = {"type": "text", "text": "\n".join(lines)}
        record_message(phone, "bot", msg["text"])
        return [msg]

    # Default first contact or fallback menu prompt
    if first_ever:
        out = _welcome_menu(lang, include_bot_intro=True, include_poster=True)
        record_message(phone, "bot", out["body"])
        return [out]

    fallback = {"type": "text", "text": c["fallback"]}
    record_message(phone, "bot", fallback["text"])
    return [fallback]

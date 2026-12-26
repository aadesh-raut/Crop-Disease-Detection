/* Whole-Website Multi-Language Translator (English, Marathi, Hindi) */
window.I18N = (function () {
  const LANG_KEY = "agrifield_lang";
  const SUPPORTED = new Set(["en", "mr", "hi"]);

  // Explicit data-i18n key map (kept for backwards compatibility)
  const STRINGS = {
    en: {
      page_title: "New Crop-Health Report",
      page_sub:
        "Provide crop, location, symptom, and multiple evidence photos (up to 5). Images are stored strictly for specialist review and optional AI preliminary analysis.",
      sec_crop: "1. Crop Information",
      sec_location: "2. Farm Location",
      sec_obs: "3. Observations & Evidence Photos",
      lbl_language: "Preferred Language",
      lbl_crop: "Crop Type",
      lbl_variety: "Crop Variety (optional)",
      lbl_sowing: "Sowing / Transplanting Date",
      lbl_age: "Crop Age (days)",
      lbl_age_confirm: "I confirm this crop age is accurate",
      lbl_stage: "Current Growth Stage",
      lbl_soil: "Soil Type (manual entry)",
      btn_gps: "Use Browser GPS",
      lbl_lat: "Latitude (-90 to 90)",
      lbl_lon: "Longitude (-180 to 180)",
      lbl_loc_label: "Village / Plot Label",
      lbl_district: "District",
      lbl_state: "State",
      lbl_symptoms: "Symptom Description",
      lbl_noticed: "Date Symptoms First Noticed",
      lbl_whitefly: "Whitefly Observed?",
      lbl_pest: "Pest Observations (optional)",
      lbl_additional: "Additional Observations (optional)",
      lbl_images: "Crop Evidence Photographs (up to 5, optional)",
      hint_images:
        "JPG, JPEG, PNG, or WEBP. Max 5 files, 5 MB each. Select multiple files at once or add more.",
      btn_submit: "Submit Crop Report",
      btn_cancel: "Cancel",
    },
    mr: {
      page_title: "नवीन पीक आरोग्य अहवाल",
      page_sub:
        "पीक, ठिकाण, लक्षणे आणि पुराव्यासाठी जास्तीत जास्त 5 फोटो अपलोड करा. फोटो तज्ज्ञ तपासणीसाठी व प्राथमिक एआय निरीक्षणासाठी जतन केले जातील.",
      sec_crop: "१. पिकाची माहिती",
      sec_location: "२. शेताचे ठिकाण",
      sec_obs: "३. लक्षणे आणि पिकाचे फोटो",
      lbl_language: "पसंतीची भाषा",
      lbl_crop: "पिकाचा प्रकार",
      lbl_variety: "पिकाची जात (ऐच्छिक)",
      lbl_sowing: "पेरणी / लागवड तारीख",
      lbl_age: "पिकाचे वय (दिवस)",
      lbl_age_confirm: "हे पिकाचे वय अचूक असल्याची मी खात्री देतो",
      lbl_stage: "सध्याची वाढीची अवस्था",
      lbl_soil: "मातीचा प्रकार (मॅन्युअल नोंद)",
      btn_gps: "ब्राउझर GPS वापरा",
      lbl_lat: "अक्षांश (-90 ते 90)",
      lbl_lon: "रेखांश (-180 ते 180)",
      lbl_loc_label: "गाव / शेत खूण",
      lbl_district: "जिल्हा",
      lbl_state: "राज्य",
      lbl_symptoms: "लक्षणांचे वर्णन",
      lbl_noticed: "लक्षणे पहिल्यांदा दिसल्याची तारीख",
      lbl_whitefly: "पांढरी माशी दिसली का?",
      lbl_pest: "कीड निरीक्षण (ऐच्छिक)",
      lbl_additional: "अतिरिक्त माहिती (ऐच्छिक)",
      lbl_images: "पिकाचे पुरावा फोटो (जास्तीत जास्त 5, ऐच्छिक)",
      hint_images: "JPG, JPEG, PNG, किंवा WEBP. कमाल 5 फोटो, प्रत्येकी 5 MB.",
      btn_submit: "पीक अहवाल सादर करा",
      btn_cancel: "रद्द करा",
    },
    hi: {
      page_title: "नई फसल स्वास्थ्य रिपोर्ट",
      page_sub:
        "फसल, स्थान, लक्षण और साक्ष्य के लिए अधिकतम 5 फ़ोटो अपलोड करें। फ़ोटो विशेषज्ञ समीक्षा और प्राथमिक एआई विश्लेषण के लिए सहेजी जाती हैं।",
      sec_crop: "1. फसल की जानकारी",
      sec_location: "2. खेत का स्थान",
      sec_obs: "3. लक्षण और फसल फ़ोटो",
      lbl_language: "पसंदीदा भाषा",
      lbl_crop: "फसल का प्रकार",
      lbl_variety: "फसल की किस्म (वैकल्पिक)",
      lbl_sowing: "बुवाई / रोपाई की तारीख",
      lbl_age: "फसल की आयु (दिन)",
      lbl_age_confirm: "मैं पुष्टि करता/करती हूँ कि यह फसल आयु सही है",
      lbl_stage: "वर्तमान वृद्धि अवस्था",
      lbl_soil: "मिट्टी का प्रकार (मैन्युअल प्रविष्टि)",
      btn_gps: "ब्राउज़र GPS उपयोग करें",
      lbl_lat: "अक्षांश (-90 से 90)",
      lbl_lon: "देशांतर (-180 से 180)",
      lbl_loc_label: "गाँव / प्लॉट का नाम",
      lbl_district: "ज़िला",
      lbl_state: "राज्य",
      lbl_symptoms: "लक्षणों का विवरण",
      lbl_noticed: "लक्षण पहली बार दिखने की तारीख",
      lbl_whitefly: "क्या सफ़ेद मक्खी दिखी?",
      lbl_pest: "कीट अवलोकन (वैकल्पिक)",
      lbl_additional: "अतिरिक्त जानकारी (वैकल्पिक)",
      lbl_images: "फसल साक्ष्य फ़ोटो (अधिकतम 5, वैकल्पिक)",
      hint_images: "JPG, JPEG, PNG, या WEBP। अधिकतम 5 फ़ाइलें, प्रत्येक 5 MB।",
      btn_submit: "फसल रिपोर्ट सबमिट करें",
      btn_cancel: "रद्द करें",
    },
  };

  // Comprehensive exact-phrase dictionary translating static HTML and dynamic JS UI
  const PHRASES = {
    mr: {
      // Brand, titles, auth & landing
      "AgriField — Crop Health & Specialist Consultation Platform":
        "AgriField — पीक आरोग्य आणि तज्ज्ञ सल्लामसलत प्लॅटफॉर्म",
      "Sign In — AgriField": "साइन इन — AgriField",
      "Farmer Registration — AgriField": "शेतकरी नोंदणी — AgriField",
      "Specialist Registration — AgriField": "तज्ज्ञ नोंदणी — AgriField",
      "Farmer Dashboard — AgriField": "शेतकरी डॅशबोर्ड — AgriField",
      "My Reports & Risk — AgriField": "माझे अहवाल व जोखीम — AgriField",
      "Submit Crop Report — AgriField": "पीक अहवाल सादर करा — AgriField",
      "Consultations — AgriField": "सल्लामसलत — AgriField",
      "Specialist Dashboard — AgriField": "तज्ज्ञ डॅशबोर्ड — AgriField",
      "Cases Queue — AgriField": "प्रकरण रांग — AgriField",
      "Case Review — AgriField": "प्रकरण तपासणी — AgriField",
      "Verification Status — AgriField": "पडताळणी स्थिती — AgriField",
      "Admin Dashboard — AgriField": "प्रशासक डॅशबोर्ड — AgriField",
      "Specialist Review — AgriField": "तज्ज्ञ तपासणी — AgriField",
      "Case Management — AgriField": "प्रकरण व्यवस्थापन — AgriField",
      "Crop Health Monitoring & Consultation": "पीक आरोग्य निरीक्षण आणि सल्लामसलत",
      "Connect farmers with evidence-based weather risk screening and verified agricultural specialists.":
        "पुराव्यावर आधारित हवामान जोखीम तपासणी आणि प्रमाणित कृषी तज्ज्ञांशी शेतकऱ्यांना जोडा.",
      "Submit structured crop-health reports for Tomato and Soybean, retrieve real Open-Meteo weather observations, review transparent rule-based environmental risk assessments, and collaborate directly with administrator-verified specialists.":
        "टोमॅटो आणि सोयाबीनसाठी पीक-आरोग्य अहवाल सादर करा, Open-Meteo हवामान निरीक्षणे मिळवा, पारदर्शक पर्यावरणीय जोखीम मूल्यांकन पहा आणि प्रमाणित कृषी तज्ज्ञांशी थेट संवाद साधा.",
      "Sign In": "साइन इन",
      "Signing in...": "साइन इन होत आहे...",
      "Sign in to AgriField": "AgriField मध्ये साइन इन करा",
      "Access your farmer, specialist, or administrator dashboard.":
        "तुमचा शेतकरी, तज्ज्ञ किंवा प्रशासक डॅशबोर्ड उघडा.",
      "Preferred Language": "पसंतीची भाषा",
      "Choose your language before signing in. You can change it anytime from the top bar.":
        "साइन इन करण्यापूर्वी तुमची भाषा निवडा. तुम्ही नंतरही वरच्या बारमधून ती कधीही बदलू शकता.",
      "Language": "भाषा",
      "Farmer Signup": "शेतकरी नोंदणी",
      "Specialist Signup": "तज्ज्ञ नोंदणी",
      "Demo Logins": "डेमो लॉगिन",
      "Demo Farmers": "डेमो शेतकरी",
      "Demo Specialists": "डेमो तज्ज्ञ",
      "Loading demo accounts...": "डेमो खाती लोड होत आहेत...",
      "No demo accounts found.": "कोणतीही डेमो खाती आढळली नाहीत.",
      "Existing User Sign In": "विद्यमान वापरकर्ता साइन इन",
      "Back to Sign In": "साइन इन वर परत जा",
      "New here?": "नवीन आहात का?",
      "Register as Farmer": "शेतकरी म्हणून नोंदणी करा",
      "Apply as Specialist": "तज्ज्ञ म्हणून अर्ज करा",
      "Are you an agricultural specialist?": "तुम्ही कृषी तज्ज्ञ आहात का?",
      "Registering as a farmer?": "शेतकरी म्हणून नोंदणी करत आहात का?",
      "Administrator accounts cannot be registered publicly and are created through the backend CLI initialization script.":
        "प्रशासक खाती सार्वजनिकरीत्या नोंदवता येत नाहीत; ती बॅकएंड CLI स्क्रिप्टद्वारे तयार केली जातात.",
      "Your session has expired. Please sign in again.":
        "तुमचे सत्र संपले आहे. कृपया पुन्हा साइन इन करा.",
      "Please sign in to access that page.":
        "हे पृष्ठ पाहण्यासाठी कृपया साइन इन करा.",
      "Please enter both email and password.":
        "कृपया ईमेल आणि पासवर्ड दोन्ही प्रविष्ट करा.",
      "Unable to sign in.": "साइन इन करता आले नाही.",
      "Demo login failed.": "डेमो लॉगिन अयशस्वी झाले.",
      "How the Platform Supports Each Role": "हा प्लॅटफॉर्म प्रत्येक भूमिकेस कशी मदत करतो",
      "End-to-End Consultation Workflow": "संपूर्ण सल्लामसलत कार्यप्रवाह",
      "Transparent Prototype Scope": "पारदर्शक प्रोटोटाइप व्याप्ती",
      "For Farmers": "शेतकऱ्यांसाठी",
      "For Agricultural Specialists": "कृषी तज्ज्ञांसाठी",
      "For Administrators": "प्रशासकांसाठी",
      "Farmer Registration": "शेतकरी नोंदणी",
      "Create Farmer Account": "शेतकरी खाते तयार करा",
      "Agricultural Specialist Application": "कृषी तज्ज्ञ अर्ज",
      "Submit Application": "अर्ज सादर करा",
      "Submit specialist application": "तज्ज्ञ अर्ज सादर करा",
      "Submit crop-health reports, assess weather-based disease risks, and consult verified specialists.":
        "पीक-आरोग्य अहवाल सादर करा, हवामानाधारित रोग जोखीम तपासा आणि प्रमाणित तज्ज्ञांचा सल्ला घ्या.",
      "Submit crop reports with GPS or manual location, upload field evidence photos, trigger Open-Meteo weather risk assessments, open consultation cases, and exchange messages with an assigned specialist.":
        "GPS किंवा मॅन्युअल स्थानासह पीक अहवाल सादर करा, पुरावा फोटो अपलोड करा, हवामान जोखीम मूल्यांकन करा, सल्लामसलत प्रकरणे उघडा आणि तज्ज्ञांशी संवाद साधा.",
      "Apply with qualifications and supporting certificates. Once approved by an administrator, claim open consultation cases, inspect weather and risk evidence, submit structured assessments, and follow up with farmers.":
        "पात्रता व प्रमाणपत्रांसह अर्ज करा. प्रशासकाच्या मंजुरीनंतर खुली प्रकरणे स्वीकारा, हवामान व जोखीम पुरावे तपासा आणि शेतकऱ्यांना मार्गदर्शन करा.",
      "Review specialist applications and private verification documents, record approval/rejection/more-info decisions with audit history, monitor platform counts, and reassign consultation cases when needed.":
        "तज्ज्ञांचे अर्ज आणि कागदपत्रे तपासा, मंजुरी/नाकारण्याचे निर्णय नोंदवा, प्लॅटफॉर्म आकडेवारी पहा आणि आवश्यकतेनुसार प्रकरणे पुन्हा नियुक्त करा.",
      "Step 1": "टप्पा १",
      "Step 2": "टप्पा २",
      "Step 3": "टप्पा ३",
      "Step 4": "टप्पा ४",
      "Farmer reporting:": "शेतकरी अहवाल:",
      "Weather & Risk": "हवामान व जोखीम",
      "Specialist Review": "तज्ज्ञ तपासणी",
      "Ongoing Follow-Up": "पुढील पाठपुरावा",
      "Farmer records crop details, symptoms, optional whitefly check, location, and crop photo.":
        "शेतकरी पिकाचा तपशील, लक्षणे, पांढरी माशी तपासणी, स्थान आणि फोटो नोंदवतो.",
      "System fetches Open-Meteo observations and evaluates disease-specific rules with full evidence tiers.":
        "प्रणाली Open-Meteo निरीक्षणे मिळवते आणि पुराव्याच्या पातळीसह रोगनिहाय नियमांचे मूल्यांकन करते.",
      "An approved specialist atomically accepts the case, reviews evidence, and requests info or responds.":
        "प्रमाणित तज्ज्ञ प्रकरण स्वीकारतो, पुरावे तपासतो आणि माहिती मागतो किंवा प्रतिसाद देतो.",
      "Farmers and specialists exchange paginated messages while preserving all response history.":
        "शेतकरी आणि तज्ज्ञ सर्व प्रतिसाद इतिहास जपून संदेशांची देवाणघेवाण करतात.",
      "Evidence-tiered risk engine:": "पुराव्यावर आधारित जोखीम इंजिन:",
      "Weather data:": "हवामान माहिती:",
      "Human-verified specialists:": "प्रशासक-प्रमाणित तज्ज्ञ:",
      "Strict backend role-based access control ensures farmers, specialists, and administrators only view authorised records.":
        "कठोर बॅकएंड रोल-आधारित प्रवेश नियंत्रण केवळ अधिकृत नोंदीच पाहण्याची खात्री देते.",
      "Supported crops: Tomato & Soybean · Powered by FastAPI & Open-Meteo":
        "समर्थित पिके: टोमॅटो आणि सोयाबीन · FastAPI आणि Open-Meteo द्वारे समर्थित",

      // Sidebar & Navigation
      "Farmer Portal": "शेतकरी पोर्टल",
      "Specialist Portal": "तज्ज्ञ पोर्टल",
      "Administrator": "प्रशासक",
      "Overview": "आढावा",
      "Overview & Users": "आढावा आणि वापरकर्ते",
      "New Crop Report": "नवीन पीक अहवाल",
      "My Reports & Risk": "माझे अहवाल व जोखीम",
      "Consultations": "सल्लामसलत",
      "Cases Queue": "प्रकरण रांग",
      "Verification Status": "पडताळणी स्थिती",
      "Applications": "अर्ज",
      "All Cases": "सर्व प्रकरणे",
      "Logout": "लॉगआउट",
      "Tomato & Soybean Monitoring": "टोमॅटो आणि सोयाबीन निरीक्षण",
      "Consultation Directory": "सल्लामसलत निर्देशिका",
      "Platform Governance": "प्लॅटफॉर्म प्रशासन",
      "Account Verification": "खाते पडताळणी",
      "Verified Specialist Advisory": "प्रमाणित तज्ज्ञ सल्ला",

      // Roles & Statuses
      "FARMER": "शेतकरी",
      "SPECIALIST": "तज्ज्ञ",
      "ADMIN": "प्रशासक",
      "PENDING": "प्रलंबित",
      "UNDER REVIEW": "तपासणी सुरू",
      "UNDER_REVIEW": "तपासणी सुरू",
      "AI REVIEWED": "एआय तपासलेले",
      "AI_REVIEWED": "एआय तपासलेले",
      "APPROVED": "मंजूर",
      "REJECTED": "नाकारलेले",
      "MORE INFO REQUIRED": "अधिक माहिती आवश्यक",
      "MORE_INFORMATION_REQUIRED": "अधिक माहिती आवश्यक",
      "OPEN": "खुले",
      "ACCEPTED": "स्वीकारलेले",
      "WAITING FOR FARMER": "शेतकऱ्याची प्रतीक्षा",
      "WAITING_FOR_FARMER": "शेतकऱ्याची प्रतीक्षा",
      "RESPONDED": "प्रतिसाद दिला",
      "RESOLVED": "सोडवलेले",
      "CLOSED": "बंद",
      "CANCELLED": "रद्द",
      "Low": "कमी",
      "Moderate": "मध्यम",
      "Elevated": "वाढीव",
      "Insufficient Data": "अपुरी माहिती",
      "ESTABLISHED": "स्थापित",
      "PROVISIONAL": "तात्पुरते",
      "UNSUPPORTED": "असमर्थित",
      "COMPLETED": "पूर्ण",
      "FAILED": "अयशस्वी",
      "INSUFFICIENT_IMAGE": "अस्पष्ट फोटो",
      "UNSUPPORTED_CROP": "असमर्थित पीक",
      "UNABLE_TO_INTERPRET": "विश्लेषण अशक्य",

      // Buttons & Links
      "+ New Crop Report": "+ नवीन पीक अहवाल",
      "+ Submit Crop Report": "+ पीक अहवाल सादर करा",
      "Submit Report": "अहवाल सादर करा",
      "Submit Crop Report": "पीक अहवाल सादर करा",
      "Back to Reports": "अहवालांवर परत जा",
      "← Back to Cases Queue": "← प्रकरण रांगेवर परत जा",
      "Browse Open Queue": "खुली प्रकरण रांग पहा",
      "Open queue": "खुली रांग",
      "View all": "सर्व पहा",
      "View": "पहा",
      "Details": "तपशील",
      "Cancel": "रद्द करा",
      "Cancel Case": "प्रकरण रद्द करा",
      "Remove": "काढा",
      "Accept": "स्वीकारा",
      "Accept This Case": "हे प्रकरण स्वीकारा",
      "Review": "तपासा",
      "Review Specialists": "तज्ज्ञांची तपासणी करा",
      "Manage Cases": "प्रकरणे व्यवस्थापित करा",
      "Inspect": "तपासा",
      "Inspect Document": "कागदपत्र पहा",
      "View Document": "कागदपत्र पहा",
      "View Evidence Photo": "पुरावा फोटो पहा",
      "Run Risk Assessment": "जोखीम मूल्यांकन करा",
      "Refresh Weather & Re-assess": "हवामान ताजे करा आणि पुन्हा मूल्यांकन करा",
      "Request Specialist Consultation": "तज्ज्ञ सल्लामसलत विनंती करा",
      "Analyze Crop Image": "पिकाचा फोटो विश्लेषित करा",
      "Analyzing...": "विश्लेषण सुरू आहे...",
      "Send Message": "संदेश पाठवा",
      "Save Response": "प्रतिसाद जतन करा",
      "Update Status": "स्थिती अद्यतनित करा",
      "Update Case Status": "प्रकरणाची स्थिती अद्यतनित करा",
      "Record Decision": "निर्णय नोंदवा",
      "Reassign Case": "प्रकरण पुन्हा नियुक्त करा",
      "Reassign Specialist": "तज्ज्ञ पुन्हा नियुक्त करा",
      "Use Browser GPS": "ब्राउझर GPS वापरा",
      "Locating...": "स्थान शोधत आहे...",
      "Submitting report...": "अहवाल सादर होत आहे...",

      // Page Headings & Subtitles
      "Farmer Dashboard": "शेतकरी डॅशबोर्ड",
      "Live summary of your crop reports, environmental risk checks, and specialist consultations.":
        "तुमचे पीक अहवाल, पर्यावरणीय जोखीम तपासणी आणि तज्ज्ञ सल्लामसलतीचा थेट आढावा.",
      "Recent Crop Reports": "अलीकडील पीक अहवाल",
      "Recent Consultations": "अलीकडील सल्लामसलत",
      "Recent Environmental Risk Assessments": "अलीकडील पर्यावरणीय जोखीम मूल्यांकने",
      "My Crop Reports & Risk History": "माझे पीक अहवाल आणि जोखीम इतिहास",
      "My Reports & Environmental Risk": "माझे अहवाल आणि पर्यावरणीय जोखीम",
      "Review your submitted reports, private evidence photographs, Open-Meteo weather data, and evidence-tiered risk assessments.":
        "तुमचे सादर केलेले अहवाल, पुरावा फोटो, Open-Meteo हवामान डेटा आणि पुराव्यावर आधारित जोखीम मूल्यांकन पहा.",
      "New Crop-Health Report": "नवीन पीक आरोग्य अहवाल",
      "Submit Crop-Health Report": "पीक आरोग्य अहवाल सादर करा",
      "Provide crop, location, symptom, and multiple evidence photos (up to 5). Images are stored strictly for specialist review and optional AI preliminary analysis.":
        "पीक, ठिकाण, लक्षणे आणि पुराव्यासाठी जास्तीत जास्त 5 फोटो अपलोड करा. फोटो तज्ज्ञ तपासणीसाठी व प्राथमिक एआय निरीक्षणासाठी जतन केले जातील.",
      "My Consultation Cases": "माझी सल्लामसलत प्रकरणे",
      "Track assigned specialists, read verified specialist guidance, and exchange messages.":
        "नियुक्त तज्ज्ञांचा मागोवा घ्या, प्रमाणित मार्गदर्शन वाचा आणि संदेश पाठवा.",
      "Specialist Dashboard": "तज्ज्ञ डॅशबोर्ड",
      "Specialist Overview": "तज्ज्ञ आढावा",
      "Only approved specialists may view and accept farmer cases. Acceptance is atomic to prevent duplicate claims.":
        "फक्त मंजूर तज्ज्ञच शेतकऱ्यांची प्रकरणे पाहू आणि स्वीकारू शकतात.",
      "Available Open Cases": "उपलब्ध खुली प्रकरणे",
      "Available OPEN Cases": "उपलब्ध खुली प्रकरणे",
      "My Assigned Cases": "मला नियुक्त प्रकरणे",
      "Consultation Queue & Assigned Cases": "सल्लामसलत रांग आणि नियुक्त प्रकरणे",
      "Review open farmer consultations and manage your assigned cases.":
        "शेतकऱ्यांची खुली प्रकरणे पहा आणि तुमच्याकडील प्रकरणे व्यवस्थापित करा.",
      "Specialist Case Review": "तज्ज्ञ प्रकरण तपासणी",
      "Specialist Consultations": "तज्ज्ञ सल्लामसलत",
      "Specialist Verification Status": "तज्ज्ञ पडताळणी स्थिती",
      "Review your credential submission and administrator verification status.":
        "तुमची पात्रता माहिती आणि प्रशासक पडताळणी स्थिती पहा.",
      "Administrator Dashboard": "प्रशासक डॅशबोर्ड",
      "Platform Overview": "प्लॅटफॉर्म आढावा",
      "Live platform statistics and registered user directory.":
        "प्लॅटफॉर्मची थेट आकडेवारी आणि नोंदणीकृत वापरकर्ता यादी.",
      "Users Directory": "वापरकर्ता यादी",
      "Specialists by Status": "स्थितीनुसार तज्ज्ञ",
      "Cases by Status": "स्थितीनुसार प्रकरणे",
      "Specialist Applications & Verification": "तज्ज्ञांचे अर्ज आणि पडताळणी",
      "Specialist Verification Review": "तज्ज्ञ पडताळणी तपासणी",
      "Inspect submitted qualification documents and record human administrator verification decisions.":
        "सादर केलेली पात्रता कागदपत्रे तपासा आणि प्रशासक पडताळणी निर्णय नोंदवा.",
      "Consultation Case Management": "सल्लामसलत प्रकरण व्यवस्थापन",
      "Consultation Cases": "सल्लामसलत प्रकरणे",
      "Monitor case progress, inspect evidence, reassign approved specialists, and review audit history.":
        "प्रकरणांची प्रगती पहा, पुरावे तपासा, तज्ज्ञ पुन्हा नियुक्त करा आणि इतिहास पहा.",
      "All Consultation Cases": "सर्व सल्लामसलत प्रकरणे",

      // Form Labels & Options
      "1. Crop Information": "१. पिकाची माहिती",
      "2. Farm Location": "२. शेताचे ठिकाण",
      "3. Observations & Evidence Photos": "३. लक्षणे आणि पिकाचे फोटो",
      "Full Name": "पूर्ण नाव",
      "Email Address": "ईमेल पत्ता",
      "Phone Number": "फोन नंबर",
      "Password": "पासवर्ड",
      "Confirm Password": "पासवर्डची पुष्टी करा",
      "Educational Qualification": "शैक्षणिक पात्रता",
      "Institution / University": "संस्था / विद्यापीठ",
      "Area of Specialisation": "विशेषज्ञतेचे क्षेत्र",
      "Years of Experience": "अनुभवाची वर्षे",
      "Certificate / Registration ID": "प्रमाणपत्र / नोंदणी क्रमांक",
      "Additional Professional Details (optional)": "अतिरिक्त व्यावसायिक तपशील (ऐच्छिक)",
      "Supporting Qualification Document": "पात्रता प्रमाणपत्र कागदपत्र",
      "Crop Type": "पिकाचा प्रकार",
      "Crop Variety (optional)": "पिकाची जात (ऐच्छिक)",
      "Sowing / Transplanting Date": "पेरणी / लागवड तारीख",
      "Crop Age (days)": "पिकाचे वय (दिवस)",
      "I confirm this crop age is accurate": "हे पिकाचे वय अचूक असल्याची मी खात्री देतो",
      "Current Growth Stage": "सध्याची वाढीची अवस्था",
      "Soil Type (manual entry)": "मातीचा प्रकार (मॅन्युअल नोंद)",
      "GPS does not automatically determine soil type.":
        "GPS आपोआप मातीचा प्रकार ओळखत नाही.",
      "Or enter coordinates manually for Open-Meteo weather retrieval.":
        "किंवा Open-Meteo हवामान माहितीसाठी निर्देशांक मॅन्युअल प्रविष्ट करा.",
      "Latitude (-90 to 90)": "अक्षांश (-90 ते 90)",
      "Longitude (-180 to 180)": "रेखांश (-180 ते 180)",
      "Village / Plot Label": "गाव / शेत खूण",
      "District": "जिल्हा",
      "State": "राज्य",
      "Symptom Description": "लक्षणांचे वर्णन",
      "Date Symptoms First Noticed": "लक्षणे पहिल्यांदा दिसल्याची तारीख",
      "Whitefly Observed?": "पांढरी माशी दिसली का?",
      "Not sure / Not checked": "माहित नाही / तपासले नाही",
      "Yes — whiteflies observed": "होय — पांढरी माशी दिसली",
      "No — inspected and not observed": "नाही — तपासले असता दिसली नाही",
      "Optional pest observation field.": "ऐच्छिक कीड निरीक्षण रकाना.",
      "Pest Observations (optional)": "कीड निरीक्षण (ऐच्छिक)",
      "Additional Observations (optional)": "अतिरिक्त माहिती (ऐच्छिक)",
      "Crop Evidence Photographs (up to 5, optional)":
        "पिकाचे पुरावा फोटो (जास्तीत जास्त 5, ऐच्छिक)",
      "JPG, JPEG, PNG, or WEBP. Max 5 files, 5 MB each. Select multiple files at once or add more.":
        "JPG, JPEG, PNG, किंवा WEBP. कमाल 5 फोटो, प्रत्येकी 5 MB.",
      "Tomato": "टोमॅटो",
      "Soybean": "सोयाबीन",
      "Potato": "बटाटा",
      "Grape": "द्राक्ष",
      "Maize": "मका",
      "Rice": "भात (तांदूळ)",
      "6-Crop Health Monitoring": "६ पिकांचे आरोग्य निरीक्षण",
      "4. Soil & Pre-Sowing Fertilizer Information (Optional)": "४. माती आणि पेरणीपूर्वीच्या खतांची माहिती (ऐच्छिक)",
      "Soil pH (Optional)": "मातीचा pH (ऐच्छिक)",
      "Soil pH Source (Optional)": "मातीचा pH स्रोत (ऐच्छिक)",
      "Soil Test Date (Optional)": "माती परीक्षण तारीख (ऐच्छिक)",
      "Fertilizers Applied Before Sowing (Optional)": "पेरणीपूर्वी वापरलेली खते (ऐच्छिक)",
      "+ Add Fertilizer Entry": "+ खत नोंद जोडा",
      "Remove Entry": "नोंद काढा",
      "All Crops": "सर्व पिके",
      "All Roles": "सर्व भूमिका",
      "All Statuses": "सर्व स्थिती",
      "Min 8 chars with uppercase, lowercase, number, and special character.":
        "किमान 8 अक्षरे: मोठे अक्षर, छोटे अक्षर, अंक आणि विशेष चिन्ह.",
      "Min 8 chars: uppercase, lowercase, digit, special character.":
        "किमान 8 अक्षरे: मोठे अक्षर, छोटे अक्षर, अंक आणि विशेष चिन्ह.",
      "Allowed: PDF, JPG, JPEG, PNG, WEBP. Max size: 5 MB. Stored privately for authorised administrator review only.":
        "परवानगी: PDF, JPG, JPEG, PNG, WEBP. कमाल आकार: 5 MB. केवळ प्रशासक तपासणीसाठी सुरक्षितपणे जतन.",
      "Human administrator verification is required before you can view farmer consultation cases. Signing in while unapproved will display your verification status.":
        "शेतकऱ्यांची प्रकरणे पाहण्यापूर्वी प्रशासक पडताळणी आवश्यक आहे.",

      // Table headers & dynamic section headings
      "Report": "अहवाल",
      "Case": "प्रकरण",
      "Crop": "पीक",
      "Disease": "रोग",
      "Environmental Risk": "पर्यावरणीय जोखीम",
      "Assessed": "मूल्यांकन दिनांक",
      "Location": "स्थान",
      "Stage": "अवस्था",
      "Status": "स्थिती",
      "Priority": "प्राधान्य",
      "Photo": "फोटो",
      "Created": "तयार केले",
      "Updated": "अद्यतनित",
      "Submitted": "सादर केले",
      "Joined": "सामील झाले",
      "Uploaded": "अपलोड केले",
      "Actions": "कृती",
      "ID": "आयडी",
      "Name": "नाव",
      "Email": "ईमेल",
      "Role": "भूमिका",
      "Applicant": "अर्जदार",
      "Qualification": "पात्रता",
      "Institution": "संस्था",
      "Verification": "पडताळणी",
      "Farmer": "शेतकरी",
      "Assigned Spec": "नियुक्त तज्ज्ञ",
      "Assigned Specialist": "नियुक्त तज्ज्ञ",
      "Approved Specialist": "मंजूर तज्ज्ञ",
      "Document": "कागदपत्र",
      "Filename": "फाइलचे नाव",
      "Type": "प्रकार",
      "Size": "आकार",
      "Notes": "नोंदी",
      "Notes (optional)": "नोंदी (ऐच्छिक)",
      "Profile": "प्रोफाइल",
      "Reason": "कारण",
      "Reason:": "कारण:",
      "Remarks:": "शेरा:",
      "Observations": "निरीक्षणे",
      "Observations:": "निरीक्षणे:",
      "Preliminary Assessment": "प्राथमिक मूल्यांकन",
      "Preliminary Assessment:": "प्राथमिक मूल्यांकन:",
      "Recommendations": "शिफारसी",
      "Recommendations:": "शिफारसी:",
      "Follow-Up Instructions": "पुढील सूचना",
      "Follow-Up Instructions:": "पुढील सूचना:",
      "Follow-Up:": "पुढील सूचना:",
      "Info Requested:": "मागितलेली माहिती:",
      "Additional Information Requested:": "मागितलेली अतिरिक्त माहिती:",
      "Additional Info Requested (optional — sets status to WAITING_FOR_FARMER)":
        "अतिरिक्त माहितीची विनंती (ऐच्छिक)",
      "Administrator Remarks:": "प्रशासक शेरा:",
      "Current Admin Notes:": "सध्याच्या प्रशासक नोंदी:",
      "Internal Remarks (optional)": "अंतर्गत शेरा (ऐच्छिक)",
      "Decision / New Status": "निर्णय / नवीन स्थिती",
      "New Valid Status": "नवीन वैध स्थिती",
      "Next Valid Status": "पुढील वैध स्थिती",
      "Reassignment Notes": "पुर्ननियुक्ती नोंदी",
      "Admin Status Override": "प्रशासक स्थिती बदल",
      "AI Preliminary Image Analysis": "एआय प्राथमिक फोटो विश्लेषण",
      "AI Preliminary Observations (Read-Only)": "एआय प्राथमिक निरीक्षणे (केवळ वाचण्यासाठी)",
      "AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS":
        "एआय प्राथमिक विश्लेषण – हे निश्चित निदान नाही",
      "Gemini AI Analysis Oversight": "Gemini एआय विश्लेषण निरीक्षण",
      "AI Analysis Configuration": "एआय विश्लेषण कॉन्फिगरेशन",
      "Implementation Status": "अंमलबजावणी स्थिती",
      "Component": "घटक",
      "Gemini Demo Mode": "Gemini डेमो मोड",
      "CNN / YOLO Development Mode": "CNN / YOLO विकास मोड",
      "IMPLEMENTED": "कार्यान्वित",
      "Implemented": "कार्यान्वित",
      "UNDER DEVELOPMENT": "विकसनाधीन",
      "NOT IMPLEMENTED": "कार्यान्वित नाही",
      "Not implemented": "कार्यान्वित नाही",
      "Pending": "प्रलंबित",
      "ACTIVE": "सक्रिय",
      "Currently Active": "सध्या सक्रिय",
      "Confirm Switch": "बदलाची पुष्टी करा",
      "AI ANALYSIS — GEMINI DEMO MODE": "एआय विश्लेषण — Gemini डेमो मोड",
      "CUSTOM ML MODEL — UNDER DEVELOPMENT": "कस्टम ML मॉडेल — विकसनाधीन",
      "Custom ML Model Status": "कस्टम ML मॉडेल स्थिती",
      "Unavailable — Under Development": "अनुपलब्ध — विकसनाधीन",
      "Gemini image understanding": "Gemini फोटो आकलन",
      "Gemini API integration": "Gemini API एकत्रीकरण",
      "Image quality checking": "फोटो गुणवत्ता तपासणी",
      "Rule-based environmental risk engine": "नियमाधारित पर्यावरणीय जोखीम इंजिन",
      "CNN disease classification": "CNN रोग वर्गीकरण",
      "YOLO object detection": "YOLO ऑब्जेक्ट डिटेक्शन",
      "Custom dataset training": "कस्टम डेटासेट प्रशिक्षण",
      "CNN/YOLO integration": "CNN/YOLO एकत्रीकरण",
      "Environmental Risk Assessment (Evidence-Tiered)":
        "पर्यावरणीय जोखीम मूल्यांकन (पुराव्यावर आधारित)",
      "Environmental Risk Assessments": "पर्यावरणीय जोखीम मूल्यांकने",
      "Weather Observations (Open-Meteo)": "हवामान निरीक्षणे (Open-Meteo)",
      "Weather & Risk Summary": "हवामान व जोखीम सारांश",
      "Verified Specialist Assessments": "प्रमाणित तज्ज्ञ मूल्यांकने",
      "Submit Specialist Response": "तज्ज्ञ प्रतिसाद सादर करा",
      "Reply to Farmer": "शेतकऱ्याला उत्तर द्या",
      "Send a follow-up message": "पुढील संदेश पाठवा",
      "Attach Crop Photograph (optional follow-up photo)":
        "पिकाचा फोटो जोडा (ऐच्छिक)",
      "Submitted Professional Profile": "सादर केलेली व्यावसायिक माहिती",
      "Supporting Documents (Private)": "पात्रता कागदपत्रे (खाजगी)",
      "Uploaded Qualification Documents": "अपलोड केलेली पात्रता कागदपत्रे",
      "Human Administrator Verification Decision": "प्रशासक पडताळणी निर्णय",
      "Verification Audit History": "पडताळणी इतिहास",
      "Assignment & Status History": "नियुक्ती आणि स्थिती इतिहास",
      "Case History": "प्रकरण इतिहास",

      // Empty states & hints
      "No crop reports yet.": "अद्याप कोणतेही पीक अहवाल नाहीत.",
      "You have not submitted any crop reports yet.": "तुम्ही अद्याप कोणतेही पीक अहवाल सादर केलेले नाहीत.",
      "No consultation cases yet.": "अद्याप कोणतीही सल्लामसलत प्रकरणे नाहीत.",
      "No consultation cases yet. Open a report to request specialist review.":
        "अद्याप कोणतीही सल्लामसलत प्रकरणे नाहीत. तज्ज्ञ सल्ल्यासाठी अहवाल उघडा.",
      "No consultation cases match these filters.": "या फिल्टरनुसार कोणतीही प्रकरणे आढळली नाहीत.",
      "No environmental risk assessments generated yet. Open a crop report and run an Open-Meteo assessment.":
        "अद्याप पर्यावरणीय जोखीम मूल्यांकन केलेले नाही. अहवाल उघडून मूल्यांकन करा.",
      "No risk assessment has been run for this report yet.":
        "या अहवालासाठी अद्याप जोखीम मूल्यांकन केलेले नाही.",
      "No AI preliminary image analysis has been requested for this report.":
        "या अहवालासाठी अद्याप एआय फोटो विश्लेषण मागितलेले नाही.",
      "No messages yet.": "अद्याप कोणतेही संदेश नाहीत.",
      "No open cases currently in the queue.": "सध्या कोणतीही खुली प्रकरणे नाहीत.",
      "No unassigned OPEN cases match this filter.": "या फिल्टरनुसार कोणतीही खुली प्रकरणे नाहीत.",
      "No assigned cases match this filter.": "या फिल्टरनुसार कोणतीही नियुक्त प्रकरणे नाहीत.",
      "No cases assigned to you yet.": "तुम्हाला अद्याप कोणतीही प्रकरणे नियुक्त केलेली नाहीत.",
      "No specialist applications match this filter.": "या फिल्टरनुसार कोणतेही तज्ज्ञ अर्ज आढळले नाहीत.",
      "No specialist responses recorded yet.": "अद्याप तज्ज्ञ प्रतिसाद नोंदवलेला नाही.",
      "No specialist responses yet.": "अद्याप तज्ज्ञ प्रतिसाद नाही.",
      "No users found for this role filter.": "या भूमिकेनुसार कोणतेही वापरकर्ते आढळले नाहीत.",
      "Environmental risk reflects weather suitability only — not a confirmed disease diagnosis or probability.":
        "पर्यावरणीय जोखीम फक्त हवामानाची अनुकूलता दर्शवते — हे निश्चित रोगनिदान नाही.",

      // Common Placeholders
      "you@example.com": "you@example.com",
      "Enter your password": "तुमचा पासवर्ड प्रविष्ट करा",
      "Auto-filled from date": "तारखेवरून आपोआप भरले जाईल",
      "e.g., Arka Rakshak / JS 335": "उदा., अर्का रक्षक / JS 335",
      "e.g., Vegetative, Flowering, Fruiting, Pod fill": "उदा., वाढीची अवस्था, फुलोरा, फळधारणा",
      "e.g., Black cotton, Loamy, Red clay": "उदा., काळी कसदार, गाळाची, तांबडी माती",
      "e.g., North Plot, Baramati": "उदा., उत्तर शेत, बारामती",
      "e.g., Pune": "उदा., पुणे",
      "e.g., Maharashtra": "उदा., महाराष्ट्र",
      "Describe leaf spots, yellowing, wilting, distribution across lower/upper canopy...":
        "पानांवरील ठिपके, पिवळेपणा, कोमेजणे इत्यादी लक्षणांचे वर्णन करा...",
      "Describe any insects or vectors noticed on leaf undersides...":
        "पानांच्या खाली कोणतेही कीटक किंवा पांढरी माशी दिसल्यास वर्णन करा...",
      "Irrigation type, recent spray history, morning dew, nearby affected plots...":
        "सिंचन पद्धत, मागील फवारणी, दवबिंदू, शेजारील शेतातील परिस्थिती...",
    },
    hi: {
      // Brand, titles, auth & landing
      "AgriField — Crop Health & Specialist Consultation Platform":
        "AgriField — फसल स्वास्थ्य एवं विशेषज्ञ परामर्श प्लेटफ़ॉर्म",
      "Sign In — AgriField": "साइन इन — AgriField",
      "Farmer Registration — AgriField": "किसान पंजीकरण — AgriField",
      "Specialist Registration — AgriField": "विशेषज्ञ पंजीकरण — AgriField",
      "Farmer Dashboard — AgriField": "किसान डैशबोर्ड — AgriField",
      "My Reports & Risk — AgriField": "मेरी रिपोर्ट और जोखिम — AgriField",
      "Submit Crop Report — AgriField": "फसल रिपोर्ट सबमिट करें — AgriField",
      "Consultations — AgriField": "परामर्श — AgriField",
      "Specialist Dashboard — AgriField": "विशेषज्ञ डैशबोर्ड — AgriField",
      "Cases Queue — AgriField": "केस कतार — AgriField",
      "Case Review — AgriField": "केस समीक्षा — AgriField",
      "Verification Status — AgriField": "सत्यापन स्थिति — AgriField",
      "Admin Dashboard — AgriField": "एडमिन डैशबोर्ड — AgriField",
      "Specialist Review — AgriField": "विशेषज्ञ समीक्षा — AgriField",
      "Case Management — AgriField": "केस प्रबंधन — AgriField",
      "Crop Health Monitoring & Consultation": "फसल स्वास्थ्य निगरानी एवं परामर्श",
      "Connect farmers with evidence-based weather risk screening and verified agricultural specialists.":
        "साक्ष्य-आधारित मौसम जोखिम जांच और प्रमाणित कृषि विशेषज्ञों से किसानों को जोड़ें।",
      "Submit structured crop-health reports for Tomato and Soybean, retrieve real Open-Meteo weather observations, review transparent rule-based environmental risk assessments, and collaborate directly with administrator-verified specialists.":
        "टमाटर और सोयाबीन के लिए फसल स्वास्थ्य रिपोर्ट सबमिट करें, Open-Meteo मौसम डेटा प्राप्त करें, पारदर्शी पर्यावरणीय जोखिम मूल्यांकन देखें और सत्यापित विशेषज्ञों से सीधे संवाद करें।",
      "Sign In": "साइन इन",
      "Signing in...": "साइन इन हो रहा है...",
      "Sign in to AgriField": "AgriField में साइन इन करें",
      "Access your farmer, specialist, or administrator dashboard.":
        "अपना किसान, विशेषज्ञ या एडमिन डैशबोर्ड खोलें।",
      "Preferred Language": "पसंदीदा भाषा",
      "Choose your language before signing in. You can change it anytime from the top bar.":
        "साइन इन करने से पहले अपनी भाषा चुनें। आप इसे कभी भी ऊपर के बार से बदल सकते हैं।",
      "Language": "भाषा",
      "Farmer Signup": "किसान पंजीकरण",
      "Specialist Signup": "विशेषज्ञ पंजीकरण",
      "Demo Logins": "डेमो लॉगिन",
      "Demo Farmers": "डेमो किसान",
      "Demo Specialists": "डेमो विशेषज्ञ",
      "Loading demo accounts...": "डेमो खाते लोड हो रहे हैं...",
      "No demo accounts found.": "कोई डेमो खाता नहीं मिला।",
      "Existing User Sign In": "मौजूदा उपयोगकर्ता साइन इन",
      "Back to Sign In": "साइन इन पर वापस जाएं",
      "New here?": "नए उपयोगकर्ता हैं?",
      "Register as Farmer": "किसान के रूप में पंजीकरण करें",
      "Apply as Specialist": "विशेषज्ञ के रूप में आवेदन करें",
      "Are you an agricultural specialist?": "क्या आप कृषि विशेषज्ञ हैं?",
      "Registering as a farmer?": "क्या आप किसान के रूप में पंजीकरण कर रहे हैं?",
      "Administrator accounts cannot be registered publicly and are created through the backend CLI initialization script.":
        "एडमिन खाते सार्वजनिक रूप से पंजीकृत नहीं किए जा सकते; वे बैकएंड CLI स्क्रिप्ट द्वारा बनाए जाते हैं।",
      "Your session has expired. Please sign in again.":
        "आपका सत्र समाप्त हो गया है। कृपया पुनः साइन इन करें।",
      "Please sign in to access that page.":
        "इस पृष्ठ को देखने के लिए कृपया साइन इन करें।",
      "Please enter both email and password.":
        "कृपया ईमेल और पासवर्ड दोनों दर्ज करें।",
      "Unable to sign in.": "साइन इन करने में असमर्थ।",
      "Demo login failed.": "डेमो लॉगिन विफल रहा।",
      "How the Platform Supports Each Role": "यह प्लेटफ़ॉर्म हर भूमिका की कैसे मदद करता है",
      "End-to-End Consultation Workflow": "संपूर्ण परामर्श कार्यप्रवाह",
      "Transparent Prototype Scope": "पारदर्शी प्रोटोटाइप दायरा",
      "For Farmers": "किसानों के लिए",
      "For Agricultural Specialists": "कृषि विशेषज्ञों के लिए",
      "For Administrators": "प्रशासकों के लिए",
      "Farmer Registration": "किसान पंजीकरण",
      "Create Farmer Account": "किसान खाता बनाएं",
      "Agricultural Specialist Application": "कृषि विशेषज्ञ आवेदन",
      "Submit Application": "आवेदन सबमिट करें",
      "Submit specialist application": "विशेषज्ञ आवेदन सबमिट करें",
      "Submit crop-health reports, assess weather-based disease risks, and consult verified specialists.":
        "फसल स्वास्थ्य रिपोर्ट सबमिट करें, मौसम आधारित रोग जोखिम जांचें और प्रमाणित विशेषज्ञों से परामर्श लें।",
      "Submit crop reports with GPS or manual location, upload field evidence photos, trigger Open-Meteo weather risk assessments, open consultation cases, and exchange messages with an assigned specialist.":
        "GPS या मैन्युअल स्थान के साथ फसल रिपोर्ट सबमिट करें, फ़ोटो अपलोड करें, मौसम जोखिम मूल्यांकन करें, परामर्श केस खोलें और विशेषज्ञ से संवाद करें।",
      "Apply with qualifications and supporting certificates. Once approved by an administrator, claim open consultation cases, inspect weather and risk evidence, submit structured assessments, and follow up with farmers.":
        "योग्यता और प्रमाणपत्रों के साथ आवेदन करें। एडमिन की मंजूरी के बाद खुले केस स्वीकार करें, मौसम व जोखिम साक्ष्य जांचें और किसानों का मार्गदर्शन करें।",
      "Review specialist applications and private verification documents, record approval/rejection/more-info decisions with audit history, monitor platform counts, and reassign consultation cases when needed.":
        "विशेषज्ञ आवेदनों और दस्तावेजों की समीक्षा करें, मंजूरी/अस्वीकृति निर्णय दर्ज करें, प्लेटफ़ॉर्म आंकड़े देखें और आवश्यकतानुसार केस पुनः आवंटित करें।",
      "Step 1": "चरण 1",
      "Step 2": "चरण 2",
      "Step 3": "चरण 3",
      "Step 4": "चरण 4",
      "Farmer reporting:": "किसान रिपोर्ट:",
      "Weather & Risk": "मौसम और जोखिम",
      "Specialist Review": "विशेषज्ञ समीक्षा",
      "Ongoing Follow-Up": "फॉलो-अप",
      "Farmer records crop details, symptoms, optional whitefly check, location, and crop photo.":
        "किसान फसल का विवरण, लक्षण, सफ़ेद मक्खी जांच, स्थान और फ़ोटो दर्ज करता है।",
      "System fetches Open-Meteo observations and evaluates disease-specific rules with full evidence tiers.":
        "सिस्टम Open-Meteo डेटा लाता है और साक्ष्य स्तरों के साथ रोग-विशिष्ट नियमों का मूल्यांकन करता है।",
      "An approved specialist atomically accepts the case, reviews evidence, and requests info or responds.":
        "प्रमाणित विशेषज्ञ केस स्वीकार करता है, साक्ष्य देखता है और जानकारी मांगता है या उत्तर देता है।",
      "Farmers and specialists exchange paginated messages while preserving all response history.":
        "किसान और विशेषज्ञ पूरा इतिहास सहेजते हुए संदेशों का आदान-प्रदान करते हैं।",
      "Evidence-tiered risk engine:": "साक्ष्य-आधारित जोखिम इंजन:",
      "Weather data:": "मौसम डेटा:",
      "Human-verified specialists:": "एडमिन-सत्यापित विशेषज्ञ:",
      "Strict backend role-based access control ensures farmers, specialists, and administrators only view authorised records.":
        "सख्त बैकएंड भूमिका-आधारित नियंत्रण केवल अधिकृत रिकॉर्ड देखने की अनुमति देता है।",
      "Supported crops: Tomato & Soybean · Powered by FastAPI & Open-Meteo":
        "समर्थित फसलें: टमाटर और सोयाबीन · FastAPI और Open-Meteo द्वारा संचालित",

      // Sidebar & Navigation
      "Farmer Portal": "किसान पोर्टल",
      "Specialist Portal": "विशेषज्ञ पोर्टल",
      "Administrator": "प्रशासक",
      "Overview": "अवलोकन",
      "Overview & Users": "अवलोकन और उपयोगकर्ता",
      "New Crop Report": "नई फसल रिपोर्ट",
      "My Reports & Risk": "मेरी रिपोर्ट व जोखिम",
      "Consultations": "परामर्श",
      "Cases Queue": "केस कतार",
      "Verification Status": "सत्यापन स्थिति",
      "Applications": "आवेदन",
      "All Cases": "सभी केस",
      "Logout": "लॉगआउट",
      "Tomato & Soybean Monitoring": "टमाटर और सोयाबीन निगरानी",
      "Consultation Directory": "परामर्श निर्देशिका",
      "Platform Governance": "प्लेटफ़ॉर्म शासन",
      "Account Verification": "खाता सत्यापन",
      "Verified Specialist Advisory": "सत्यापित विशेषज्ञ सलाह",

      // Roles & Statuses
      "FARMER": "किसान",
      "SPECIALIST": "विशेषज्ञ",
      "ADMIN": "एडमिन",
      "PENDING": "लंबित",
      "UNDER REVIEW": "समीक्षाधीन",
      "UNDER_REVIEW": "समीक्षाधीन",
      "AI REVIEWED": "एआई समीक्षित",
      "AI_REVIEWED": "एआई समीक्षित",
      "APPROVED": "स्वीकृत",
      "REJECTED": "अस्वीकृत",
      "MORE INFO REQUIRED": "अधिक जानकारी आवश्यक",
      "MORE_INFORMATION_REQUIRED": "अधिक जानकारी आवश्यक",
      "OPEN": "खुला",
      "ACCEPTED": "स्वीकार किया गया",
      "WAITING FOR FARMER": "किसान की प्रतीक्षा",
      "WAITING_FOR_FARMER": "किसान की प्रतीक्षा",
      "RESPONDED": "उत्तर दिया गया",
      "RESOLVED": "हल किया गया",
      "CLOSED": "बंद",
      "CANCELLED": "रद्द",
      "Low": "कम",
      "Moderate": "मध्यम",
      "Elevated": "उच्च",
      "Insufficient Data": "अपर्याप्त डेटा",
      "ESTABLISHED": "स्थापित",
      "PROVISIONAL": "अस्थायी",
      "UNSUPPORTED": "असमर्थित",
      "COMPLETED": "पूर्ण",
      "FAILED": "विफल",
      "INSUFFICIENT_IMAGE": "अपर्याप्त छवि",
      "UNSUPPORTED_CROP": "असमर्थित फसल",
      "UNABLE_TO_INTERPRET": "विश्लेषण असंभव",

      // Buttons & Links
      "+ New Crop Report": "+ नई फसल रिपोर्ट",
      "+ Submit Crop Report": "+ फसल रिपोर्ट सबमिट करें",
      "Submit Report": "रिपोर्ट सबमिट करें",
      "Submit Crop Report": "फसल रिपोर्ट सबमिट करें",
      "Back to Reports": "रिपोर्ट पर वापस जाएं",
      "← Back to Cases Queue": "← केस कतार पर वापस जाएं",
      "Browse Open Queue": "खुली केस कतार देखें",
      "Open queue": "खुली कतार",
      "View all": "सभी देखें",
      "View": "देखें",
      "Details": "विवरण",
      "Cancel": "रद्द करें",
      "Cancel Case": "केस रद्द करें",
      "Remove": "हटाएं",
      "Accept": "स्वीकार करें",
      "Accept This Case": "यह केस स्वीकार करें",
      "Review": "समीक्षा करें",
      "Review Specialists": "विशेषज्ञों की समीक्षा करें",
      "Manage Cases": "केस प्रबंधित करें",
      "Inspect": "जांच करें",
      "Inspect Document": "दस्तावेज़ देखें",
      "View Document": "दस्तावेज़ देखें",
      "View Evidence Photo": "साक्ष्य फ़ोटो देखें",
      "Run Risk Assessment": "जोखिम मूल्यांकन करें",
      "Refresh Weather & Re-assess": "मौसम ताज़ा करें और फिर से मूल्यांकन करें",
      "Request Specialist Consultation": "विशेषज्ञ परामर्श का अनुरोध करें",
      "Analyze Crop Image": "फसल छवि का विश्लेषण करें",
      "Analyzing...": "विश्लेषण हो रहा है...",
      "Send Message": "संदेश भेजें",
      "Save Response": "प्रतिक्रिया सहेजें",
      "Update Status": "स्थिति अपडेट करें",
      "Update Case Status": "केस स्थिति अपडेट करें",
      "Record Decision": "निर्णय दर्ज करें",
      "Reassign Case": "केस पुनः आवंटित करें",
      "Reassign Specialist": "विशेषज्ञ पुनः आवंटित करें",
      "Use Browser GPS": "ब्राउज़र GPS उपयोग करें",
      "Locating...": "स्थान खोज रहे हैं...",
      "Submitting report...": "रिपोर्ट सबमिट हो रही है...",

      // Page Headings & Subtitles
      "Farmer Dashboard": "किसान डैशबोर्ड",
      "Live summary of your crop reports, environmental risk checks, and specialist consultations.":
        "आपकी फसल रिपोर्ट, पर्यावरणीय जोखिम जांच और विशेषज्ञ परामर्श का लाइव सारांश।",
      "Recent Crop Reports": "हाल की फसल रिपोर्ट",
      "Recent Consultations": "हाल के परामर्श",
      "Recent Environmental Risk Assessments": "हाल के पर्यावरणीय जोखिम मूल्यांकन",
      "My Crop Reports & Risk History": "मेरी फसल रिपोर्ट और जोखिम इतिहास",
      "My Reports & Environmental Risk": "मेरी रिपोर्ट और पर्यावरणीय जोखिम",
      "Review your submitted reports, private evidence photographs, Open-Meteo weather data, and evidence-tiered risk assessments.":
        "अपनी सबमिट रिपोर्ट, फ़ोटो, Open-Meteo मौसम डेटा और साक्ष्य-आधारित जोखिम मूल्यांकन देखें।",
      "New Crop-Health Report": "नई फसल स्वास्थ्य रिपोर्ट",
      "Submit Crop-Health Report": "फसल स्वास्थ्य रिपोर्ट सबमिट करें",
      "Provide crop, location, symptom, and multiple evidence photos (up to 5). Images are stored strictly for specialist review and optional AI preliminary analysis.":
        "फसल, स्थान, लक्षण और साक्ष्य के लिए अधिकतम 5 फ़ोटो अपलोड करें। फ़ोटो विशेषज्ञ समीक्षा और प्राथमिक एआई विश्लेषण के लिए सहेजी जाती हैं।",
      "My Consultation Cases": "मेरे परामर्श केस",
      "Track assigned specialists, read verified specialist guidance, and exchange messages.":
        "नियुक्त विशेषज्ञों को ट्रैक करें, सत्यापित सलाह पढ़ें और संदेश भेजें।",
      "Specialist Dashboard": "विशेषज्ञ डैशबोर्ड",
      "Specialist Overview": "विशेषज्ञ अवलोकन",
      "Only approved specialists may view and accept farmer cases. Acceptance is atomic to prevent duplicate claims.":
        "केवल स्वीकृत विशेषज्ञ ही किसान के केस देख और स्वीकार कर सकते हैं।",
      "Available Open Cases": "उपलब्ध खुले केस",
      "Available OPEN Cases": "उपलब्ध खुले केस",
      "My Assigned Cases": "मेरे आवंटित केस",
      "Consultation Queue & Assigned Cases": "परामर्श कतार और आवंटित केस",
      "Review open farmer consultations and manage your assigned cases.":
        "किसानों के खुले परामर्श देखें और अपने आवंटित केस प्रबंधित करें।",
      "Specialist Case Review": "विशेषज्ञ केस समीक्षा",
      "Specialist Consultations": "विशेषज्ञ परामर्श",
      "Specialist Verification Status": "विशेषज्ञ सत्यापन स्थिति",
      "Review your credential submission and administrator verification status.":
        "अपनी योग्यता जानकारी और एडमिन सत्यापन स्थिति देखें।",
      "Administrator Dashboard": "एडमिन डैशबोर्ड",
      "Platform Overview": "प्लेटफ़ॉर्म अवलोकन",
      "Live platform statistics and registered user directory.":
        "लाइव प्लेटफ़ॉर्म आंकड़े और पंजीकृत उपयोगकर्ता सूची।",
      "Users Directory": "उपयोगकर्ता सूची",
      "Specialists by Status": "स्थिति अनुसार विशेषज्ञ",
      "Cases by Status": "स्थिति अनुसार केस",
      "Specialist Applications & Verification": "विशेषज्ञ आवेदन एवं सत्यापन",
      "Specialist Verification Review": "विशेषज्ञ सत्यापन समीक्षा",
      "Inspect submitted qualification documents and record human administrator verification decisions.":
        "सबमिट किए गए योग्यता दस्तावेज़ जांचें और एडमिन सत्यापन निर्णय दर्ज करें।",
      "Consultation Case Management": "परामर्श केस प्रबंधन",
      "Consultation Cases": "परामर्श केस",
      "Monitor case progress, inspect evidence, reassign approved specialists, and review audit history.":
        "केस प्रगति देखें, साक्ष्य जांचें, विशेषज्ञ पुनः आवंटित करें और इतिहास देखें।",
      "All Consultation Cases": "सभी परामर्श केस",

      // Form Labels & Options
      "1. Crop Information": "1. फसल की जानकारी",
      "2. Farm Location": "2. खेत का स्थान",
      "3. Observations & Evidence Photos": "3. लक्षण और फसल फ़ोटो",
      "Full Name": "पूरा नाम",
      "Email Address": "ईमेल पता",
      "Phone Number": "फ़ोन नंबर",
      "Password": "पासवर्ड",
      "Confirm Password": "पासवर्ड की पुष्टि करें",
      "Educational Qualification": "शैक्षणिक योग्यता",
      "Institution / University": "संस्थान / विश्वविद्यालय",
      "Area of Specialisation": "विशेषज्ञता का क्षेत्र",
      "Years of Experience": "अनुभव के वर्ष",
      "Certificate / Registration ID": "प्रमाणपत्र / पंजीकरण आईडी",
      "Additional Professional Details (optional)": "अतिरिक्त व्यावसायिक विवरण (वैकल्पिक)",
      "Supporting Qualification Document": "योग्यता प्रमाणपत्र दस्तावेज़",
      "Crop Type": "फसल का प्रकार",
      "Crop Variety (optional)": "फसल की किस्म (वैकल्पिक)",
      "Sowing / Transplanting Date": "बुवाई / रोपाई की तारीख",
      "Crop Age (days)": "फसल की आयु (दिन)",
      "I confirm this crop age is accurate": "मैं पुष्टि करता/करती हूँ कि यह फसल आयु सही है",
      "Current Growth Stage": "वर्तमान वृद्धि अवस्था",
      "Soil Type (manual entry)": "मिट्टी का प्रकार (मैन्युअल प्रविष्टि)",
      "GPS does not automatically determine soil type.":
        "GPS अपने आप मिट्टी का प्रकार निर्धारित नहीं करता।",
      "Or enter coordinates manually for Open-Meteo weather retrieval.":
        "या Open-Meteo मौसम डेटा के लिए निर्देशांक मैन्युअल रूप से दर्ज करें।",
      "Latitude (-90 to 90)": "अक्षांश (-90 से 90)",
      "Longitude (-180 to 180)": "देशांतर (-180 से 180)",
      "Village / Plot Label": "गाँव / प्लॉट का नाम",
      "District": "ज़िला",
      "State": "राज्य",
      "Symptom Description": "लक्षणों का विवरण",
      "Date Symptoms First Noticed": "लक्षण पहली बार दिखने की तारीख",
      "Whitefly Observed?": "क्या सफ़ेद मक्खी दिखी?",
      "Not sure / Not checked": "पता नहीं / जांच नहीं की",
      "Yes — whiteflies observed": "हाँ — सफ़ेद मक्खी दिखी",
      "No — inspected and not observed": "नहीं — जांच करने पर नहीं दिखी",
      "Optional pest observation field.": "वैकल्पिक कीट अवलोकन फ़ील्ड।",
      "Pest Observations (optional)": "कीट अवलोकन (वैकल्पिक)",
      "Additional Observations (optional)": "अतिरिक्त जानकारी (वैकल्पिक)",
      "Crop Evidence Photographs (up to 5, optional)":
        "फसल साक्ष्य फ़ोटो (अधिकतम 5, वैकल्पिक)",
      "JPG, JPEG, PNG, or WEBP. Max 5 files, 5 MB each. Select multiple files at once or add more.":
        "JPG, JPEG, PNG, या WEBP। अधिकतम 5 फ़ाइलें, प्रत्येक 5 MB।",
      "Tomato": "टमाटर",
      "Soybean": "सोयाबीन",
      "Potato": "आलू",
      "Grape": "अंगूर",
      "Maize": "मक्का",
      "Rice": "धान (चावल)",
      "6-Crop Health Monitoring": "6 फसलों की स्वास्थ्य निगरानी",
      "4. Soil & Pre-Sowing Fertilizer Information (Optional)": "4. मिट्टी और बुवाई से पहले उर्वरक जानकारी (वैकल्पिक)",
      "Soil pH (Optional)": "मिट्टी का pH (वैकल्पिक)",
      "Soil pH Source (Optional)": "मिट्टी के pH का स्रोत (वैकल्पिक)",
      "Soil Test Date (Optional)": "मिट्टी जांच तारीख (वैकल्पिक)",
      "Fertilizers Applied Before Sowing (Optional)": "बुवाई से पहले डाले गए उर्वरक (वैकल्पिक)",
      "+ Add Fertilizer Entry": "+ उर्वरक प्रविष्टि जोड़ें",
      "Remove Entry": "प्रविष्टि हटाएं",
      "All Crops": "सभी फसलें",
      "All Roles": "सभी भूमिकाएँ",
      "All Statuses": "सभी स्थितियाँ",
      "Min 8 chars with uppercase, lowercase, number, and special character.":
        "न्यूनतम 8 अक्षर: बड़ा अक्षर, छोटा अक्षर, अंक और विशेष चिन्ह।",
      "Min 8 chars: uppercase, lowercase, digit, special character.":
        "न्यूनतम 8 अक्षर: बड़ा अक्षर, छोटा अक्षर, अंक और विशेष चिन्ह।",
      "Allowed: PDF, JPG, JPEG, PNG, WEBP. Max size: 5 MB. Stored privately for authorised administrator review only.":
        "स्वीकृत: PDF, JPG, JPEG, PNG, WEBP। अधिकतम आकार: 5 MB। केवल एडमिन समीक्षा के लिए निजी रूप से सुरक्षित।",
      "Human administrator verification is required before you can view farmer consultation cases. Signing in while unapproved will display your verification status.":
        "किसानों के केस देखने से पहले एडमिन सत्यापन आवश्यक है।",

      // Table headers & dynamic section headings
      "Report": "रिपोर्ट",
      "Case": "केस",
      "Crop": "फसल",
      "Disease": "रोग",
      "Environmental Risk": "पर्यावरणीय जोखिम",
      "Assessed": "मूल्यांकन तिथि",
      "Location": "स्थान",
      "Stage": "अवस्था",
      "Status": "स्थिति",
      "Priority": "प्राथमिकता",
      "Photo": "फ़ोटो",
      "Created": "बनाया गया",
      "Updated": "अपडेट किया गया",
      "Submitted": "सबमिट किया गया",
      "Joined": "शामिल हुए",
      "Uploaded": "अपलोड किया गया",
      "Actions": "कार्रवाई",
      "ID": "आईडी",
      "Name": "नाम",
      "Email": "ईमेल",
      "Role": "भूमिका",
      "Applicant": "आवेदक",
      "Qualification": "योग्यता",
      "Institution": "संस्थान",
      "Verification": "सत्यापन",
      "Farmer": "किसान",
      "Assigned Spec": "आवंटित विशेषज्ञ",
      "Assigned Specialist": "आवंटित विशेषज्ञ",
      "Approved Specialist": "स्वीकृत विशेषज्ञ",
      "Document": "दस्तावेज़",
      "Filename": "फ़ाइल नाम",
      "Type": "प्रकार",
      "Size": "आकार",
      "Notes": "नोट्स",
      "Notes (optional)": "नोट्स (वैकल्पिक)",
      "Profile": "प्रोफ़ाइल",
      "Reason": "कारण",
      "Reason:": "कारण:",
      "Remarks:": "टिप्पणी:",
      "Observations": "अवलोकन",
      "Observations:": "अवलोकन:",
      "Preliminary Assessment": "प्राथमिक मूल्यांकन",
      "Preliminary Assessment:": "प्राथमिक मूल्यांकन:",
      "Recommendations": "सुझाव",
      "Recommendations:": "सुझाव:",
      "Follow-Up Instructions": "फॉलो-अप निर्देश",
      "Follow-Up Instructions:": "फॉलो-अप निर्देश:",
      "Follow-Up:": "फॉलो-अप:",
      "Info Requested:": "माँगी गई जानकारी:",
      "Additional Information Requested:": "माँगी गई अतिरिक्त जानकारी:",
      "Additional Info Requested (optional — sets status to WAITING_FOR_FARMER)":
        "अतिरिक्त जानकारी का अनुरोध (वैकल्पिक)",
      "Administrator Remarks:": "एडमिन टिप्पणी:",
      "Current Admin Notes:": "वर्तमान एडमिन नोट्स:",
      "Internal Remarks (optional)": "आंतरिक टिप्पणी (वैकल्पिक)",
      "Decision / New Status": "निर्णय / नई स्थिति",
      "New Valid Status": "नई वैध स्थिति",
      "Next Valid Status": "अगली वैध स्थिति",
      "Reassignment Notes": "पुनः आवंटन नोट्स",
      "Admin Status Override": "एडमिन स्थिति बदलाव",
      "AI Preliminary Image Analysis": "एआई प्राथमिक छवि विश्लेषण",
      "AI Preliminary Observations (Read-Only)": "एआई प्राथमिक अवलोकन (केवल पढ़ने के लिए)",
      "AI PRELIMINARY ANALYSIS – NOT A CONFIRMED DIAGNOSIS":
        "एआई प्राथमिक विश्लेषण – यह पुष्टि किया गया निदान नहीं है",
      "Gemini AI Analysis Oversight": "Gemini एआई विश्लेषण निगरानी",
      "AI Analysis Configuration": "एआई विश्लेषण कॉन्फ़िगरेशन",
      "Implementation Status": "कार्यान्वयन स्थिति",
      "Component": "घटक",
      "Gemini Demo Mode": "Gemini डेमो मोड",
      "CNN / YOLO Development Mode": "CNN / YOLO विकास मोड",
      "IMPLEMENTED": "कार्यान्वित",
      "Implemented": "कार्यान्वित",
      "UNDER DEVELOPMENT": "विकासाधीन",
      "NOT IMPLEMENTED": "कार्यान्वित नहीं",
      "Not implemented": "कार्यान्वित नहीं",
      "Pending": "लंबित",
      "ACTIVE": "सक्रिय",
      "Currently Active": "वर्तमान में सक्रिय",
      "Confirm Switch": "बदलाव की पुष्टि करें",
      "AI ANALYSIS — GEMINI DEMO MODE": "एआई विश्लेषण — Gemini डेमो मोड",
      "CUSTOM ML MODEL — UNDER DEVELOPMENT": "कस्टम ML मॉडल — विकासाधीन",
      "Custom ML Model Status": "कस्टम ML मॉडल स्थिति",
      "Unavailable — Under Development": "अनुपलब्ध — विकासाधीन",
      "Gemini image understanding": "Gemini छवि समझ",
      "Gemini API integration": "Gemini API एकीकरण",
      "Image quality checking": "छवि गुणवत्ता जांच",
      "Rule-based environmental risk engine": "नियम-आधारित पर्यावरणीय जोखिम इंजन",
      "CNN disease classification": "CNN रोग वर्गीकरण",
      "YOLO object detection": "YOLO ऑब्जेक्ट डिटेक्शन",
      "Custom dataset training": "कस्टम डेटासेट प्रशिक्षण",
      "CNN/YOLO integration": "CNN/YOLO एकीकरण",
      "Environmental Risk Assessment (Evidence-Tiered)":
        "पर्यावरणीय जोखिम मूल्यांकन (साक्ष्य-आधारित)",
      "Environmental Risk Assessments": "पर्यावरणीय जोखिम मूल्यांकन",
      "Weather Observations (Open-Meteo)": "मौसम अवलोकन (Open-Meteo)",
      "Weather & Risk Summary": "मौसम व जोखिम सारांश",
      "Verified Specialist Assessments": "सत्यापित विशेषज्ञ मूल्यांकन",
      "Submit Specialist Response": "विशेषज्ञ प्रतिक्रिया सबमिट करें",
      "Reply to Farmer": "किसान को उत्तर दें",
      "Send a follow-up message": "फॉलो-अप संदेश भेजें",
      "Attach Crop Photograph (optional follow-up photo)":
        "फसल की फ़ोटो जोड़ें (वैकल्पिक)",
      "Submitted Professional Profile": "सबमिट व्यावसायिक प्रोफ़ाइल",
      "Supporting Documents (Private)": "योग्यता दस्तावेज़ (निजी)",
      "Uploaded Qualification Documents": "अपलोड किए गए योग्यता दस्तावेज़",
      "Human Administrator Verification Decision": "एडमिन सत्यापन निर्णय",
      "Verification Audit History": "सत्यापन इतिहास",
      "Assignment & Status History": "आवंटन एवं स्थिति इतिहास",
      "Case History": "केस इतिहास",

      // Empty states & hints
      "No crop reports yet.": "अभी तक कोई फसल रिपोर्ट नहीं है।",
      "You have not submitted any crop reports yet.": "आपने अभी तक कोई फसल रिपोर्ट सबमिट नहीं की है।",
      "No consultation cases yet.": "अभी तक कोई परामर्श केस नहीं है।",
      "No consultation cases yet. Open a report to request specialist review.":
        "अभी तक कोई परामर्श केस नहीं है। विशेषज्ञ समीक्षा के लिए रिपोर्ट खोलें।",
      "No consultation cases match these filters.": "इन फ़िल्टर से कोई केस मेल नहीं खाता।",
      "No environmental risk assessments generated yet. Open a crop report and run an Open-Meteo assessment.":
        "अभी तक कोई पर्यावरणीय जोखिम मूल्यांकन नहीं बना है। रिपोर्ट खोलकर मूल्यांकन चलाएं।",
      "No risk assessment has been run for this report yet.":
        "इस रिपोर्ट के लिए अभी तक जोखिम मूल्यांकन नहीं चलाया गया है।",
      "No AI preliminary image analysis has been requested for this report.":
        "इस रिपोर्ट के लिए अभी तक एआई छवि विश्लेषण का अनुरोध नहीं किया गया है।",
      "No messages yet.": "अभी तक कोई संदेश नहीं है।",
      "No open cases currently in the queue.": "वर्तमान में कतार में कोई खुला केस नहीं है।",
      "No unassigned OPEN cases match this filter.": "इस फ़िल्टर से कोई खुला केस मेल नहीं खाता।",
      "No assigned cases match this filter.": "इस फ़िल्टर से कोई आवंटित केस मेल नहीं खाता।",
      "No cases assigned to you yet.": "आपको अभी तक कोई केस आवंटित नहीं हुआ है।",
      "No specialist applications match this filter.": "इस फ़िल्टर से कोई विशेषज्ञ आवेदन मेल नहीं खाता।",
      "No specialist responses recorded yet.": "अभी तक कोई विशेषज्ञ प्रतिक्रिया दर्ज नहीं की गई है।",
      "No specialist responses yet.": "अभी तक कोई विशेषज्ञ प्रतिक्रिया नहीं है।",
      "No users found for this role filter.": "इस भूमिका फ़िल्टर के लिए कोई उपयोगकर्ता नहीं मिला।",
      "Environmental risk reflects weather suitability only — not a confirmed disease diagnosis or probability.":
        "पर्यावरणीय जोखिम केवल मौसम की अनुकूलता दर्शाता है — यह रोग की पुष्टि नहीं है।",

      // Common Placeholders
      "you@example.com": "you@example.com",
      "Enter your password": "अपना पासवर्ड दर्ज करें",
      "Auto-filled from date": "तारीख से अपने आप भर जाएगा",
      "e.g., Arka Rakshak / JS 335": "उदा., अर्का रक्षक / JS 335",
      "e.g., Vegetative, Flowering, Fruiting, Pod fill": "उदा., वनस्पति, फूल, फलन, फली भराव",
      "e.g., Black cotton, Loamy, Red clay": "उदा., काली मिट्टी, दोमट, लाल मिट्टी",
      "e.g., North Plot, Baramati": "उदा., उत्तर प्लॉट, बारामती",
      "e.g., Pune": "उदा., पुणे",
      "e.g., Maharashtra": "उदा., महाराष्ट्र",
      "Describe leaf spots, yellowing, wilting, distribution across lower/upper canopy...":
        "पत्तियों पर धब्बे, पीलापन, मुरझाना आदि लक्षणों का वर्णन करें...",
      "Describe any insects or vectors noticed on leaf undersides...":
        "पत्तियों के नीचे दिखे कीट या सफ़ेद मक्खी का वर्णन करें...",
      "Irrigation type, recent spray history, morning dew, nearby affected plots...":
        "सिंचाई का प्रकार, पिछला छिड़काव, सुबह की ओस, आसपास के खेतों की स्थिति...",
    },
  };

  const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "CODE", "PRE", "TEXTAREA", "NOSCRIPT"]);
  const TRANSLATABLE_ATTRS = ["placeholder", "title", "aria-label"];

  const originalTextMap = new WeakMap();
  const lastWrittenTextMap = new WeakMap();
  const originalAttrMap = new WeakMap();
  const lastWrittenAttrMap = new WeakMap();
  let originalTitle = document.title;

  let currentLang = "en";
  let isApplying = false;
  let observer = null;
  let pendingTimer = null;

  function normalizeLang(lang) {
    const code = String(lang || "").trim().toLowerCase();
    return SUPPORTED.has(code) ? code : "en";
  }

  function getLang() {
    const saved = sessionStorage.getItem(LANG_KEY);
    return normalizeLang(saved);
  }

  function setStoredLang(lang) {
    const code = normalizeLang(lang);
    sessionStorage.setItem(LANG_KEY, code);
    currentLang = code;
    return code;
  }

  function translatePhrase(text, lang) {
    if (!text || lang === "en") return text;
    const dict = PHRASES[lang];
    if (!dict) return text;
    const normalized = text.replace(/\s+/g, " ").trim();
    if (!normalized) return text;
    if (dict[normalized]) return dict[normalized];
    return text;
  }

  function isExcludedElement(el) {
    if (!el || el.nodeType !== Node.ELEMENT_NODE) return false;
    if (SKIP_TAGS.has(el.tagName)) return true;
    if (el.id === "global-lang-select" || el.id === "login-language") return true;
    if (el.closest && el.closest("[data-no-i18n], #global-lang-select, #login-language")) {
      return true;
    }
    return false;
  }

  function applyTextNode(node, lang) {
    const parent = node.parentElement;
    if (!parent || isExcludedElement(parent)) return;
    if (parent.hasAttribute && parent.hasAttribute("data-i18n")) return;

    const currentVal = node.nodeValue || "";
    if (!currentVal.trim()) return;

    let src = originalTextMap.get(node);
    const lastWritten = lastWrittenTextMap.get(node);
    if (src === undefined || (lastWritten !== undefined && currentVal !== lastWritten)) {
      src = currentVal;
      originalTextMap.set(node, src);
    }

    const trimmed = src.trim();
    if (!trimmed || trimmed.length < 2) return;

    const lead = src.slice(0, src.indexOf(trimmed));
    const tail = src.slice(src.indexOf(trimmed) + trimmed.length);
    const translated = lang === "en" ? trimmed : translatePhrase(trimmed, lang);
    const nextVal = translated === trimmed ? src : `${lead}${translated}${tail}`;

    if (currentVal !== nextVal) {
      node.nodeValue = nextVal;
    }
    lastWrittenTextMap.set(node, nextVal);
  }

  function applyAttrs(el, lang) {
    if (isExcludedElement(el) && el.tagName !== "TEXTAREA") return;
    if (el.tagName === "TEXTAREA") {
      // Translate placeholder only, never textarea value
    } else if (SKIP_TAGS.has(el.tagName)) {
      return;
    }

    let origMap = originalAttrMap.get(el);
    let lastMap = lastWrittenAttrMap.get(el);
    if (!origMap) {
      origMap = {};
      lastMap = {};
      originalAttrMap.set(el, origMap);
      lastWrittenAttrMap.set(el, lastMap);
    }

    TRANSLATABLE_ATTRS.forEach((attr) => {
      if (!el.hasAttribute(attr)) return;
      const cur = el.getAttribute(attr) || "";
      if (!cur.trim()) return;
      if (origMap[attr] === undefined || (lastMap[attr] !== undefined && cur !== lastMap[attr])) {
        origMap[attr] = cur;
      }
      const next = lang === "en" ? origMap[attr] : translatePhrase(origMap[attr], lang);
      if (cur !== next) el.setAttribute(attr, next);
      lastMap[attr] = next;
    });
  }

  function applyDataI18n(root, lang) {
    const dict = STRINGS[lang] || STRINGS.en;
    const elements = [];
    if (root.nodeType === Node.ELEMENT_NODE && root.hasAttribute("data-i18n")) {
      elements.push(root);
    }
    root.querySelectorAll && root.querySelectorAll("[data-i18n]").forEach((el) => elements.push(el));

    elements.forEach((el) => {
      const key = el.dataset.i18n;
      const value = dict[key];
      if (!value) return;
      const req = el.querySelector(".req");
      el.textContent = value;
      if (req) {
        el.appendChild(document.createTextNode(" "));
        el.appendChild(req);
      }
      // Track text node so phrase walker doesn't overwrite it with stale source
      el.childNodes.forEach((child) => {
        if (child.nodeType === Node.TEXT_NODE && child.nodeValue.trim()) {
          originalTextMap.set(child, STRINGS.en[key] || child.nodeValue);
          lastWrittenTextMap.set(child, child.nodeValue);
        }
      });
    });
  }

  function translateRoot(root, lang) {
    if (!root) return;
    if (isApplying) return;
    isApplying = true;
    try {
      applyDataI18n(root, lang);

      if (root.nodeType === Node.ELEMENT_NODE) {
        applyAttrs(root, lang);
      }
      if (root.querySelectorAll) {
        root.querySelectorAll("[placeholder], [title], [aria-label]").forEach((el) => {
          applyAttrs(el, lang);
        });
      }

      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        applyTextNode(node, lang);
      }
    } finally {
      isApplying = false;
    }
  }

  function syncSelectors(lang) {
    document.querySelectorAll("#global-lang-select, #login-language").forEach((sel) => {
      if (sel.value !== lang) sel.value = lang;
    });
  }

  function startObserver() {
    if (observer || !document.body) return;
    observer = new MutationObserver(() => {
      if (isApplying || currentLang === "en") return;
      clearTimeout(pendingTimer);
      pendingTimer = setTimeout(() => {
        if (document.body && currentLang !== "en") {
          translateRoot(document.body, currentLang);
        }
      }, 25);
    });
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
    });
  }

  function applyLang(lang) {
    const code = setStoredLang(lang);
    document.documentElement.lang = code;

    if (!originalTitle) originalTitle = document.title;
    document.title = code === "en" ? originalTitle : translatePhrase(originalTitle, code);

    syncSelectors(code);
    if (document.body) {
      translateRoot(document.body, code);
      startObserver();
    }
    return code;
  }

  function t(textOrKey) {
    const lang = getLang();
    if (STRINGS[lang] && STRINGS[lang][textOrKey]) return STRINGS[lang][textOrKey];
    return translatePhrase(textOrKey, lang);
  }

  // Initialize automatically on DOM ready
  currentLang = getLang();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      originalTitle = document.title;
      applyLang(getLang());
    });
  } else {
    applyLang(getLang());
  }

  return {
    getLang,
    setStoredLang,
    applyLang,
    translateRoot,
    syncSelectors,
    t,
    STRINGS,
    PHRASES,
  };
})();

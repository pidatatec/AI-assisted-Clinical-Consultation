import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api.js";

const STEPS = [
  "Patient details",
  "Conversation",
  "Documents",
  "Review",
  "AI summary",
  "PDF",
];
const STANDARD_QUESTIONS = {
  en: [
  "What health problem or symptom is bothering you most?",
  "When did it start, and how long has it been happening?",
  "Are the symptoms continuous or occasional? What makes them better or worse?",
  "What other symptoms have you noticed?",
  ],
  te: [
    "మీకు ఎక్కువగా ఇబ్బంది కలిగిస్తున్న ఆరోగ్య సమస్య లేదా లక్షణం ఏమిటి?",
    "ఇది ఎప్పుడు ప్రారంభమైంది? ఎంతకాలంగా ఉంది?",
    "లక్షణాలు నిరంతరంగా ఉన్నాయా లేదా అప్పుడప్పుడు వస్తున్నాయా? ఏవైనా విషయాలు వాటిని తగ్గిస్తున్నాయా లేదా పెంచుతున్నాయా?",
    "మీరు గమనించిన ఇతర లక్షణాలు ఏమైనా ఉన్నాయా?",
  ],
};
const TODAY = new Date().toISOString().slice(0, 10);
const TEMPORARY_GEMINI_ERROR_PREFIX = "Gemini temporarily unavailable:";
const TELUGU = {
  "Patient details": "రోగి వివరాలు", "Conversation": "సంభాషణ", "Documents": "పత్రాలు",
  "Review": "సమీక్ష", "AI summary": "AI సారాంశం", "PDF": "PDF",
  "Clinical documentation draft · Local prototype": "వైద్య పత్రాల ముసాయిదా · స్థానిక నమూనా",
  "Patient interaction": "రోగి సంభాషణ", "Consultation progress": "సంప్రదింపు పురోగతి",
  "Gemini is temporarily unavailable.": "Gemini తాత్కాలికంగా అందుబాటులో లేదు.",
  "Something went wrong.": "ఏదో సమస్య ఏర్పడింది.",
  "Restoring your local session…": "మీ స్థానిక సెషన్‌ను తిరిగి తెరుస్తోంది…",
  "The saved session has expired or was deleted. Start a new interaction.": "సేవ్ చేసిన సెషన్ గడువు ముగిసింది లేదా తొలగించబడింది. కొత్త సంప్రదింపును ప్రారంభించండి.",
  "Could not restore the saved session. Check the backend, then retry.": "సేవ్ చేసిన సెషన్‌ను తిరిగి తెరవలేకపోయాము. బ్యాకెండ్‌ను తనిఖీ చేసి మళ్లీ ప్రయత్నించండి.",
  "Patient intake · Clinical draft": "రోగి వివరాలు · వైద్య ముసాయిదా",
  "Choose a language, share your health concerns, and prepare an AI-assisted summary for a physician.": "భాషను ఎంచుకుని, మీ ఆరోగ్య సమస్యలను తెలియజేసి, వైద్యుడి కోసం AI సహాయక సారాంశాన్ని సిద్ధం చేయండి.",
  "Choose a language": "భాషను ఎంచుకోండి", "English consultation": "ఆంగ్లంలో సంప్రదింపు",
  "Start a new patient interaction": "కొత్త రోగి సంప్రదింపును ప్రారంభించండి",
  "Retry saved session": "సేవ్ చేసిన సెషన్‌ను మళ్లీ తెరవండి",
  "Patient data is stored locally for this prototype. A question is sent to Google Gemini only after separate consent; the clinical summary and uploaded documents are sent only after consent at review.": "ఈ నమూనాలో రోగి సమాచారం స్థానికంగా నిల్వ చేయబడుతుంది. ప్రత్యేక సమ్మతి ఇచ్చిన తర్వాతే ప్రశ్న Google Geminiకి పంపబడుతుంది; వైద్య సారాంశం మరియు అప్‌లోడ్ చేసిన పత్రాలు సమీక్ష దశలో సమ్మతి ఇచ్చిన తర్వాతే పంపబడతాయి.",
  "Loading…": "లోడ్ అవుతోంది…", "Listen": "వినండి",
  "Patient-reported information": "రోగి తెలిపిన సమాచారం", "Review documents": "పత్రాలను సమీక్షించండి",
  "Relevant documents and history": "సంబంధిత పత్రాలు మరియు చరిత్ర",
  "Prepare": "సిద్ధం చేయండి", "Draft summary and PDF for a doctor": "వైద్యుడి కోసం సారాంశం మరియు PDF ముసాయిదా",
  "Physician review required": "వైద్యుడి సమీక్ష అవసరం",
  "Step 1 of 6": "6లో దశ 1", "Patient information": "రోగి సమాచారం",
  "Enter the details available for this consultation. Unknown or unavailable details may be left blank.": "ఈ సంప్రదింపుకు అందుబాటులో ఉన్న వివరాలను నమోదు చేయండి. తెలియని లేదా అందుబాటులో లేని వివరాలను ఖాళీగా ఉంచవచ్చు.",
  "Patient name": "రోగి పేరు", "Age": "వయస్సు", "Gender": "లింగం",
  "Contact information": "సంప్రదింపు సమాచారం", "Consultation date": "సంప్రదింపు తేదీ",
  "Optional": "ఐచ్ఛికం", "Medical history": "వైద్య చరిత్ర",
  "Existing medical conditions": "ప్రస్తుతం ఉన్న ఆరోగ్య సమస్యలు", "Previous surgeries": "గత శస్త్రచికిత్సలు",
  "Current medications": "ప్రస్తుతం వాడుతున్న మందులు", "Known allergies": "తెలిసిన అలర్జీలు",
  "One item per line": "ఒక్కో అంశాన్ని ఒక్కో వరుసలో నమోదు చేయండి",
  "Leave blank if unknown or not provided": "తెలియకపోతే లేదా అందించకపోతే ఖాళీగా ఉంచండి",
  "Your statements are retained as provided.": "మీరు తెలిపిన వివరాలు ఉన్నట్లుగానే భద్రపరచబడతాయి.",
  "Saving…": "సేవ్ చేస్తోంది…", "Continue to questions": "ప్రశ్నలకు కొనసాగండి",
  "Step 2 of 6": "6లో దశ 2", "Patient conversation": "రోగి సంభాషణ",
  "Answer one question at a time. You may use voice or text.": "ఒక్కో ప్రశ్నకు సమాధానం ఇవ్వండి. మాటలతో లేదా వచనంగా స్పందించవచ్చు.",
  "Question": "ప్రశ్న", "of": "లో", "Replay question": "ప్రశ్నను మళ్లీ వినండి",
  "Pause": "విరామం", "Resume": "కొనసాగించండి", "Mute": "ధ్వనిని ఆపండి",
  "Unmute": "ధ్వనిని ప్రారంభించండి", "Answer by voice": "మాటలతో సమాధానం ఇవ్వండి",
  "Start recording": "రికార్డింగ్ ప్రారంభించండి", "Stop recording": "రికార్డింగ్ ఆపండి",
  "Retry recording": "మళ్లీ రికార్డ్ చేయండి", "Listening…": "వింటోంది…",
  "AI is speaking…": "AI మాట్లాడుతోంది…", "Preparing audio…": "ఆడియో సిద్ధమవుతోంది…",
  "Patient response": "రోగి సమాధానం", "Original transcription": "మూల మాటల లిప్యంతరీకరణ",
  "Record the patient's response in their own words…": "రోగి సమాధానాన్ని వారి మాటల్లో నమోదు చేయండి…",
  "Patient does not know / answer not provided": "రోగికి తెలియదు / సమాధానం అందించలేదు",
  "Back to patient details": "రోగి వివరాలకు తిరిగి వెళ్లండి", "Previous": "మునుపటి",
  "Ask an adaptive follow-up": "అనుసరణ ప్రశ్న అడగండి", "Continue to documents": "పత్రాలకు కొనసాగండి",
  "Next question": "తదుపరి ప్రశ్న", "No questions are available. Return to patient details and continue again.": "ప్రశ్నలు అందుబాటులో లేవు. రోగి వివరాలకు తిరిగి వెళ్లి మళ్లీ కొనసాగండి.",
  "Add a doctor/operator question": "వైద్యుడు / నిర్వాహకుడి అదనపు ప్రశ్న",
  "Enter an additional question": "అదనపు ప్రశ్నను నమోదు చేయండి", "Add question": "ప్రశ్నను జోడించండి",
  "Ask AI a Question": "AIని ప్రశ్న అడగండి", "Type your question": "మీ ప్రశ్నను నమోదు చేయండి",
  "Ask using microphone": "మైక్రోఫోన్‌తో ప్రశ్న అడగండి", "Ask AI": "AIని అడగండి",
  "Your question": "మీ ప్రశ్న", "AI response": "AI సమాధానం",
  "I agree to send this question to Google Gemini. The response is general information, not a diagnosis or treatment plan.": "ఈ ప్రశ్నను Google Geminiకి పంపడానికి నేను అంగీకరిస్తున్నాను. సమాధానం సాధారణ సమాచారం మాత్రమే; రోగనిర్ధారణ లేదా చికిత్సా ప్రణాళిక కాదు.",
  "Extracted laboratory findings": "సేకరించిన ప్రయోగశాల ఫలితాలు",
  "Extraction method": "సేకరణ విధానం", "Automatic": "స్వయంచాలకంగా సేకరించినది",
  "Corrected": "సరిచేసినది", "Approved by the reviewing physician": "సమీక్షించిన వైద్యుడు ఆమోదించారు",
  "Approve the summary after reviewing its contents. PDF generation is enabled only after approval.": "సారాంశాన్ని సమీక్షించిన తర్వాత ఆమోదించండి. ఆమోదం తర్వాతే PDF రూపొందించవచ్చు.",
  "Questions already asked": "ఇప్పటికే అడిగిన ప్రశ్నలు", "Intake appears complete": "ప్రాథమిక వివరాలు పూర్తయ్యాయి",
  "Step 3 of 6": "6లో దశ 3", "Medical documents": "వైద్య పత్రాలు",
  "Add reports or images that may be relevant. Files stay in this local session until it is deleted or expires.": "సంబంధిత నివేదికలు లేదా చిత్రాలను జోడించండి. ఈ సెషన్ తొలగించే వరకు లేదా గడువు ముగిసే వరకు ఫైళ్లు స్థానికంగా ఉంటాయి.",
  "Processing files…": "ఫైళ్లను పరిశీలిస్తోంది…", "Choose medical records": "వైద్య రికార్డులను ఎంచుకోండి",
  "No documents added. You can continue without attachments.": "పత్రాలు జోడించలేదు. జోడింపులు లేకుండానే కొనసాగవచ్చు.",
  "Remove": "తొలగించండి", "extracted values": "సేకరించిన విలువలు", "Reference": "సూచన పరిధి",
  "Abnormal": "అసాధారణం", "No structured laboratory values detected. OCR/text review may be required.": "నిర్మిత ప్రయోగశాల విలువలు గుర్తించబడలేదు. OCR/వచనాన్ని పరిశీలించాల్సి రావచ్చు.",
  "Edit extracted values": "సేకరించిన విలువలను సవరించండి",   "Save corrections": "దిద్దుబాట్లను సేవ్ చేయండి", "Add lab value": "ప్రయోగశాల విలువను జోడించండి",
  "Processing status": "ప్రాసెసింగ్ స్థితి", "Automatic extraction": "స్వయంచాలక సేకరణ",
  "Operator-corrected extraction": "నిర్వాహకుడు సరిచేసిన సేకరణ",
  "Back to conversation": "సంభాషణకు తిరిగి వెళ్లండి", "Review information": "సమాచారాన్ని సమీక్షించండి",
  "Step 4 of 6": "6లో దశ 4", "Review before submission": "పంపే ముందు సమీక్షించండి",
  "Check the collected information and uploaded files. The AI summary remains a draft for physician review.": "సేకరించిన సమాచారం మరియు అప్‌లోడ్ చేసిన ఫైళ్లను తనిఖీ చేయండి. AI సారాంశం వైద్యుడి సమీక్ష కోసం ముసాయిదా మాత్రమే.",
  "Patient responses": "రోగి సమాధానాలు",
  "Not provided": "అందించలేదు", "None provided": "ఏవీ అందించలేదు",
  "Medical conditions": "ఆరోగ్య సమస్యలు", "Consent to external AI processing": "బాహ్య AI ప్రాసెసింగ్‌కు సమ్మతి",
  "I confirm the patient has been informed that the information and uploaded documents will be sent to Google Gemini using the configured service tier. On the free tier, Google may use submitted content to improve its products.": "రోగి సమాచారం మరియు అప్‌లోడ్ చేసిన పత్రాలు Google Geminiకి పంపబడతాయని రోగికి తెలియజేశామని ధృవీకరిస్తున్నాను. ఉచిత సేవా స్థాయిలో, Google తన ఉత్పత్తులను మెరుగుపరచడానికి సమర్పించిన సమాచారాన్ని ఉపయోగించవచ్చు.",
  "Back to documents": "పత్రాలకు తిరిగి వెళ్లండి", "Generating draft…": "ముసాయిదాను రూపొందిస్తోంది…",
  "Generate AI clinical summary": "AI వైద్య సారాంశాన్ని రూపొందించండి",
  "Step 5 of 6": "6లో దశ 5", "AI clinical summary": "AI వైద్య సారాంశం",
  "Review the generated draft carefully. Patient information and original answers remain separately stored.": "రూపొందించిన ముసాయిదాను జాగ్రత్తగా సమీక్షించండి. రోగి సమాచారం మరియు అసలు సమాధానాలు విడిగా నిల్వ చేయబడతాయి.",
  "Edited draft — changes are visibly marked": "సవరించిన ముసాయిదా — మార్పులు స్పష్టంగా గుర్తించబడ్డాయి",
  "AI-generated draft — not yet reviewed by a doctor": "AI రూపొందించిన ముసాయిదా — వైద్యుడు ఇంకా సమీక్షించలేదు",
  "Chief complaints": "ప్రధాన ఫిర్యాదులు", "History of present illness": "ప్రస్తుత అనారోగ్య చరిత్ర",
  "Associated symptoms": "సంబంధిత లక్షణాలు", "Relevant medical history": "సంబంధిత వైద్య చరిత్ర",
  "Previous investigation reports": "మునుపటి పరీక్ష నివేదికలు", "Source document": "మూల పత్రం",
  "Findings": "నివేదికలోని ఫలితాలు", "Test values / units": "పరీక్ష విలువలు / యూనిట్లు",
  "AI-generated clinical summary": "AI రూపొందించిన వైద్య సారాంశం",
  "Editable text · Review all changes before creating the PDF": "సవరించగల వచనం · PDF రూపొందించే ముందు మార్పులను సమీక్షించండి",
  "Manual edits": "మాన్యువల్ సవరణలు",   "Missing or unavailable information": "లేని లేదా అందుబాటులో లేని సమాచారం",
  "This is an AI-generated draft, not a confirmed diagnosis or prescription. A qualified physician must review and correct it before clinical use.": "ఇది AI రూపొందించిన ముసాయిదా మాత్రమే; నిర్ధారిత రోగనిర్ధారణ లేదా మందుల చీటీ కాదు. వైద్య వినియోగానికి ముందు అర్హత కలిగిన వైద్యుడు సమీక్షించి సరిచేయాలి.",
  "Back to patient review": "రోగి సమీక్షకు తిరిగి వెళ్లండి", "Regenerate": "మళ్లీ రూపొందించండి",
  "Save edits": "సవరణలను సేవ్ చేయండి", "Create PDF": "PDF రూపొందించండి",
  "Gender not provided": "లింగ వివరాలు అందించలేదు", "No reports supplied or findings identified.": "నివేదికలు అందించలేదు లేదా ఫలితాలు గుర్తించలేదు.",
  "Regenerating will replace the current edited summary. Continue?": "మళ్లీ రూపొందిస్తే ప్రస్తుత సవరించిన సారాంశం మారుతుంది. కొనసాగించాలా?",
  "Step 6 of 6": "6లో దశ 6", "PDF preview and download": "PDF ప్రివ్యూ మరియు డౌన్‌లోడ్",
  "The PDF contains the current summary approved by the reviewing physician.": "ఈ PDFలో సమీక్షించిన వైద్యుడు ఆమోదించిన ప్రస్తుత సారాంశం ఉంది.",
  "PDF generated successfully": "PDF విజయవంతంగా రూపొందించబడింది", "Download PDF": "PDF డౌన్‌లోడ్ చేయండి",
  "Clinical summary PDF preview": "వైద్య సారాంశం PDF ప్రివ్యూ", "Back to summary": "సారాంశానికి తిరిగి వెళ్లండి",
  "Delete session data": "సెషన్ సమాచారాన్ని తొలగించండి",
  "Home": "ప్రారంభ పేజీ",
  "Return to Home? Your current session will remain saved, but unsaved changes may be lost.": "ప్రారంభ పేజీకి వెళ్లాలా? మీ ప్రస్తుత సెషన్ సేవ్ అయి ఉంటుంది, కానీ సేవ్ చేయని మార్పులు పోవచ్చు.",
  "Are you sure you want to delete this consultation session and its associated data? This action cannot be undone.": "ఈ సంప్రదింపు సెషన్ మరియు దానికి సంబంధించిన సమాచారాన్ని తొలగించాలనుకుంటున్నారా? ఈ చర్యను రద్దు చేయలేరు.",
  "Session data deleted successfully.": "సెషన్ సమాచారం విజయవంతంగా తొలగించబడింది.",
  "Local session ID:": "స్థానిక సెషన్ గుర్తింపు:", "AI-generated summaries are drafts for qualified physician review. This prototype is not a diagnostic service and is not production or regulatory compliant.": "AI రూపొందించిన సారాంశాలు అర్హత కలిగిన వైద్యుడి సమీక్ష కోసం ముసాయిదాలు మాత్రమే. ఈ నమూనా రోగనిర్ధారణ సేవ కాదు; ఉత్పత్తి లేదా నియంత్రణ అనుగుణత కలిగిన వ్యవస్థ కూడా కాదు.",
  "Voice recognition is not supported by this browser.": "ఈ బ్రౌజర్‌లో వాయిస్ గుర్తింపు అందుబాటులో లేదు.",
  "Speech synthesis is not supported by this browser.": "ఈ బ్రౌజర్‌లో మాటల సంశ్లేషణ అందుబాటులో లేదు.",
  "A Telugu voice is not available on this device.": "ఈ పరికరంలో తెలుగు స్వరం అందుబాటులో లేదు.",
  "An English voice is not available on this device.": "ఈ పరికరంలో ఆంగ్ల స్వరం అందుబాటులో లేదు.",
  "The question could not be played.": "ప్రశ్నను వినిపించలేకపోయాము.",
  "Microphone permission was denied. Allow microphone access and retry.": "మైక్రోఫోన్ అనుమతి నిరాకరించబడింది. అనుమతి ఇచ్చి మళ్లీ ప్రయత్నించండి.",
  "Recording failed. Please retry or type your response.": "రికార్డింగ్ విఫలమైంది. మళ్లీ ప్రయత్నించండి లేదా సమాధానాన్ని టైప్ చేయండి.",
  "The request could not be completed. Please retry.": "అభ్యర్థనను పూర్తి చేయలేకపోయాము. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "AI service is unavailable. Your saved information is unchanged; retry later.": "AI సేవ అందుబాటులో లేదు. మీ సమాచారం అలాగే భద్రంగా ఉంది; తర్వాత మళ్లీ ప్రయత్నించండి.",
  "AI could not complete this request. Please retry.": "AI ఈ అభ్యర్థనను పూర్తి చేయలేకపోయింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "Saved session was not found.": "సేవ్ చేసిన సెషన్ కనబడలేదు.",
  "The uploaded file is invalid or unsupported.": "అప్‌లోడ్ చేసిన ఫైల్ చెల్లదు లేదా మద్దతు లేదు.",
  "An uploaded file exceeds the allowed size.": "అప్‌లోడ్ చేసిన ఫైల్ అనుమతించిన పరిమాణాన్ని మించింది.",
  "Patient consent is required before AI processing.": "AI ప్రాసెసింగ్‌కు ముందు రోగి సమ్మతి అవసరం.",
  "Consent to use the microphone": "మైక్రోఫోన్‌ను ఉపయోగించడానికి సమ్మతి",
  "I agree to use the microphone for this consultation. This consent is separate from sending information to Gemini.": "ఈ సంప్రదింపుకు మైక్రోఫోన్‌ను ఉపయోగించడానికి అంగీకరిస్తున్నాను. ఇది Geminiకి సమాచారం పంపే సమ్మతికి భిన్నమైనది.",
  "Consent is required before microphone access.": "మైక్రోఫోన్‌ను ఉపయోగించే ముందు సమ్మతి అవసరం.",
  "Consent before sending consultation details to Gemini": "సంప్రదింపు వివరాలను Geminiకి పంపే ముందు సమ్మతి",
  "I agree to send the consultation details and previous answers to Gemini to prepare a follow-up question.": "తదుపరి ప్రశ్నను సిద్ధం చేయడానికి సంప్రదింపు వివరాలు మరియు మునుపటి సమాధానాలను Geminiకి పంపడానికి అంగీకరిస్తున్నాను.",
  "Question generation failed. Please retry.": "ప్రశ్నను రూపొందించలేకపోయాము. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "The next question could not be generated. Please retry.": "తదుపరి ప్రశ్నను రూపొందించలేకపోయాము. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "The patient question could not be answered. Please retry.": "రోగి ప్రశ్నకు సమాధానం ఇవ్వలేకపోయాము. దయచేసి మళ్లీ ప్రయత్నించండి.",
  "AI-generated health information is general and does not replace a clinician. It cannot diagnose, prescribe medicines, or recommend a dose.": "AI ఆరోగ్య సమాచారం సాధారణమైనది; వైద్యుడి సలహాకు ప్రత్యామ్నాయం కాదు. ఇది రోగనిర్ధారణ, మందుల సూచన లేదా మోతాదు సిఫారసు చేయదు.",
  "Response": "సమాధానం", "Speaking": "మాట్లాడుతోంది", "Voice unavailable": "స్వరం అందుబాటులో లేదు",
  "Text input remains available.": "వచనంగా సమాధానం ఇవ్వవచ్చు.",
  "Please complete this field.": "దయచేసి ఈ వివరాన్ని నమోదు చేయండి.",
  "Workflow overview": "సంప్రదింపు విధానం",
  "A clearer starting point for every consultation.": "ప్రతి సంప్రదింపుకు స్పష్టమైన ప్రారంభం.",
  "Patient statements": "రోగి తెలిపిన విషయాలు", "AI observations": "AI పరిశీలనలు",
  "AI observations from uploaded reports": "అప్‌లోడ్ చేసిన నివేదికలపై AI పరిశీలనలు",
  "Doctor remarks": "వైద్యుడి వ్యాఖ్యలు",
  "Doctor remarks are entered by the reviewing clinician.": "సమీక్షిస్తున్న వైద్యుడు తన వ్యాఖ్యలను ఇక్కడ నమోదు చేయవచ్చు.",
  "Test name": "పరీక్ష పేరు", "Value": "విలువ", "Unit": "యూనిట్", "Reference range": "సూచన పరిధి",
  "Cancel": "రద్దు చేయండి", "Processed": "ప్రాసెస్ చేయబడింది",
  "processed": "ప్రాసెస్ చేయబడింది", "no_text_detected": "వచనం గుర్తించబడలేదు",
  "ocr_unavailable": "OCR అందుబాటులో లేదు",
  "A new AI-generated draft is ready for review.": "కొత్త AI ముసాయిదా సమీక్షకు సిద్ధంగా ఉంది.",
  "Manual edits saved.": "మాన్యువల్ సవరణలు సేవ్ అయ్యాయి.", "Summary saved.": "సారాంశం సేవ్ అయ్యింది.",
  "English": "ఆంగ్లం", "తెలుగు": "తెలుగు",
  "Uploaded documents": "అప్‌లోడ్ చేసిన పత్రాలు",
  "Extracted report preview": "సేకరించిన నివేదిక ప్రివ్యూ",
  "Remove document": "పత్రాన్ని తొలగించండి",
  "Replay answer": "సమాధానాన్ని మళ్లీ వినండి",
  "Telugu": "తెలుగు", "Allergy": "అలర్జీ",
  "PDF, DOCX, TXT, JPG, JPEG, or PNG · 15 MB per file · up to 10 files": "PDF, DOCX, TXT, JPG, JPEG లేదా PNG · ఒక్కో ఫైల్‌కు 15 MB · గరిష్ఠంగా 10 ఫైళ్లు",
  "No speech was detected. Try again or type your response.": "మాటలు గుర్తించబడలేదు. మళ్లీ ప్రయత్నించండి లేదా సమాధానాన్ని టైప్ చేయండి.",
  "The microphone could not be accessed. Check its connection and permission.": "మైక్రోఫోన్‌ను ఉపయోగించలేకపోయాము. దాని అనుసంధానం మరియు అనుమతిని తనిఖీ చేయండి.",
};

function tr(language, english) {
  return language === "te" ? TELUGU[english] || english : english;
}

function localizedError(error, language) {
  if (language !== "te") return error?.message || "Request failed.";
  if (/shruti|ffmpeg|transcription|recording|audio|model/i.test(error?.message || "")) {
    return error.message;
  }
  if (error?.status === 503) return tr(language, "AI service is unavailable. Your saved information is unchanged; retry later.");
  if (error?.status === 502) return tr(language, "AI could not complete this request. Please retry.");
  if (error?.status === 404) return tr(language, "Saved session was not found.");
  if (error?.status === 400 && /consent/i.test(error.message || "")) return tr(language, "Patient consent is required before AI processing.");
  if (error?.status === 413) return tr(language, "An uploaded file exceeds the allowed size.");
  if (error?.status === 415) return tr(language, "The uploaded file is invalid or unsupported.");
  return tr(language, "The request could not be completed. Please retry.");
}

function localizedRecognitionError(code, language) {
  if (code === "not-allowed" || code === "service-not-allowed") {
    return tr(language, "Microphone permission was denied. Allow microphone access and retry.");
  }
  if (code === "no-speech") {
    return tr(language, "No speech was detected. Try again or type your response.");
  }
  if (code === "audio-capture") {
    return tr(language, "The microphone could not be accessed. Check its connection and permission.");
  }
  return tr(language, "Recording failed. Please retry or type your response.");
}
const EMPTY_FORM = {
  name: "",
  age: "",
  gender: "",
  contact_information: "",
  consultation_date: TODAY,
  medical_conditions: "",
  previous_surgeries: "",
  current_medications: "",
  known_allergies: "",
};
const EMPTY_PATIENT_FORM = {
  name: "",
  age: "",
  gender: "",
  contact_information: "",
  medical_history: "",
  existing_conditions: "",
  previous_surgeries: "",
  current_medications: "",
  allergies: "",
};

function lines(value) {
  return value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function formFromInformation(information) {
  if (!information) return EMPTY_FORM;
  return {
    name: information.name || "",
    age: information.age ?? "",
    gender: information.gender || "",
    contact_information: information.contact_information || "",
    consultation_date: information.consultation_date || TODAY,
    medical_conditions: (information.medical_conditions || []).join("\n"),
    previous_surgeries: (information.previous_surgeries || []).join("\n"),
    current_medications: (information.current_medications || []).join("\n"),
    known_allergies: (information.known_allergies || []).join("\n"),
  };
}

function informationFromForm(form) {
  return {
    name: form.name.trim(),
    age: form.age === "" ? null : Number(form.age),
    gender: form.gender.trim() || null,
    contact_information: form.contact_information.trim() || null,
    consultation_date: form.consultation_date,
    medical_conditions: lines(form.medical_conditions),
    previous_surgeries: lines(form.previous_surgeries),
    current_medications: lines(form.current_medications),
    known_allergies: lines(form.known_allergies),
  };
}

export default function App() {
  const [page, setPage] = useState("home");
  const [sessionId, setSessionId] = useState("");
  const [doctor, setDoctor] = useState(null);
  const [patients, setPatients] = useState([]);
  const [consultations, setConsultations] = useState([]);
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [patientConsultations, setPatientConsultations] = useState([]);
  const [patientForm, setPatientForm] = useState(EMPTY_PATIENT_FORM);
  const [recordingMetadata, setRecordingMetadata] = useState(null);
  const [language, setLanguage] = useState(
    () => window.localStorage.getItem("patientLanguage") || "en",
  );
  const changeLanguage = (selectedLanguage) => {
    window.localStorage.setItem("patientLanguage", selectedLanguage);
    setLanguage(selectedLanguage);
  };
  const [information, setInformation] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [responses, setResponses] = useState([]);
  const [patientQuestions, setPatientQuestions] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [summaryRecord, setSummaryRecord] = useState(null);
  const [transcriptRecord, setTranscriptRecord] = useState(null);
  const [doctorRecommendations, setDoctorRecommendations] = useState(null);
  const [patientRecommendations, setPatientRecommendations] = useState(null);
  const [consultationApproval, setConsultationApproval] = useState(null);
  const [pdfUrl, setPdfUrl] = useState("");
  const [consent, setConsent] = useState(false);
  const [recordingConsent, setRecordingConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [restoreChecked, setRestoreChecked] = useState(false);

  const activeStep = useMemo(() => {
    const step = {
      information: 0,
      conversation: 1,
      documents: 2,
      review: 3,
      summary: 4,
      pdf: 5,
    }[page];
    return step ?? -1;
  }, [page]);
  const showLegacyStepper = [
    "information", "conversation", "documents", "review", "summary", "pdf",
  ].includes(page);
  const isTemporaryGeminiUnavailable = error.startsWith(
    TEMPORARY_GEMINI_ERROR_PREFIX,
  );

  async function updateRecordingConsent(consented) {
    const previousConsent = recordingConsent;
    setRecordingConsent(consented);
    setBusy(true);
    setError("");
    try {
      const saved = await api.setRecordingConsent(sessionId, consented);
      setRecordingConsent(Boolean(saved.recording_consent_at));
    } catch (requestError) {
      setRecordingConsent(previousConsent);
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function saveTranscriptAndContinue(rawTranscript) {
    setBusy(true);
    setError("");
    try {
      const saved = transcriptRecord
        ? await api.updateTranscript(sessionId, rawTranscript)
        : await api.createTranscript(sessionId, rawTranscript);
      setTranscriptRecord(saved);
      setPage("transcript");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function transcribeConsultation() {
    setBusy(true);
    setError("");
    try {
      const saved = await api.transcribeConsultation(sessionId);
      setTranscriptRecord(saved);
      setPage("transcript");
      setNotice("Shruti transcription is ready for doctor review.");
      return true;
    } catch (requestError) {
      setError(localizedError(requestError, language));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveTranscriptEdit(editedTranscript) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.updateTranscript(sessionId, editedTranscript);
      setTranscriptRecord(saved);
      setNotice("Transcript corrections saved.");
      return true;
    } catch (requestError) {
      setError(localizedError(requestError, language));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function loadDashboard() {
    try {
      const [profile, registeredPatients, recentConsultations] = await Promise.all([
        api.getDoctorProfile(),
        api.listPatients(),
        api.listConsultations(),
      ]);
      setDoctor(profile);
      setPatients(registeredPatients);
      setConsultations(recentConsultations);
    } catch (requestError) {
      setError(localizedError(requestError, language));
    }
  }

  async function openPatient(patient) {
    setBusy(true);
    setError("");
    try {
      const [savedPatient, history] = await Promise.all([
        api.getPatient(patient.patient_id),
        api.listConsultations(patient.patient_id),
      ]);
      setSelectedPatient(savedPatient);
      setPatientConsultations(history);
      setPage("patient-details");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function savePatient(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api.createPatient({
        name: patientForm.name.trim(),
        age: patientForm.age === "" ? null : Number(patientForm.age),
        gender: patientForm.gender || null,
        contact_information: patientForm.contact_information.trim() || null,
        medical_history: lines(patientForm.medical_history),
        existing_conditions: lines(patientForm.existing_conditions),
        previous_surgeries: lines(patientForm.previous_surgeries),
        current_medications: lines(patientForm.current_medications),
        allergies: lines(patientForm.allergies),
      });
      setPatientForm(EMPTY_PATIENT_FORM);
      await loadDashboard();
      await openPatient(saved);
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function startConsultation(patient = selectedPatient) {
    if (!patient) return;
    setBusy(true);
    setError("");
    try {
      const created = await api.createConsultation(patient.patient_id);
      const saved = await api.getInformation(created.consultation_id);
      sessionStorage.setItem("patientSessionId", created.consultation_id);
      setSessionId(created.consultation_id);
      setSelectedPatient(patient);
      setInformation(saved.information);
      setResponses([]);
      setPatientQuestions([]);
      setDocuments([]);
      setSummaryRecord(null);
      setTranscriptRecord(saved.transcript || null);
      setDoctorRecommendations(saved.doctor_recommendations || null);
      setPatientRecommendations(saved.patient_recommendations || null);
      setConsultationApproval(saved.approval || null);
      setPdfUrl("");
      setRecordingConsent(Boolean(saved.recording_consent_at));
      setRecordingMetadata(saved.recording || null);
      setConsent(false);
      setPage("live");
      await loadDashboard();
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function restoreSession(savedId) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await api.getInformation(savedId);
      setSessionId(savedId);
      changeLanguage(saved.language || "en");
      setInformation(saved.information);
      setForm(formFromInformation(saved.information));
      setResponses(saved.responses || []);
      setPatientQuestions(saved.patient_questions || []);
      setDocuments(saved.documents || []);
      setSummaryRecord(saved.summary || null);
      setTranscriptRecord(saved.transcript || null);
      setDoctorRecommendations(saved.doctor_recommendations || null);
      setPatientRecommendations(saved.patient_recommendations || null);
      setConsultationApproval(saved.approval || null);
      setRecordingConsent(Boolean(saved.recording_consent_at));
      setRecordingMetadata(saved.recording || null);
      if (saved.patient_id) {
        setSelectedPatient(await api.getPatient(saved.patient_id));
        setPage(
          saved.summary
            ? saved.doctor_recommendations
              ? saved.approval?.approved ? "approval" : "recommendations"
              : saved.patient_recommendations ? "patient-recommendations" : "doctor-summary"
            : saved.transcript
              ? "transcript"
              : "live",
        );
      } else {
        setPage(saved.summary ? "summary" : saved.information ? "conversation" : "information");
      }
    } catch (requestError) {
      if (requestError.status === 404) {
        sessionStorage.removeItem("patientSessionId");
        setSessionId("");
        setNotice(tr(language, "The saved session has expired or was deleted. Start a new interaction."));
      } else {
        setSessionId(savedId);
        setError(localizedError(requestError, language));
      }
    } finally {
      setBusy(false);
      setRestoreChecked(true);
    }
  }

  useEffect(() => {
    const savedId = sessionStorage.getItem("patientSessionId");
    if (savedId) {
      setSessionId(savedId);
      restoreSession(savedId);
    } else {
      setRestoreChecked(true);
      loadDashboard();
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = language === "te" ? "te" : "en";
  }, [language]);

  async function beginSession(selectedLanguage) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await api.createSession(selectedLanguage);
      changeLanguage(selectedLanguage);
      sessionStorage.setItem("patientSessionId", created.session_id);
      setSessionId(created.session_id);
      setSelectedPatient(null);
      setInformation(null);
      setResponses([]);
      setPatientQuestions([]);
      setDocuments([]);
      setSummaryRecord(null);
      setTranscriptRecord(null);
      setDoctorRecommendations(null);
      setPatientRecommendations(null);
      setConsultationApproval(null);
      setPdfUrl("");
      setConsent(false);
      setRecordingConsent(false);
      setRecordingMetadata(null);
      setSelectedPatient(null);
      setPage("information");
    } catch (requestError) {
      setError(localizedError(requestError, selectedLanguage));
    } finally {
      setBusy(false);
    }
  }

  async function saveInformationAndContinue(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const saved = await api.saveInformation(
        sessionId,
        informationFromForm(form),
      );
      setInformation(saved.information);
      setResponses((current) =>
        current.length
          ? current
          : STANDARD_QUESTIONS[language].map((question) => ({
              question,
              answer: "",
              original_transcription: "",
            })),
      );
      setPage("conversation");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function saveResponsesAndContinue() {
    setBusy(true);
    setError("");
    try {
      const normalized = responses.map((response) => ({
        ...response,
        answer: response.answer.trim() || tr(language, "Not provided"),
      }));
      await api.saveResponses(sessionId, normalized);
      setResponses(normalized);
      setPage("documents");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function generateSummary() {
    if (!consent) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await api.saveResponses(
        sessionId,
        responses.map((response) => ({
          ...response,
          answer: response.answer.trim() || tr(language, "Not provided"),
        })),
      );
      setResponses(saved.responses);
      const generated = await api.generateSummary(sessionId);
      setSummaryRecord(generated);
      setConsultationApproval({ approved: false, approved_by: null, approved_at: null });
      setPdfUrl("");
      setPage(selectedPatient ? "doctor-summary" : "summary");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function regenerateSummary() {
    setBusy(true);
    setError("");
    try {
      const generated = await api.generateSummary(sessionId);
      setSummaryRecord(generated);
      setPdfUrl("");
      setNotice(tr(language, "A new AI-generated draft is ready for review."));
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function saveEditedSummary(updatedSummary, approved = false) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.updateSummary(sessionId, updatedSummary, approved);
      setSummaryRecord(saved);
      setNotice(tr(language, saved.is_edited ? "Manual edits saved." : "Summary saved."));
      return true;
    } catch (requestError) {
      setError(localizedError(requestError, language));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveDoctorRecommendations(recommendations) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.saveDoctorRecommendations(sessionId, recommendations);
      setDoctorRecommendations(saved);
      setConsultationApproval({ approved: false, approved_by: null, approved_at: null });
      setPage("approval");
      return true;
    } catch (requestError) {
      setError(localizedError(requestError, language));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function generatePatientRecommendations() {
    setBusy(true);
    setError("");
    try {
      const generated = await api.generatePatientRecommendations(sessionId);
      setPatientRecommendations(generated);
      setPage("patient-recommendations");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally { setBusy(false); }
  }

  async function savePatientRecommendations(recommendations) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.savePatientRecommendations(sessionId, recommendations);
      setPatientRecommendations(saved);
      setPage("recommendations");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally { setBusy(false); }
  }

  async function approveConsultation() {
    setBusy(true);
    setError("");
    try {
      const saved = await api.approveConsultation(sessionId, true);
      setConsultationApproval(saved);
      setSummaryRecord((current) => current
        ? { ...current, approved: true, approved_by: saved.approved_by, approved_at: saved.approved_at }
        : current);
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function createDoctorPdf() {
    setBusy(true);
    setError("");
    try {
      const pdf = await api.createPdf(sessionId);
      setPdfUrl(pdf.download_url);
      setPage("pdf");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function makePdf(updatedSummary, approved) {
    const saved = await saveEditedSummary(updatedSummary, approved);
    if (!saved) return;
    setBusy(true);
    setError("");
    try {
      const pdf = await api.createPdf(sessionId);
      setPdfUrl(pdf.download_url);
      setPage("pdf");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  async function endSession() {
    if (!window.confirm(tr(language, "Are you sure you want to delete this consultation session and its associated data? This action cannot be undone."))) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.deleteSession(sessionId);
      sessionStorage.removeItem("patientSessionId");
      setSessionId("");
      setInformation(null);
      setForm(EMPTY_FORM);
      setResponses([]);
      setPatientQuestions([]);
      setDocuments([]);
      setSummaryRecord(null);
      setTranscriptRecord(null);
      setDoctorRecommendations(null);
      setPatientRecommendations(null);
      setConsultationApproval(null);
      setPdfUrl("");
      setPage("home");
      setSelectedPatient(null);
      setPatientConsultations([]);
      setRecordingMetadata(null);
      setRecordingConsent(false);
      setConsent(false);
      setError("");
      setNotice(tr(language, "Session data deleted successfully."));
      await loadDashboard();
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }

  function navigateHome() {
    const hasUnsavedPatient = page === "patient-registration" &&
      Object.keys(EMPTY_PATIENT_FORM).some(
        (field) => patientForm[field] !== EMPTY_PATIENT_FORM[field],
      );
    const hasActiveSession = Boolean(sessionId) &&
      page !== "home" &&
      page !== "patient-details";
    if (
      (hasUnsavedPatient || hasActiveSession) &&
      !window.confirm(tr(language, "Return to Home? Your current session will remain saved, but unsaved changes may be lost."))
    ) {
      return;
    }
    setError("");
    setPage("home");
  }

  if (!restoreChecked) {
    return <main className="loading-screen">{tr(language, "Restoring your local session…")}</main>;
  }

  return (
    <div className="app-shell">
      <header className="site-header">
        <a
          className="brand"
          href="#home"
          onClick={(event) => {
            event.preventDefault();
            if (!sessionId) setPage("home");
          }}
        >
          <span className="brand-mark" aria-hidden="true">C</span>
          <span>CareNote <small>Doctor consultation assistant</small></span>
        </a>
        {page !== "home" && (
          <button
            className="button button-secondary header-home"
            type="button"
            onClick={navigateHome}
            disabled={busy}
          >
            {tr(language, "Home")}
          </button>
        )}
        <div className="header-note">
          {doctor?.name || "Local Doctor"} · Local prototype
          <select
            aria-label="Interface language"
            value={language}
            onChange={(event) => changeLanguage(event.target.value)}
          >
            <option value="en">English</option>
            <option value="te">తెలుగు</option>
          </select>
        </div>
      </header>

      {showLegacyStepper && (
        <nav className="stepper" aria-label={tr(language, "Consultation progress")}>
          {STEPS.map((step, index) => (
            <div
              className={`step ${index === activeStep ? "active" : ""} ${index < activeStep ? "complete" : ""}`}
              key={step}
              aria-current={index === activeStep ? "step" : undefined}
            >
              <span className="step-number">{index < activeStep ? "✓" : index + 1}</span>
              <span>{tr(language, step)}</span>
            </div>
          ))}
        </nav>
      )}

      <main className="main-content">
        {error && (
          <div className="alert alert-error" role="alert">
            <strong>
              {isTemporaryGeminiUnavailable
                ? tr(language, "Gemini is temporarily unavailable.")
                : tr(language, "Something went wrong.")}
            </strong>{" "}
            {isTemporaryGeminiUnavailable
              ? error.slice(TEMPORARY_GEMINI_ERROR_PREFIX.length).trim()
              : error}
          </div>
        )}
        {notice && <div className="alert alert-success" role="status">{notice}</div>}

        {page === "home" && (
          <DoctorDashboardPage
            busy={busy}
            doctor={doctor}
            patients={patients}
            consultations={consultations}
            onAddPatient={() => {
              setPatientForm(EMPTY_PATIENT_FORM);
              setPage("patient-registration");
            }}
            onSelectPatient={openPatient}
            onOpenConsultation={(consultationId) => restoreSession(consultationId)}
            onStartLegacy={beginSession}
            language={language}
            onRefresh={loadDashboard}
          />
        )}
        {page === "patient-registration" && (
          <PatientRegistrationPage
            form={patientForm}
            setForm={setPatientForm}
            busy={busy}
            onBack={() => setPage("home")}
            onSubmit={savePatient}
          />
        )}
        {page === "patient-details" && selectedPatient && (
          <PatientDetailsPage
            patient={selectedPatient}
            consultationId={sessionId}
            consultations={patientConsultations}
            busy={busy}
            onBack={() => setPage("home")}
            onStart={() => startConsultation(selectedPatient)}
          />
        )}
        {page === "live" && selectedPatient && (
          <LiveConsultationPage
            patient={selectedPatient}
            sessionId={sessionId}
            recordingConsent={recordingConsent}
            onRecordingConsentChange={updateRecordingConsent}
            recordingMetadata={recordingMetadata}
            onRecordingMetadata={setRecordingMetadata}
            busy={busy}
            language={language}
            onTranscribe={transcribeConsultation}
            onBack={() => setPage("patient-details")}
            onContinue={saveTranscriptAndContinue}
          />
        )}
        {page === "transcript" && transcriptRecord && (
          <TranscriptReviewPage
            record={transcriptRecord}
            busy={busy}
            language={language}
            onBack={() => setPage("live")}
            onSave={saveTranscriptEdit}
            onContinue={() => setPage("documents")}
          />
        )}
        {page === "doctor-summary" && summaryRecord && (
          <DoctorSummaryPage
            record={summaryRecord}
            busy={busy}
            onBack={() => setPage("transcript")}
            onSave={saveEditedSummary}
            onContinue={generatePatientRecommendations}
          />
        )}
        {page === "patient-recommendations" && patientRecommendations && (
          <PatientRecommendationsPage
            record={patientRecommendations}
            busy={busy}
            onBack={() => setPage("doctor-summary")}
            onRegenerate={generatePatientRecommendations}
            onSave={savePatientRecommendations}
          />
        )}
        {page === "recommendations" && summaryRecord && (
          <DoctorRecommendationsPage
            record={doctorRecommendations}
            busy={busy}
            onBack={() => setPage(patientRecommendations ? "patient-recommendations" : "doctor-summary")}
            onContinue={saveDoctorRecommendations}
          />
        )}
        {page === "approval" && summaryRecord && (
          <ConsultationApprovalPage
            patient={selectedPatient}
            summary={summaryRecord.summary}
            recommendations={doctorRecommendations}
            approval={consultationApproval}
            doctor={doctor}
            busy={busy}
            signatureApi={api}
            onSignatureChanged={() => {
              setConsultationApproval({ approved: false, approved_by: null, approved_at: null });
              setSummaryRecord((current) => current ? { ...current, approved: false, approved_by: null, approved_at: null } : current);
            }}
            onBack={() => setPage("recommendations")}
            onApprove={approveConsultation}
            onGeneratePdf={createDoctorPdf}
          />
        )}
        {page === "information" && (
          <InformationPage
            form={form}
            setForm={setForm}
            busy={busy}
            language={language}
            onContinue={saveInformationAndContinue}
          />
        )}
        {page === "conversation" && (
          <ConversationPage
            responses={responses}
            setResponses={setResponses}
            patientQuestions={patientQuestions}
            setPatientQuestions={setPatientQuestions}
            sessionId={sessionId}
            recordingConsent={recordingConsent}
            onRecordingConsentChange={updateRecordingConsent}
            language={language}
            busy={busy}
            onBack={() => setPage("information")}
            onContinue={saveResponsesAndContinue}
          />
        )}
        {page === "documents" && (
          <DocumentsPage
            sessionId={sessionId}
            documents={documents}
            setDocuments={setDocuments}
            busy={busy}
            setBusy={setBusy}
            setError={setError}
            language={language}
            onBack={() => setPage(selectedPatient ? "transcript" : "conversation")}
            onContinue={() => setPage("review")}
          />
        )}
        {page === "review" && (
          <ReviewPage
            information={information}
            responses={responses}
            language={language}
            documents={documents}
            consent={consent}
            setConsent={setConsent}
            busy={busy}
            onBack={() => setPage("documents")}
            onGenerate={generateSummary}
          />
        )}
        {page === "summary" && summaryRecord && (
          <SummaryPage
            record={summaryRecord}
            language={language}
            busy={busy}
            onBack={() => setPage("review")}
            onRegenerate={regenerateSummary}
            onSave={saveEditedSummary}
            onMakePdf={makePdf}
          />
        )}
        {page === "pdf" && (
          <PdfPage
            sessionId={sessionId}
            pdfUrl={pdfUrl}
            language={language}
            busy={busy}
            onBack={() => setPage("summary")}
            onDeleteSession={endSession}
          />
        )}
        {sessionId && page !== "home" && (
          <p className="session-note">{tr(language, "Local session ID:")} <code>{sessionId}</code></p>
        )}
      </main>
      <footer className="site-footer">
        {tr(language, "AI-generated summaries are drafts for qualified physician review. This prototype is not a diagnostic service and is not production or regulatory compliant.")}
      </footer>
    </div>
  );
}

function PageHeading({ eyebrow, title, description }) {
  return (
    <div className="page-heading">
      <span className="eyebrow">{eyebrow}</span>
      <h1>{title}</h1>
      {description && <p>{description}</p>}
    </div>
  );
}

function DoctorDashboardPage({
  busy,
  doctor,
  patients,
  consultations,
  onAddPatient,
  onSelectPatient,
  onOpenConsultation,
  onStartLegacy,
  language,
  onRefresh,
}) {
  return (
    <section className="content-card doctor-dashboard">
      <div className="dashboard-welcome">
        <div>
          <span className="eyebrow">DOCTOR WORKSPACE</span>
          <h1>Good day, {doctor?.name || "Doctor"}</h1>
          <p>
            {doctor?.specialty || "Consultations"}{doctor?.clinic ? ` · ${doctor.clinic}` : ""}
          </p>
        </div>
        <div className="button-group">
          <button className="button button-secondary" type="button" onClick={onRefresh} disabled={busy}>
            Refresh
          </button>
          <button className="button button-primary" type="button" onClick={onAddPatient} disabled={busy}>
            Register patient
          </button>
        </div>
      </div>
      <div className="dashboard-stats">
        <div><b>{patients.length}</b><span>Patients</span></div>
        <div><b>{consultations.length}</b><span>Consultations</span></div>
        <div><b>{consultations.filter((item) => item.status === "in_progress").length}</b><span>In progress</span></div>
      </div>
      <section className="dashboard-section">
        <div className="section-title"><h2>Patients</h2><span>{patients.length} registered</span></div>
        {patients.length ? (
          <div className="dashboard-list">
            {patients.map((patient) => (
              <article className="dashboard-row" key={patient.patient_id}>
                <div className="patient-avatar" aria-hidden="true">{patient.name.slice(0, 1).toUpperCase()}</div>
                <div className="dashboard-row-copy">
                  <b>{patient.name}</b>
                  <small>
                    {patient.age == null ? "Age not provided" : `${patient.age} years`}
                    {patient.gender ? ` · ${patient.gender}` : ""}
                    {patient.contact_information ? ` · ${patient.contact_information}` : ""}
                  </small>
                </div>
                <button className="button button-secondary" type="button" onClick={() => onSelectPatient(patient)}>
                  View history
                </button>
              </article>
            ))}
          </div>
        ) : (
          <div className="dashboard-empty">
            <b>No patients registered yet</b>
            <p>Add a patient record before starting a consultation.</p>
            <button className="button button-primary" type="button" onClick={onAddPatient}>Register first patient</button>
          </div>
        )}
      </section>
      <section className="dashboard-section">
        <div className="section-title"><h2>Recent consultations</h2><span>{consultations.length} records</span></div>
        {consultations.length ? (
          <div className="dashboard-list">
            {consultations.slice(0, 8).map((consultation) => (
              <article className="dashboard-row consultation-row" key={consultation.consultation_id}>
                <div className="dashboard-row-copy">
                  <b>{consultation.patient_name}</b>
                  <small>{new Date(consultation.started_at).toLocaleString(language === "te" ? "te-IN" : "en-US")}</small>
                </div>
                <span className={`consultation-status status-${consultation.status}`}>{consultation.status.replace("_", " ")}</span>
                <button className="button button-quiet" type="button" onClick={() => onOpenConsultation(consultation.consultation_id)}>
                  Open
                </button>
              </article>
            ))}
          </div>
        ) : (
          <div className="dashboard-empty"><p>No consultations have been recorded.</p></div>
        )}
      </section>
      <button className="text-button legacy-entry" type="button" onClick={() => onStartLegacy(language)}>
        Open the existing standalone intake workflow
      </button>
      <p className="privacy-note">
        Local single-doctor prototype only. This build has no sign-in or production access control and must not be used with real patient data.
      </p>
    </section>
  );
}

function PatientRegistrationPage({ form, setForm, busy, onBack, onSubmit }) {
  const update = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));
  const listFields = [
    ["medical_history", "Relevant medical history"],
    ["existing_conditions", "Existing conditions"],
    ["previous_surgeries", "Previous surgeries"],
    ["current_medications", "Current medications"],
    ["allergies", "Known allergies"],
  ];
  return (
    <section className="content-card">
      <PageHeading eyebrow="PATIENT MANAGEMENT" title="Register a patient" description="Enter only information provided or confirmed by the patient. Each patient record remains associated with this local doctor profile." />
      <form className="form-grid" onSubmit={onSubmit}>
        <label className="field">
          <span>Patient name *</span>
          <input required maxLength="120" value={form.name} onChange={update("name")} />
        </label>
        <label className="field">
          <span>Age</span>
          <input type="number" min="0" max="130" value={form.age} onChange={update("age")} />
        </label>
        <label className="field">
          <span>Gender</span>
          <select value={form.gender} onChange={update("gender")}>
            <option value="">Select gender</option>
            <option value="Male">Male</option>
            <option value="Female">Female</option>
            <option value="Other">Other</option>
          </select>
        </label>
        <label className="field">
          <span>Contact details</span>
          <input maxLength="200" value={form.contact_information} onChange={update("contact_information")} />
        </label>
        <div className="form-divider"><span>Medical history</span></div>
        {listFields.map(([key, label]) => (
          <label className="field" key={key}>
            <span>{label}</span>
            <textarea rows="3" value={form[key]} onChange={update(key)} placeholder="One item per line; leave blank if not provided" />
          </label>
        ))}
        <div className="form-actions full-width">
          <button className="button button-quiet" type="button" onClick={onBack}>Back to dashboard</button>
          <button className="button button-primary" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Save patient"}
          </button>
        </div>
      </form>
    </section>
  );
}

function PatientDetailsPage({ patient, consultations, busy, onBack, onStart }) {
  const items = [
    ["Relevant history", patient.medical_history],
    ["Existing conditions", patient.existing_conditions],
    ["Previous surgeries", patient.previous_surgeries],
    ["Current medications", patient.current_medications],
    ["Known allergies", patient.allergies],
  ];
  return (
    <section className="content-card">
      <PageHeading eyebrow="PATIENT RECORD" title={patient.name} description="Review patient-provided details and previous consultations before starting a new visit." />
      <div className="patient-detail-grid">
        <div><span>Age</span><b>{patient.age ?? "Not provided"}</b></div>
        <div><span>Gender</span><b>{patient.gender || "Not provided"}</b></div>
        <div><span>Contact</span><b>{patient.contact_information || "Not provided"}</b></div>
        <div><span>Patient ID</span><b className="detail-id">{patient.patient_id}</b></div>
      </div>
      <div className="review-grid patient-history-grid">
        {items.map(([label, values]) => (
          <section className="review-card" key={label}>
            <h2>{label}</h2>
            {values?.length ? values.map((value, index) => <p key={`${label}-${index}`}>{value}</p>) : <p className="muted">Not provided</p>}
          </section>
        ))}
      </div>
      <section className="dashboard-section">
        <div className="section-title"><h2>Consultation history</h2><span>{consultations.length} visits</span></div>
        {consultations.length ? consultations.map((item) => (
          <div className="history-item" key={item.consultation_id}>
            <span>{new Date(item.started_at).toLocaleString()}</span>
            <b>{item.status.replace("_", " ")}</b>
            <code>{item.consultation_id}</code>
          </div>
        )) : <p className="muted">No previous consultations.</p>}
      </section>
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack}>Back to dashboard</button>
        <button className="button button-primary" type="button" onClick={onStart} disabled={busy}>Start consultation</button>
      </div>
    </section>
  );
}

function formatDuration(seconds) {
  const total = Math.floor(seconds || 0);
  return `${String(Math.floor(total / 3600)).padStart(2, "0")}:${String(Math.floor((total % 3600) / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

function LiveConsultationPage({
  patient,
  sessionId,
  recordingConsent,
  onRecordingConsentChange,
  recordingMetadata,
  onRecordingMetadata,
  busy,
  onTranscribe,
  onBack,
  onContinue,
}) {
  const [status, setStatus] = useState(() =>
    recordingMetadata?.status === "recording" ||
    recordingMetadata?.status === "paused" ||
    recordingMetadata?.status === "stopped"
      ? "stopped"
      : "idle",
  );
  const [duration, setDuration] = useState(recordingMetadata?.duration_seconds || 0);
  const [transcriptDraft, setTranscriptDraft] = useState("");
  const [localError, setLocalError] = useState("");
  const [finalizing, setFinalizing] = useState(false);
  const startingRef = useRef(false);
  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const uploadQueueRef = useRef(Promise.resolve());
  const metadataQueueRef = useRef(Promise.resolve());
  const uploadErrorRef = useRef(null);
  const chunkIndexRef = useRef(recordingMetadata?.audio_chunk_count || 0);
  const byteCountRef = useRef(recordingMetadata?.byte_count || 0);
  const mimeTypeRef = useRef(recordingMetadata?.mime_type || "");
  const durationRef = useRef(duration);

  useEffect(() => {
    durationRef.current = duration;
  }, [duration]);

  useEffect(() => {
    if (status !== "recording") return undefined;
    const timer = window.setInterval(() => setDuration((value) => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [status]);

  useEffect(() => () => {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  async function storeMetadata(nextStatus) {
    const metadata = {
      status: nextStatus,
      duration_seconds: durationRef.current,
      mime_type: mimeTypeRef.current,
      byte_count: byteCountRef.current,
    };
    const request = metadataQueueRef.current.then(
      () => api.saveRecordingMetadata(sessionId, metadata),
      () => api.saveRecordingMetadata(sessionId, metadata),
    );
    metadataQueueRef.current = request.then(
      () => undefined,
      () => undefined,
    );
    const saved = await request;
    onRecordingMetadata(saved.recording);
  }

  async function startRecording() {
    if (startingRef.current || status === "recording" || status === "paused") return;
    setLocalError("");
    if (!recordingConsent) {
      setLocalError("Explicit patient recording consent is required.");
      return;
    }
    startingRef.current = true;
    setStatus("initializing");
    let stream = null;
    let started = false;
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error("Microphone access is not available in this browser.");
      }
      if (typeof MediaRecorder === "undefined") {
        throw new Error("Audio recording is not supported by this browser.");
      }
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const preferredType = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(stream, preferredType ? { mimeType: preferredType } : undefined);
      mediaRecorderRef.current = recorder;
      mimeTypeRef.current = recorder.mimeType || "audio/webm";
      uploadErrorRef.current = null;
      recorder.ondataavailable = (event) => {
        if (!event.data.size) return;
        const index = chunkIndexRef.current++;
        const chunkDuration = durationRef.current;
        uploadQueueRef.current = uploadQueueRef.current.then(async () => {
          try {
            const result = await api.uploadAudioChunk(
              sessionId,
              event.data,
              index,
              chunkDuration,
            );
            byteCountRef.current += result.byte_count;
          } catch (requestError) {
            uploadErrorRef.current = requestError;
            setLocalError(localizedError(requestError, "en"));
          }
        });
      };
      recorder.onerror = () => {
        setLocalError("Audio recording failed. Check microphone access and retry.");
        if (recorder.state !== "inactive") recorder.stop();
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        if (streamRef.current === stream) streamRef.current = null;
        setStatus("stopped");
        setFinalizing(true);
        try {
          await uploadQueueRef.current;
          await storeMetadata("stopped");
          if (uploadErrorRef.current) throw uploadErrorRef.current;
        } catch (requestError) {
          setLocalError(localizedError(requestError, "en"));
        } finally {
          setFinalizing(false);
        }
      };
      recorder.start(10000);
      started = true;
      setStatus("recording");
      try {
        await storeMetadata("recording");
      } catch {
        setLocalError("Recording started, but its status could not be saved. Audio chunks will continue uploading.");
      }
    } catch (requestError) {
      const recorder = mediaRecorderRef.current;
      if (!started) {
        if (recorder && recorder.state !== "inactive") recorder.stop();
        stream?.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        mediaRecorderRef.current = null;
        setStatus("idle");
      }
      if (requestError?.name === "NotAllowedError" || requestError?.name === "PermissionDeniedError") {
        setLocalError("Microphone permission was denied. Allow access and retry.");
      } else if (requestError?.name === "NotFoundError" || requestError?.name === "DevicesNotFoundError") {
        setLocalError("No microphone was found. Connect a microphone and retry.");
      } else {
        setLocalError(requestError?.message || "The microphone could not be accessed. Check its connection and permission.");
      }
    } finally {
      startingRef.current = false;
    }
  }

  async function pauseRecording() {
    const recorder = mediaRecorderRef.current;
    if (!recorder || recorder.state !== "recording") return;
    recorder.pause();
    setStatus("paused");
    try {
      await storeMetadata("paused");
    } catch (requestError) {
      setLocalError(localizedError(requestError, "en"));
    }
  }

  async function resumeRecording() {
    const recorder = mediaRecorderRef.current;
    if (!recorder || recorder.state !== "paused") return;
    recorder.resume();
    setStatus("recording");
    try {
      await storeMetadata("recording");
    } catch (requestError) {
      setLocalError(localizedError(requestError, "en"));
    }
  }

  function stopRecording() {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }

  return (
    <section className="content-card live-consultation">
      <PageHeading eyebrow="LIVE CONSULTATION" title={`Consultation with ${patient.name}`} description="Record the natural conversation only after consent. After recording stops, Shruti can transcribe the saved audio locally for doctor review." />
      <div className="consultation-meta">
        <span><b>Consultation ID</b><code>{sessionId}</code></span>
        <span><b>Started</b>{new Date(recordingMetadata?.updated_at || Date.now()).toLocaleString()}</span>
      </div>
      <label className="consent-box">
        <input
          type="checkbox"
          checked={recordingConsent}
          disabled={busy || status === "initializing" || status === "recording" || status === "paused"}
          onChange={(event) => onRecordingConsentChange(event.target.checked)}
        />
        <span>
          <b>Patient consent to record</b>
          <small>Confirm that the patient has explicitly agreed to audio recording. This is separate from consent to send information to Gemini.</small>
        </span>
      </label>
      <div className={`recording-panel recording-${status}`}>
        <span className="recording-indicator" aria-hidden="true" />
        <div><b>{status === "initializing" ? "Requesting microphone…" : status === "recording" ? "Recording" : status === "paused" ? "Paused" : status === "stopped" ? "Recording stopped" : "Ready to record"}</b><small>{status === "recording" ? "Audio is being captured and saved locally in chunks." : status === "initializing" ? "Waiting for microphone permission." : "Check consent and microphone access before starting."}</small></div>
        <strong className="recording-duration">{formatDuration(duration)}</strong>
      </div>
      {localError && <p className="alert alert-error" role="alert">{localError}</p>}
      <div className="recording-controls">
        {(status === "idle" || status === "initializing") && <button className="button button-primary" type="button" disabled={!recordingConsent || busy || status === "initializing" || finalizing} onClick={startRecording}>{status === "initializing" ? "Requesting microphone…" : "Start recording"}</button>}
        {status === "recording" && <>
          <button className="button button-secondary" type="button" onClick={pauseRecording}>Pause</button>
          <button className="button button-danger" type="button" onClick={stopRecording}>Stop recording</button>
        </>}
        {status === "paused" && <>
          <button className="button button-primary" type="button" onClick={resumeRecording}>Resume</button>
          <button className="button button-danger" type="button" onClick={stopRecording}>Stop recording</button>
        </>}
        {status === "stopped" && <button className="button button-secondary" type="button" disabled={!recordingConsent || busy || finalizing} onClick={startRecording}>Start a new recording</button>}
      </div>
      {status === "stopped" && (
        <div className="transcription-action">
          <button
            className="button button-primary"
            type="button"
            disabled={!recordingConsent || busy || finalizing || !recordingMetadata?.audio_chunk_count}
            onClick={onTranscribe}
          >
            {busy ? "Transcribing with Shruti…" : "Transcribe / retry with Shruti"}
          </button>
          <small role="status">
            {busy
              ? "Preparing the saved audio and running the local Telugu model. This may take a little while."
              : "The saved recording is transcribed locally. Review and correct the result before generating a clinical summary."}
          </small>
        </div>
      )}
      <label className="field transcript-draft">
        <span>Consultation transcript or notes</span>
        <small>Transcribe the saved recording with Shruti, or enter/paste a transcript manually. Raw content is retained separately from punctuation and doctor edits.</small>
        <textarea rows="10" maxLength="100000" value={transcriptDraft} onChange={(event) => setTranscriptDraft(event.target.value)} placeholder="Enter the conversation transcript or consultation notes…" />
      </label>
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack} disabled={status === "recording" || status === "paused"}>Back to patient record</button>
        <button className="button button-primary" type="button" disabled={busy || finalizing || status === "recording" || status === "paused"} onClick={() => onContinue(transcriptDraft)}>
          {busy || finalizing ? "Saving…" : "Continue to transcript review"}
        </button>
      </div>
    </section>
  );
}

function TranscriptReviewPage({ record, busy, onBack, onSave, onContinue }) {
  const [editedTranscript, setEditedTranscript] = useState(record.edited_transcript);
  useEffect(() => setEditedTranscript(record.edited_transcript), [record]);
  const hasChanges = editedTranscript !== record.edited_transcript;

  async function saveAndContinue() {
    const saved = await onSave(editedTranscript);
    if (!saved) return;
    onContinue();
  }

  return (
    <section className="content-card">
      <PageHeading eyebrow="TRANSCRIPT REVIEW" title="Review and correct the transcript" description="Original recognition text and rule-processed text are preserved separately. Editing below changes only the doctor-reviewed transcript." />
      <div className="transcript-source">
        <label className="field">
          <span>Original transcript</span>
          <textarea rows="6" value={record.raw_transcript || ""} readOnly />
        </label>
        <label className="field">
          <span>Rule-processed transcript</span>
          <textarea rows="6" value={record.processed_transcript || ""} readOnly />
        </label>
      </div>
      <label className="field">
        <span>Doctor-corrected transcript</span>
        <small>Speaker identities are not inferred. Add explicit “Doctor:” or “Patient:” labels only when confirmed.</small>
        <textarea rows="10" maxLength="100000" value={editedTranscript} onChange={(event) => setEditedTranscript(event.target.value)} />
      </label>
      {record.segments?.length > 0 && (
        <section className="summary-section">
          <h2>Available segment timestamps and labels</h2>
          {record.segments.map((segment, index) => (
            <p key={`segment-${index}`}>
              {segment.start_seconds == null ? "" : `${formatDuration(segment.start_seconds)} `}
              {segment.speaker ? `${segment.speaker}: ` : ""}
              {segment.text}
            </p>
          ))}
        </section>
      )}
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack}>Back to recording</button>
        <div className="button-group">
          <button className="button button-secondary" type="button" disabled={busy || !hasChanges} onClick={() => onSave(editedTranscript)}>Save transcript</button>
          <button className="button button-primary" type="button" disabled={busy} onClick={saveAndContinue}>Continue to consultation notes</button>
        </div>
      </div>
    </section>
  );
}

function DoctorSummaryPage({ record, busy, onBack, onSave, onContinue }) {
  const [draft, setDraft] = useState(record.summary.ai_generated_clinical_summary || "");
  useEffect(() => {
    setDraft(record.summary.ai_generated_clinical_summary || "");
  }, [record]);
  const changed = draft !== record.summary.ai_generated_clinical_summary;
  const updatedSummary = {
    ...record.summary,
    ai_generated_clinical_summary: draft,
  };

  async function continueToRecommendations() {
    if (changed) {
      const saved = await onSave(updatedSummary, false);
      if (!saved) return;
    }
    onContinue();
  }

  return (
    <section className="content-card">
      <PageHeading eyebrow="AI CLINICAL SUMMARY" title="Review the AI-generated draft" description="This structured summary is a draft based on the corrected transcript and patient record. It is not a diagnosis; the doctor remains responsible for clinical decisions." />
      <SummaryPatientCard information={record.summary.patient_information} language="en" />
      <SummarySection title="Patient-reported information" items={record.summary.patient_reported_information} language="en" />
      <SummarySection title="Chief complaints" items={record.summary.chief_complaints} language="en" />
      <SummarySection title="Symptoms and duration" text={record.summary.history_of_present_illness} language="en" />
      <SummarySection title="Associated symptoms" items={record.summary.associated_symptoms} language="en" />
      <SummarySection title="Relevant medical history" items={record.summary.relevant_medical_history} language="en" />
      <SummarySection title="Doctor observations (explicitly labeled statements only)" items={record.summary.doctor_observations} language="en" />
      <SummarySection title="AI-generated suggestions for doctor review — not diagnoses" items={record.summary.ai_generated_suggestions} language="en" />
      <SummarySection title="Missing or unclear information" items={record.summary.missing_or_unavailable_information} language="en" />
      <label className="field ai-summary-editor">
        <span>AI-generated clinical summary · editable by the doctor</span>
        <small>Changes remain visibly identified as doctor edits; the original AI draft is retained.</small>
        <textarea rows="9" value={draft} onChange={(event) => setDraft(event.target.value)} />
      </label>
      <p className="draft-disclaimer">AI-generated suggestions are informational only. Do not treat them as confirmed findings, diagnoses, or prescriptions.</p>
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack}>Back to transcript</button>
        <div className="button-group">
          {changed && <button className="button button-secondary" type="button" disabled={busy} onClick={() => onSave(updatedSummary, false)}>Save summary edits</button>}
          <button className="button button-primary" type="button" disabled={busy} onClick={continueToRecommendations}>Continue to AI patient recommendations</button>
        </div>
      </div>
    </section>
  );
}

function PatientRecommendationsPage({ record, busy, onBack, onRegenerate, onSave }) {
  const [draft, setDraft] = useState(record);
  useEffect(() => setDraft(record), [record]);
  const categories = [
    ["lifestyle", "Lifestyle"], ["home_care", "Home Care"], ["medical", "Medical"],
  ];
  function updateItem(category, id, change) {
    setDraft((current) => ({
      ...current,
      [category]: { ...current[category], items: current[category].items.map((item) =>
        item.recommendation_id === id ? { ...item, ...change, ...(change.text !== undefined ? { edited: true } : {}) } : item,
      ) },
    }));
  }
  return (
    <section className="content-card">
      <PageHeading eyebrow="PATIENT RECOMMENDATIONS" title="Review AI generated recommendations" description="These are AI generated suggestions, not a diagnosis or prescription. Edit each item and approve or reject it before saving." />
      <p className="draft-disclaimer">Medical options are for the treating doctor to evaluate. Medication changes require doctor review. No drug dosages are generated.</p>
      {draft.insufficient_information?.length > 0 && <section className="summary-section"><h2>Insufficient information / further evaluation</h2>{draft.insufficient_information.map((item, i) => <p key={i}>{item}</p>)}</section>}
      {categories.map(([key, title]) => (
        <section className="summary-section ai-content" key={key}>
          <h2>{title} <small>· AI generated suggestions</small></h2>
          {draft[key].items.length ? draft[key].items.map((item) => (
            <article className="recommendation-item" key={item.recommendation_id}>
              <label className="field"><span>{title} recommendation</span><textarea rows="2" maxLength="3000" value={item.text} onChange={(event) => updateItem(key, item.recommendation_id, { text: event.target.value })} /></label>
              <p>Status: {item.status}{item.edited ? " · Doctor edited" : " · AI generated"}</p>
              <div className="button-group">
                <button type="button" className={`button ${item.status === "approved" ? "button-primary" : "button-secondary"}`} onClick={() => updateItem(key, item.recommendation_id, { status: "approved" })}>Approve</button>
                <button type="button" className={`button ${item.status === "rejected" ? "button-primary" : "button-quiet"}`} onClick={() => updateItem(key, item.recommendation_id, { status: "rejected" })}>Reject</button>
              </div>
            </article>
          )) : <p className="muted">No recommendations generated in this category.</p>}
        </section>
      ))}
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack}>Back to summary</button>
        <div className="button-group">
          <button className="button button-secondary" type="button" disabled={busy} onClick={onRegenerate}>Regenerate</button>
          <button className="button button-primary" type="button" disabled={busy} onClick={() => onSave({ lifestyle: draft.lifestyle, home_care: draft.home_care, medical: draft.medical, insufficient_information: draft.insufficient_information })}>Save reviewed recommendations</button>
        </div>
      </div>
    </section>
  );
}

function DoctorRecommendationsPage({ record, busy, onBack, onContinue }) {
  const fields = [
    ["doctor_assessment", "Doctor-approved assessment"],
    ["precautions", "Precautions"],
    ["lifestyle_recommendations", "Lifestyle recommendations"],
    ["dietary_instructions", "Dietary instructions"],
    ["follow_up_instructions", "Follow-up instructions"],
    ["additional_observations", "Additional observations"],
  ];
  const [form, setForm] = useState(() => Object.fromEntries(
    fields.map(([key]) => [key, record?.[key] || ""]),
  ));
  useEffect(() => {
    setForm(Object.fromEntries(fields.map(([key]) => [key, record?.[key] || ""])));
  }, [record]);

  return (
    <section className="content-card">
      <PageHeading eyebrow="DOCTOR-ENTERED CONTENT" title="Precautions and recommendations" description="These fields are entered or confirmed by the doctor. They are never generated or completed by AI." />
      <form className="form-grid" onSubmit={(event) => {
        event.preventDefault();
        onContinue(form);
      }}>
        {fields.map(([key, label]) => (
          <label className="field full-width" key={key}>
            <span>{label}</span>
            <textarea rows={key === "doctor_assessment" ? 4 : 3} maxLength="10000" value={form[key]} onChange={(event) => setForm((current) => ({ ...current, [key]: event.target.value }))} placeholder="Enter only what you have reviewed or confirmed" />
          </label>
        ))}
        <div className="form-actions full-width">
          <button className="button button-quiet" type="button" onClick={onBack}>Back to AI summary</button>
          <button className="button button-primary" type="submit" disabled={busy}>{busy ? "Saving…" : "Save and review consultation"}</button>
        </div>
      </form>
    </section>
  );
}

function ConsultationApprovalPage({
  patient,
  consultationId,
  summary,
  recommendations,
  approval,
  doctor,
  busy,
  signatureApi,
  onSignatureChanged,
  onBack,
  onApprove,
  onGeneratePdf,
}) {
  const [confirmed, setConfirmed] = useState(Boolean(approval?.approved));
  const [signature, setSignature] = useState({ registered: false, preview_url: null });
  const [signatureError, setSignatureError] = useState("");
  const [signatureBusy, setSignatureBusy] = useState(false);
  useEffect(() => {
    signatureApi.getDoctorSignature().then(setSignature).catch((error) => setSignatureError(error.message));
  }, [signatureApi]);
  useEffect(() => setConfirmed(Boolean(approval?.approved)), [approval]);
  async function uploadSignature(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setSignatureBusy(true);
    setSignatureError("");
    try {
      setSignature(await signatureApi.uploadDoctorSignature(file));
      if (approval?.approved) {
        setConfirmed(false);
        onSignatureChanged?.();
      }
    } catch (error) {
      setSignatureError(error.message);
    } finally {
      setSignatureBusy(false);
      event.target.value = "";
    }
  }
  const sections = [
    ["Doctor-approved assessment", recommendations?.doctor_assessment],
    ["Precautions", recommendations?.precautions],
    ["Lifestyle recommendations", recommendations?.lifestyle_recommendations],
    ["Dietary instructions", recommendations?.dietary_instructions],
    ["Follow-up instructions", recommendations?.follow_up_instructions],
    ["Additional observations", recommendations?.additional_observations],
  ];
  return (
    <section className="content-card">
      <PageHeading eyebrow="FINAL REVIEW" title="Review and approve consultation" description="Verify AI-generated material and doctor-entered recommendations separately. Approval is recorded with the local doctor profile and timestamp." />
      <div className="summary-patient">
        <span className="eyebrow">PATIENT</span>
        <h2>{patient?.name || summary.patient_information.name}</h2>
        <p>Consultation ID: {consultationId}</p>
      </div>
      <section className="review-section ai-content">
        <h2>AI-generated clinical summary (draft)</h2>
        <p>{summary.ai_generated_clinical_summary || "Not provided"}</p>
        <h3>AI-generated suggestions for doctor review — not diagnoses</h3>
        {summary.ai_generated_suggestions?.length
          ? summary.ai_generated_suggestions.map((item, index) => <p key={`suggestion-${index}`}>{item}</p>)
          : <p className="muted">Not provided</p>}
      </section>
      <section className="review-section doctor-content">
        <h2>Doctor-entered and doctor-approved content</h2>
        {sections.map(([title, value]) => (
          <div className="approval-item" key={title}>
            <b>{title}</b><p>{value || "Not provided"}</p>
          </div>
        ))}
      </section>
      <section className="review-section signature-management">
        <h2>Doctor signature</h2>
        <p>{signature.registered ? "A signature is registered for this doctor account." : "No signature is registered. Upload your signature before approving and signing."}</p>
        {signature.registered && signature.preview_url && <img className="doctor-signature-preview" src={`${signature.preview_url}?v=${encodeURIComponent(doctor?.doctor_id || "")}`} alt="Registered doctor signature preview" />}
        <label className="button button-secondary signature-upload">
          {signatureBusy ? "Uploading…" : signature.registered ? "Replace signature" : "Upload signature"}
          <input type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" onChange={uploadSignature} disabled={signatureBusy || busy} />
        </label>
        <small>PNG or JPEG, up to 2 MB. The uploaded image is stored privately with this doctor profile.</small>
        {signatureError && <p className="alert alert-error" role="alert">{signatureError}</p>}
      </section>
      {approval?.approved && (
        <p className="alert alert-success" role="status">
          Approved by {doctor?.name || approval.approved_by} · {approval.approved_at ? new Date(approval.approved_at).toLocaleString() : "Timestamp unavailable"}
        </p>
      )}
      {!approval?.approved && (
        <label className="consent-box">
          <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
          <span>
            <b>Doctor approval</b>
            <small>I reviewed the transcript, summary, assessment, precautions, and follow-up information. This record reflects my clinical judgment.</small>
          </span>
        </label>
      )}
      <div className="form-actions">
        <button className="button button-quiet" type="button" onClick={onBack}>Edit recommendations</button>
        <div className="button-group">
          {!approval?.approved && <button className="button button-primary" type="button" disabled={!confirmed || busy || !signature.registered} onClick={onApprove}>Approve and Sign</button>}
          <button className="button button-primary" type="button" disabled={!approval?.approved || busy} onClick={onGeneratePdf}>Generate final PDF</button>
        </div>
      </div>
    </section>
  );
}

function HomePage({ busy, hasSavedSession, onStart, language, setLanguage }) {
  const te = language === "te";
  return (
    <section className="hero-card">
      <div className="hero-copy">
        <span className="eyebrow">{te ? "రోగి సమాచార సేకరణ" : "Patient intake · Clinical draft"}</span>
        <h1>{te ? "ప్రతి సంప్రదింపుకు స్పష్టమైన ప్రారంభం." : "A clearer starting point for every consultation."}</h1>
        <p>
          {te
            ? "భాషను ఎంచుకుని, మీ ఆరోగ్య సమస్యను మీ మాటల్లో చెప్పండి."
            : "Choose a language, share your health concerns, and prepare an AI-assisted summary for a physician."}
        </p>
        {!hasSavedSession && (
          <div className="language-options" role="radiogroup" aria-label={tr(language, "Choose a language")}>
            <button
              type="button"
              role="radio"
              aria-checked={language === "en"}
              className={`language-option ${language === "en" ? "selected" : ""}`}
              onClick={() => setLanguage("en")}
            >
              <b>{tr(language, "English")}</b><small>{tr(language, "English consultation")}</small>
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={language === "te"}
              className={`language-option ${language === "te" ? "selected" : ""}`}
              onClick={() => setLanguage("te")}
            >
              <b>తెలుగు</b><small>తెలుగు సంప్రదింపు</small>
            </button>
          </div>
        )}
        <button
          className="button button-primary button-large"
          onClick={() => hasSavedSession ? onStart() : onStart(language)}
          disabled={busy}
        >
          {busy
            ? (te ? "లోడ్ అవుతోంది…" : "Loading…")
            : hasSavedSession
              ? (te ? "సేవ్ చేసిన సెషన్‌ను తెరవండి" : "Retry saved session")
              : (te ? "సంప్రదింపును ప్రారంభించండి" : "Start a new patient interaction")}
          <span aria-hidden="true">→</span>
        </button>
        <p className="privacy-note">{tr(language, "Patient data is stored locally for this prototype. A question is sent to Google Gemini only after separate consent; the clinical summary and uploaded documents are sent only after consent at review.")}</p>
      </div>
      <div className="hero-side" aria-label={tr(language, "Workflow overview")}>
        <div className="workflow-item"><span>01</span><div><b>{tr(language, "Listen")}</b><small>{tr(language, "Patient-reported information")}</small></div></div>
        <div className="workflow-item"><span>02</span><div><b>{tr(language, "Review documents")}</b><small>{tr(language, "Relevant documents and history")}</small></div></div>
        <div className="workflow-item"><span>03</span><div><b>{tr(language, "Prepare")}</b><small>{tr(language, "Draft summary and PDF for a doctor")}</small></div></div>
        <div className="draft-badge"><span aria-hidden="true">✦</span> {tr(language, "Physician review required")}</div>
      </div>
    </section>
  );
}

function InformationPage({ form, setForm, busy, language, onContinue }) {
  const update = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));
  const invalidMessage = tr(language, "Please complete this field.");
  return (
    <section className="content-card">
      <PageHeading
        eyebrow={tr(language, "Step 1 of 6")}
        title={tr(language, "Patient information")}
        description={tr(language, "Enter the details available for this consultation. Unknown or unavailable details may be left blank.")}
      />
      <form className="form-grid" onSubmit={onContinue}>
        <label className="field">
          <span>{tr(language, "Patient name")} <b aria-hidden="true">*</b></span>
          <input required maxLength="120" value={form.name} onChange={update("name")} autoComplete="name" onInvalid={(event) => event.currentTarget.setCustomValidity(invalidMessage)} onInput={(event) => event.currentTarget.setCustomValidity("")} />
        </label>
        <label className="field">
          <span>{tr(language, "Age")} <small>{tr(language, "Optional")}</small></span>
          <input type="number" min="0" max="130" value={form.age} onChange={update("age")} />
        </label>
        <label className="field">
          <span>{tr(language, "Gender")} <small>{tr(language, "Optional")}</small></span>
          <input maxLength="80" value={form.gender} onChange={update("gender")} />
        </label>
        <label className="field">
          <span>{tr(language, "Contact information")} <small>{tr(language, "Optional")}</small></span>
          <input maxLength="200" value={form.contact_information} onChange={update("contact_information")} autoComplete="tel" />
        </label>
        <label className="field">
          <span>{tr(language, "Consultation date")}</span>
          <input type="date" required value={form.consultation_date} onChange={update("consultation_date")} onInvalid={(event) => event.currentTarget.setCustomValidity(invalidMessage)} onInput={(event) => event.currentTarget.setCustomValidity("")} />
        </label>
        <div className="form-divider"><span>{tr(language, "Medical history")}</span></div>
        <TextListField language={language} label={tr(language, "Existing medical conditions")} value={form.medical_conditions} onChange={update("medical_conditions")} />
        <TextListField language={language} label={tr(language, "Previous surgeries")} value={form.previous_surgeries} onChange={update("previous_surgeries")} />
        <TextListField language={language} label={tr(language, "Current medications")} value={form.current_medications} onChange={update("current_medications")} />
        <TextListField language={language} label={tr(language, "Known allergies")} value={form.known_allergies} onChange={update("known_allergies")} />
        <div className="form-actions full-width">
          <span className="muted">{tr(language, "Your statements are retained as provided.")}</span>
          <button className="button button-primary" type="submit" disabled={busy}>
            {busy ? tr(language, "Saving…") : tr(language, "Continue to questions")}
          </button>
        </div>
      </form>
    </section>
  );
}

function TextListField({ label, value, onChange, language }) {
  return (
    <label className="field">
      <span>{label} <small>{tr(language, "One item per line")}</small></span>
      <textarea rows="3" value={value} onChange={onChange} placeholder={tr(language, "Leave blank if unknown or not provided")} />
    </label>
  );
}

function ConversationPage({
  responses,
  setResponses,
  patientQuestions,
  setPatientQuestions,
  sessionId,
  recordingConsent,
  onRecordingConsentChange,
  language,
  busy,
  onBack,
  onContinue,
}) {
  const [index, setIndex] = useState(0);
  const [newQuestion, setNewQuestion] = useState("");
  const [recordingMode, setRecordingMode] = useState("");
  const [speechError, setSpeechError] = useState("");
  const [muted, setMuted] = useState(false);
  const [speechState, setSpeechState] = useState("idle");
  const [intakeComplete, setIntakeComplete] = useState(false);
  const [patientQuestionText, setPatientQuestionText] = useState("");
  const [askingPatientQuestion, setAskingPatientQuestion] = useState(false);
  const [patientQuestionConsent, setPatientQuestionConsent] = useState(false);
  const [adaptiveQuestionConsent, setAdaptiveQuestionConsent] = useState(false);
  const recognitionRef = useRef(null);
  const current = responses[index] || { question: "", answer: "", original_transcription: "" };
  const te = language === "te";
  const updateAnswer = (answer) => {
    setResponses((items) =>
      items.map((item, itemIndex) => itemIndex === index ? { ...item, answer } : item),
    );
  };
  const updateOriginalTranscription = (original_transcription) => {
    setResponses((items) =>
      items.map((item, itemIndex) => itemIndex === index
        ? { ...item, original_transcription }
        : item),
    );
  };

  async function speakText(text) {
    if (!text || muted) return;
    if (!("speechSynthesis" in window) || !window.SpeechSynthesisUtterance) {
      setSpeechError(tr(language, "Speech synthesis is not supported by this browser."));
      setSpeechState("idle");
      return;
    }
    const synthesis = window.speechSynthesis;
    setSpeechError("");
    setSpeechState("loading");
    synthesis.cancel();
    let voices = synthesis.getVoices();
    if (!voices.length) {
      await new Promise((resolve) => {
        let settled = false;
        const finish = () => {
          if (settled) return;
          settled = true;
          synthesis.removeEventListener?.("voiceschanged", finish);
          resolve();
        };
        synthesis.addEventListener?.("voiceschanged", finish);
        window.setTimeout(finish, 1000);
      });
      voices = synthesis.getVoices();
    }
    const requiredPrefix = te ? "te" : "en";
    const compatible = voices.filter((voice) =>
      voice.lang?.toLowerCase().startsWith(requiredPrefix),
    );
    if (!compatible.length) {
      setSpeechError(tr(language, te
        ? "A Telugu voice is not available on this device."
        : "An English voice is not available on this device."));
      setSpeechState("idle");
      return;
    }
    const preferredLocale = te ? "te-IN" : "en-US";
    const voice = compatible.find((item) => item.lang?.toLowerCase() === preferredLocale.toLowerCase())
      || compatible[0];
    const utterance = new window.SpeechSynthesisUtterance(text);
    utterance.lang = voice.lang;
    utterance.voice = voice;
    utterance.rate = 0.92;
    utterance.onstart = () => setSpeechState("speaking");
    utterance.onend = () => setSpeechState("idle");
    utterance.onerror = () => {
      setSpeechError(tr(language, "The question could not be played."));
      setSpeechState("idle");
    };
    synthesis.speak(utterance);
  }

  useEffect(() => {
    if (current.question && !muted) speakText(current.question);
  }, [index, current.question, language, muted]);

  async function formatAnswer(rawText) {
    if (!rawText.trim()) return;
    try {
      const formatted = await api.punctuate(rawText, language);
      updateAnswer(formatted.formatted_text);
    } catch (requestError) {
      setSpeechError(localizedError(requestError, language));
      updateAnswer(rawText);
    }
  }

  function startRecording(mode) {
    if (!recordingConsent) {
      setSpeechError(tr(language, "Consent is required before microphone access."));
      return;
    }
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setSpeechError(tr(language, "Voice recognition is not supported by this browser."));
      return;
    }
    setSpeechError("");
    const recognition = new SpeechRecognition();
    recognition.lang = te ? "te-IN" : "en-US";
    recognition.interimResults = true;
    recognition.continuous = false;
    let transcript = "";
    recognition.onresult = (event) => {
      transcript = Array.from(event.results)
        .map((result) => result[0].transcript)
        .join(" ")
        .trim();
      if (mode === "answer") {
        updateOriginalTranscription(transcript);
        updateAnswer(transcript);
      } else {
        setPatientQuestionText(transcript);
      }
    };
    recognition.onerror = (event) => {
      setRecordingMode("");
      setSpeechError(localizedRecognitionError(event.error, language));
    };
    recognition.onend = () => {
      setRecordingMode("");
      if (mode === "answer" && transcript) formatAnswer(transcript);
    };
    try {
      recognition.start();
      recognitionRef.current = recognition;
      setRecordingMode(mode);
    } catch {
      setRecordingMode("");
      setSpeechError(tr(language, "Recording failed. Please retry or type your response."));
    }
  }

  async function requestNextQuestion() {
    if (!adaptiveQuestionConsent) {
      setSpeechError(tr(language, "Patient consent is required before AI processing."));
      return;
    }
    try {
      const normalized = responses.map((response) => ({
        ...response,
        answer: response.answer.trim() || tr(language, "Not provided"),
      }));
      const saved = await api.saveResponses(sessionId, normalized);
      setResponses(saved.responses);
      const next = await api.nextQuestion(sessionId, language, true);
      setAdaptiveQuestionConsent(false);
      if (next.enough_information) {
        setIntakeComplete(true);
      } else {
        setResponses((items) => [
          ...items,
          { question: next.question, answer: "", original_transcription: "" },
        ]);
        setIndex(saved.responses.length);
      }
    } catch (requestError) {
      setSpeechError(localizedError(requestError, language));
    }
  }

  const addQuestion = () => {
    const question = newQuestion.trim();
    if (!question) return;
    setResponses((items) => [
      ...items,
      { question, answer: "", original_transcription: "" },
    ]);
    setIndex(responses.length);
    setNewQuestion("");
  };

  async function askPatientQuestion(event) {
    event.preventDefault();
    const question = patientQuestionText.trim();
    if (!question) return;
    setAskingPatientQuestion(true);
    setSpeechError("");
    try {
      const entry = await api.askPatientQuestion(sessionId, question, patientQuestionConsent);
      setPatientQuestions((items) => [...items, entry]);
      setPatientQuestionText("");
      await speakText(entry.answer);
    } catch (requestError) {
      setSpeechError(localizedError(requestError, language));
    } finally {
      setAskingPatientQuestion(false);
    }
  }

  const isLast = index >= responses.length - 1;
  const recording = Boolean(recordingMode);
  return (
    <section className="content-card">
      <PageHeading
        eyebrow={tr(language, "Step 2 of 6")}
        title={tr(language, "Patient conversation")}
        description={tr(language, "Answer one question at a time. You may use voice or text.")}
      />
      <label className="consent-box">
        <input
          type="checkbox"
          checked={recordingConsent}
          disabled={busy || recording}
          onChange={(event) => onRecordingConsentChange(event.target.checked)}
        />
        <span>
          <b>{tr(language, "Consent to use the microphone")}</b>
          <small>{tr(language, "I agree to use the microphone for this consultation. This consent is separate from sending information to Gemini.")}</small>
        </span>
      </label>
      {responses.length > 0 ? (
        <>
          <div className="question-count">
            {tr(language, "Question")} {index + 1} <span>{tr(language, "of")} {responses.length}</span>
          </div>
          <progress className="consultation-progress" max={responses.length} value={index + 1} aria-label={`${tr(language, "Question")} ${index + 1} ${tr(language, "of")} ${responses.length}`} />
          <div className="question-panel">
            <h2>{current.question}</h2>
            <div className="voice-status" role="status" aria-live="polite">
              {speechState !== "idle" && (
                <span className={`status-dot ${speechState === "loading" ? "loading-dot" : ""}`} />
              )}
              {speechState === "loading" && tr(language, "Preparing audio…")}
              {speechState === "speaking" && tr(language, "AI is speaking…")}
              {speechState === "paused" && tr(language, "Pause")}
              {(recordingMode === "answer" || recordingMode === "patient-question") && tr(language, "Listening…")}
              {speechError && tr(language, "Text input remains available.")}
            </div>
            <div className="voice-controls">
              <button className="button button-secondary" type="button" onClick={() => speakText(current.question)}>
                {tr(language, "Replay question")}
              </button>
              {speechState === "speaking" ? (
                <button className="button button-quiet" type="button" onClick={() => {
                  window.speechSynthesis.pause();
                  setSpeechState("paused");
                }}>{tr(language, "Pause")}</button>
              ) : speechState === "paused" ? (
                <button className="button button-quiet" type="button" onClick={() => {
                  window.speechSynthesis.resume();
                  setSpeechState("speaking");
                }}>{tr(language, "Resume")}</button>
              ) : null}
              <button className="button button-quiet" type="button" onClick={() => {
                if (!muted) window.speechSynthesis?.cancel();
                setMuted((value) => !value);
                setSpeechState("idle");
              }}>
                {muted ? tr(language, "Unmute") : tr(language, "Mute")}
              </button>
              {!recording ? (
                <button className="button button-primary" type="button" disabled={!recordingConsent} onClick={() => startRecording("answer")}>
                  {tr(language, current.original_transcription ? "Retry recording" : "Answer by voice")}
                </button>
              ) : (
                <button className="button button-danger" type="button" onClick={() => recognitionRef.current?.stop()}>
                  {tr(language, "Stop recording")}
                </button>
              )}
            </div>
            {speechError && <p className="alert alert-error" role="alert">{speechError}</p>}
            {current.original_transcription && (
              <label className="field transcription-original">
                <span>{tr(language, "Original transcription")}</span>
                <textarea rows="2" value={current.original_transcription} readOnly />
              </label>
            )}
            <label className="field">
              <span>{tr(language, "Patient response")}</span>
              <textarea
                rows="5"
                maxLength="5000"
                value={current.answer}
                onChange={(event) => updateAnswer(event.target.value)}
                placeholder={tr(language, "Record the patient's response in their own words…")}
                autoFocus
              />
            </label>
            <button className="text-button" type="button" onClick={() => updateAnswer(tr(language, "Not provided"))}>
              {tr(language, "Patient does not know / answer not provided")}
            </button>
          </div>
          {intakeComplete && (
            <p className="alert alert-success" role="status">{tr(language, "Intake appears complete")}</p>
          )}
          <div className="form-actions">
            <button className="button button-quiet" onClick={onBack}>{tr(language, "Back to patient details")}</button>
            <div className="button-group">
              <button
                className="button button-secondary"
                disabled={index === 0}
                onClick={() => setIndex((value) => Math.max(0, value - 1))}
              >{tr(language, "Previous")}</button>
              {isLast ? (
                <>
                  <div className="adaptive-question-consent">
                    <label className="consent-box">
                      <input type="checkbox" checked={adaptiveQuestionConsent} onChange={(event) => setAdaptiveQuestionConsent(event.target.checked)} />
                      <span>
                        <b>{tr(language, "Consent before sending consultation details to Gemini")}</b>
                        <small>{tr(language, "I agree to send the consultation details and previous answers to Gemini to prepare a follow-up question.")}</small>
                      </span>
                    </label>
                    <button className="button button-secondary" type="button" disabled={busy || intakeComplete || !adaptiveQuestionConsent} onClick={requestNextQuestion}>
                      {tr(language, "Ask an adaptive follow-up")}
                    </button>
                  </div>
                  <button className="button button-primary" disabled={busy} onClick={onContinue}>
                    {busy ? tr(language, "Saving…") : tr(language, "Continue to documents")}
                  </button>
                </>
              ) : (
                <button className="button button-primary" onClick={() => setIndex((value) => value + 1)}>
                  {tr(language, "Next question")}
                </button>
              )}
            </div>
          </div>
        </>
      ) : <p className="muted">{tr(language, "No questions are available. Return to patient details and continue again.")}</p>}

      <div className="add-question">
        <label className="field">
          <span>{tr(language, "Add a doctor/operator question")}</span>
          <input value={newQuestion} maxLength="500" onChange={(event) => setNewQuestion(event.target.value)} placeholder={tr(language, "Enter an additional question")} />
        </label>
        <button className="button button-secondary" onClick={addQuestion} disabled={!newQuestion.trim()}>
          {tr(language, "Add question")}
        </button>
      </div>

      <section className="patient-qa">
        <h2>{tr(language, "Ask AI a Question")}</h2>
        <p className="field-hint">{tr(language, "AI-generated health information is general and does not replace a clinician. It cannot diagnose, prescribe medicines, or recommend a dose.")}</p>
        <form className="patient-question-form" onSubmit={askPatientQuestion}>
          <label className="field">
            <span>{tr(language, "Your question")}</span>
            <textarea rows="3" maxLength="2000" value={patientQuestionText} onChange={(event) => setPatientQuestionText(event.target.value)} placeholder={tr(language, "Type your question")} />
          </label>
          <label className="consent-box patient-question-consent">
            <input type="checkbox" checked={patientQuestionConsent} onChange={(event) => setPatientQuestionConsent(event.target.checked)} />
            <span>{tr(language, "I agree to send this question to Google Gemini. The response is general information, not a diagnosis or treatment plan.")}</span>
          </label>
          <div className="voice-controls">
            {!recording ? (
            <button className="button button-secondary" type="button" disabled={!recordingConsent} onClick={() => startRecording("patient-question")}>
                {tr(language, patientQuestionText ? "Retry recording" : "Ask using microphone")}
              </button>
            ) : (
              <button className="button button-danger" type="button" onClick={() => recognitionRef.current?.stop()}>
                {tr(language, "Stop recording")}
              </button>
            )}
            <button className="button button-primary" type="submit" disabled={askingPatientQuestion || !patientQuestionText.trim() || !patientQuestionConsent}>
              {askingPatientQuestion ? tr(language, "Loading…") : tr(language, "Ask AI")}
            </button>
          </div>
        </form>
        {patientQuestions.length > 0 && (
          <div className="patient-question-history">
            <h3>{tr(language, "Questions already asked")}</h3>
            {patientQuestions.map((entry, itemIndex) => (
              <article className="qa-entry" key={`${entry.asked_at || itemIndex}-${itemIndex}`}>
                <h4>{tr(language, "Your question")}</h4>
                <p>{entry.question}</p>
                <h4>{tr(language, "AI response")}</h4>
                <p>{entry.answer}</p>
                <button className="text-button" type="button" onClick={() => speakText(entry.answer)}>
                  {tr(language, "Replay answer")}
                </button>
              </article>
            ))}
          </div>
        )}
      </section>
    </section>
  );
}

function DocumentsPage({ sessionId, documents, setDocuments, busy, setBusy, setError, language, onBack, onContinue }) {
  const [extractions, setExtractions] = useState([]);
  const [editingReportId, setEditingReportId] = useState("");
  const [draftValues, setDraftValues] = useState([]);
  useEffect(() => {
    api.reportExtractions(sessionId)
      .then(setExtractions)
      .catch((requestError) => setError(localizedError(requestError, language)));
  }, [sessionId, documents, language, setError]);
  async function upload(event) {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    if (!files.length) return;
    setBusy(true);
    setError("");
    try {
      const uploaded = await api.uploadDocuments(sessionId, files);
      setDocuments(uploaded);
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }
  async function remove(documentId) {
    setBusy(true);
    setError("");
    try {
      setDocuments(await api.removeDocument(sessionId, documentId));
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }
  function beginEdit(report) {
    setEditingReportId(report.document_id);
    setDraftValues(report.lab_values.map((value) => ({ ...value })));
  }
  async function saveExtraction(report) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.updateReportExtraction(
        sessionId,
        report.document_id,
        draftValues,
      );
      setExtractions((items) => items.map((item) =>
        item.document_id === saved.document_id ? saved : item,
      ));
      setEditingReportId("");
    } catch (requestError) {
      setError(localizedError(requestError, language));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="content-card">
      <PageHeading
        eyebrow={tr(language, "Step 3 of 6")}
        title={tr(language, "Medical documents")}
        description={tr(language, "Add reports or images that may be relevant. Files stay in this local session until it is deleted or expires.")}
      />
      <label className="upload-zone">
        <span className="upload-icon" aria-hidden="true">↑</span>
        <strong>{busy ? tr(language, "Processing files…") : tr(language, "Choose medical records")}</strong>
        <small>{tr(language, "PDF, DOCX, TXT, JPG, JPEG, or PNG · 15 MB per file · up to 10 files")}</small>
        <input
          type="file"
          accept=".pdf,.docx,.txt,.jpg,.jpeg,.png"
          multiple
          disabled={busy}
          onChange={upload}
        />
      </label>
      {documents.length > 0 ? (
        <div className="document-list" aria-label={tr(language, "Uploaded documents")}>
          {documents.map((document) => (
            <div className="document-row" key={document.document_id}>
              <span className="file-icon" aria-hidden="true">{document.filename.split(".").pop().toUpperCase()}</span>
              <div className="document-name"><b>{document.filename}</b><small>{(document.size / 1024).toFixed(0)} KB</small></div>
              <button className="icon-button" onClick={() => remove(document.document_id)} disabled={busy} aria-label={`${tr(language, "Remove document")} ${document.filename}`}>{tr(language, "Remove")}</button>
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-documents">{tr(language, "No documents added. You can continue without attachments.")}</div>
      )}
      {extractions.length > 0 && (
        <div className="document-list" aria-label={tr(language, "Extracted report preview")}>
          {extractions.map((report) => {
            const values = editingReportId === report.document_id
              ? draftValues
              : report.lab_values;
            return (
            <div className="report-extraction" key={report.document_id}>
              <div className="document-row">
                <div className="document-name">
                  <b>{report.filename} — {tr(language, "extracted values")}</b>
                  <small>{tr(language, "Processing status")}: {tr(language, report.processing_status)}</small>
                  <small>{tr(language, report.extraction_source === "corrected" ? "Operator-corrected extraction" : "Automatic extraction")}</small>
                </div>
                <button className="button button-secondary" type="button" onClick={() => beginEdit(report)}>
                  {tr(language, "Edit extracted values")}
                </button>
              </div>
              {editingReportId === report.document_id && (
                <button className="text-button add-lab-value" type="button" onClick={() => setDraftValues((items) => [...items, { test_name: "", value: "", unit: "", reference_range: "", abnormal: false }])}>
                  {tr(language, "Add lab value")}
                </button>
              )}
              {values.length ? values.map((value, index) => (
                <div className={`lab-value-row ${value.abnormal ? "abnormal-value" : ""}`} key={`${report.document_id}-${index}`}>
                  {editingReportId === report.document_id ? (
                    <>
                      <input aria-label={tr(language, "Test name")} value={draftValues[index]?.test_name || ""} onChange={(event) => setDraftValues((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, test_name: event.target.value } : item))} />
                      <input aria-label={tr(language, "Value")} value={draftValues[index]?.value || ""} onChange={(event) => setDraftValues((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, value: event.target.value } : item))} />
                      <input aria-label={tr(language, "Unit")} value={draftValues[index]?.unit || ""} onChange={(event) => setDraftValues((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, unit: event.target.value } : item))} />
                      <input aria-label={tr(language, "Reference range")} value={draftValues[index]?.reference_range || ""} onChange={(event) => setDraftValues((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, reference_range: event.target.value } : item))} />
                      <label className="abnormal-toggle"><input type="checkbox" checked={Boolean(draftValues[index]?.abnormal)} onChange={(event) => setDraftValues((items) => items.map((item, itemIndex) => itemIndex === index ? { ...item, abnormal: event.target.checked } : item))} />{tr(language, "Abnormal")}</label>
                    </>
                  ) : (
                    <span>
                      <b>{value.test_name}: {value.value} {value.unit}</b>
                      {value.reference_range && <small>{tr(language, "Reference")}: {value.reference_range}</small>}
                      {value.abnormal && <strong className="abnormal-label">{tr(language, "Abnormal")}</strong>}
                    </span>
                  )}
                </div>
              )) : <p className="muted extraction-empty">{tr(language, "No structured laboratory values detected. OCR/text review may be required.")}</p>}
              {editingReportId === report.document_id && (
                <div className="extraction-actions">
                  <button className="button button-primary" type="button" onClick={() => saveExtraction(report)} disabled={busy}>{tr(language, "Save corrections")}</button>
                  <button className="button button-quiet" type="button" onClick={() => setEditingReportId("")}>{tr(language, "Cancel")}</button>
                </div>
              )}
            </div>
            );
          })}
        </div>
      )}
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>{tr(language, "Back to conversation")}</button>
        <button className="button button-primary" onClick={onContinue} disabled={busy}>{tr(language, "Review information")}</button>
      </div>
    </section>
  );
}

function ReviewPage({ information, responses, documents, consent, setConsent, busy, language, onBack, onGenerate }) {
  return (
    <section className="content-card">
      <PageHeading
        eyebrow={tr(language, "Step 4 of 6")}
        title={tr(language, "Review before submission")}
        description={tr(language, "Check the collected information and uploaded files. The AI summary remains a draft for physician review.")}
      />
      <div className="review-grid">
        <ReviewCard title={tr(language, "Patient information")}>
          <p><b>{information?.name}</b> · {tr(language, "Age")} {information?.age ?? tr(language, "Not provided")}</p>
          <p>{tr(language, "Gender")}: {information?.gender || tr(language, "Not provided")} · {tr(language, "Consultation date")}: {information?.consultation_date}</p>
          <ReviewList language={language} label={tr(language, "Medical conditions")} items={information?.medical_conditions} />
          <ReviewList language={language} label={tr(language, "Previous surgeries")} items={information?.previous_surgeries} />
          <ReviewList language={language} label={tr(language, "Current medications")} items={information?.current_medications} />
          <ReviewList language={language} label={tr(language, "Known allergies")} items={information?.known_allergies} />
        </ReviewCard>
        <ReviewCard title={tr(language, "Patient responses")}>
          {responses.map((entry, index) => (
            <div className="response-preview" key={`${entry.question}-${index}`}>
              <b>{entry.question}</b><p>{entry.answer || tr(language, "Not provided")}</p>
            </div>
          ))}
        </ReviewCard>
        <ReviewCard title={`${tr(language, "Medical documents")} (${documents.length})`}>
          {documents.length ? documents.map((file) => <p key={file.document_id}>{file.filename}</p>) : <p>{tr(language, "None provided")}</p>}
        </ReviewCard>
      </div>
      <label className="consent-box">
        <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
        <span>
          <b>{tr(language, "Consent to external AI processing")}</b>
          <small>
            {tr(language, "I confirm the patient has been informed that the information and uploaded documents will be sent to Google Gemini using the configured service tier. On the free tier, Google may use submitted content to improve its products.")}
          </small>
        </span>
      </label>
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>{tr(language, "Back to documents")}</button>
        <button className="button button-primary" onClick={onGenerate} disabled={!consent || busy}>
          {busy ? <><span className="spinner" /> {tr(language, "Generating draft…")}</> : tr(language, "Generate AI clinical summary")}
        </button>
      </div>
    </section>
  );
}

function ReviewCard({ title, children }) {
  return <section className="review-card"><h2>{title}</h2>{children}</section>;
}

function ReviewList({ label, items = [], language }) {
  return <p><b>{label}:</b> {items.length ? items.join(", ") : tr(language, "Not provided")}</p>;
}

function SummaryPage({ record, busy, language, onBack, onRegenerate, onSave, onMakePdf }) {
  const [editedText, setEditedText] = useState(record.summary.ai_generated_clinical_summary || "");
  const [doctorRemarks, setDoctorRemarks] = useState(record.summary.doctor_remarks || "");
  const [approved, setApproved] = useState(Boolean(record.approved));
  const [saving, setSaving] = useState(false);
  const summary = record.summary;
  useEffect(() => {
    setEditedText(record.summary.ai_generated_clinical_summary || "");
    setDoctorRemarks(record.summary.doctor_remarks || "");
    setApproved(Boolean(record.approved));
  }, [record]);
  const hasLocalEdits = editedText !== summary.ai_generated_clinical_summary;
  const hasRemarkEdits = doctorRemarks !== (summary.doctor_remarks || "");
  const makeUpdatedSummary = () => ({
    ...summary,
    ai_generated_clinical_summary: editedText,
    doctor_remarks: doctorRemarks,
  });
  async function save() {
    setSaving(true);
    try {
      await onSave(makeUpdatedSummary(), approved);
    } finally {
      setSaving(false);
    }
  }
  async function makePdf() {
    setSaving(true);
    try {
      await onMakePdf(makeUpdatedSummary(), approved);
    } finally {
      setSaving(false);
    }
  }
  async function regenerate() {
    if (typeof onRegenerate !== "function") return;
    if (
      (record.is_edited || hasLocalEdits) &&
      !window.confirm(tr(language, "Regenerating will replace the current edited summary. Continue?"))
    ) {
      return;
    }
    await onRegenerate();
  }
  return (
    <section className="content-card summary-page">
      <PageHeading
        eyebrow={tr(language, "Step 5 of 6")}
        title={tr(language, "AI clinical summary")}
        description={tr(language, "Review the generated draft carefully. Patient information and original answers remain separately stored.")}
      />
      <div className="summary-status">
        <span className="status-dot" />
        {record.is_edited || hasLocalEdits || hasRemarkEdits ? tr(language, "Edited draft — changes are visibly marked") : tr(language, "AI-generated draft — not yet reviewed by a doctor")}
        <time>{new Date(record.generated_at).toLocaleString(teLocale(language))}</time>
      </div>
      <SummaryPatientCard information={summary.patient_information} language={language} />
      <SummarySection title={tr(language, "Patient statements")} items={summary.chief_complaints} language={language} />
      <SummarySection title={tr(language, "History of present illness")} text={summary.history_of_present_illness} language={language} />
      <SummarySection title={tr(language, "Associated symptoms")} items={summary.associated_symptoms} language={language} />
      <SummarySection title={tr(language, "Relevant medical history")} items={summary.relevant_medical_history} language={language} />
      <SummarySection title={tr(language, "Current medications")} items={summary.current_medications} language={language} />
      <SummarySection title={tr(language, "Known allergies")} items={summary.known_allergies} language={language} />
      <ReportsSection reports={summary.previous_investigation_reports} language={language} />
      <LaboratoryFindingsSection findings={summary.laboratory_findings || []} language={language} />
      <section className={`editable-summary ${hasLocalEdits || record.is_edited ? "edited" : ""}`}>
        <div className="editable-heading">
          <h2>{tr(language, "AI observations")}</h2>
          {(hasLocalEdits || record.is_edited) && <span className="edited-label">{tr(language, "Manual edits")}</span>}
        </div>
        <p className="field-hint">{tr(language, "Editable text · Review all changes before creating the PDF")}</p>
        <textarea rows="9" value={editedText} onChange={(event) => {
          setEditedText(event.target.value);
          setApproved(false);
        }} />
      </section>
      <section className="editable-summary">
        <div className="editable-heading"><h2>{tr(language, "Doctor remarks")}</h2></div>
        <p className="field-hint">{tr(language, "Doctor remarks are entered by the reviewing clinician.")}</p>
        <textarea rows="4" value={doctorRemarks} onChange={(event) => {
          setDoctorRemarks(event.target.value);
          setApproved(false);
        }} />
      </section>
      <SummarySection title={tr(language, "Missing or unavailable information")} items={summary.missing_or_unavailable_information} language={language} />
      <label className="consent-box summary-approval">
        <input type="checkbox" checked={approved} onChange={(event) => setApproved(event.target.checked)} />
        <span>
          <b>{tr(language, "Approved by the reviewing physician")}</b>
          <small>{tr(language, "Approve the summary after reviewing its contents. PDF generation is enabled only after approval.")}</small>
        </span>
      </label>
      <p className="draft-disclaimer">
        {tr(language, "This is an AI-generated draft, not a confirmed diagnosis or prescription. A qualified physician must review and correct it before clinical use.")}
      </p>
      <div className="form-actions summary-actions">
        <button className="button button-quiet" onClick={onBack}>{tr(language, "Back to patient review")}</button>
        <div className="button-group">
          <button className="button button-secondary" disabled={busy || saving || !onRegenerate} onClick={regenerate}>{tr(language, "Regenerate")}</button>
          <button className="button button-secondary" disabled={busy || saving} onClick={save}>{saving ? tr(language, "Saving…") : tr(language, "Save edits")}</button>
          <button className="button button-primary" disabled={busy || saving || !approved} onClick={makePdf}>{tr(language, "Create PDF")}</button>
        </div>
      </div>
    </section>
  );
}

function teLocale(language) {
  return language === "te" ? "te-IN" : "en-US";
}

function SummaryPatientCard({ information, language }) {
  return (
    <section className="summary-patient">
      <span className="eyebrow">{tr(language, "Patient information")}</span>
      <h2>{information.name}</h2>
      <p>{tr(language, "Age")} {information.age ?? tr(language, "Not provided")} · {information.gender || tr(language, "Gender not provided")} · {tr(language, "Consultation date")} {information.consultation_date}</p>
    </section>
  );
}

function SummarySection({ title, items, text, language }) {
  const content = text ? [text] : items || [];
  return (
    <section className="summary-section">
      <h2>{title}</h2>
      {content.length ? content.map((item, index) => <p key={index}>{item}</p>) : <p className="muted">{tr(language, "Not provided")}</p>}
    </section>
  );
}

function ReportsSection({ reports, language }) {
  return (
    <section className="summary-section">
      <h2>{tr(language, "AI observations from uploaded reports")}</h2>
      {reports.length ? (
        <div className="table-scroll">
          <table>
            <thead><tr><th>{tr(language, "Source document")}</th><th>{tr(language, "Findings")}</th><th>{tr(language, "Test values / units")}</th></tr></thead>
            <tbody>{reports.map((report, index) => (
              <tr key={`${report.source_document}-${index}`}>
                <td>{report.source_document}</td><td>{report.findings || tr(language, "Not provided")}</td>
                <td>{report.test_values.join(", ") || tr(language, "Not provided")}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="muted">{tr(language, "No reports supplied or findings identified.")}</p>}
    </section>
  );
}

function LaboratoryFindingsSection({ findings, language }) {
  return (
    <section className="summary-section">
      <h2>{tr(language, "Extracted laboratory findings")}</h2>
      {findings.length ? (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{tr(language, "Source document")}</th>
                <th>{tr(language, "Extraction method")}</th>
                <th>{tr(language, "Test name")}</th>
                <th>{tr(language, "Value")}</th>
                <th>{tr(language, "Unit")}</th>
                <th>{tr(language, "Reference range")}</th>
                <th>{tr(language, "Abnormal")}</th>
              </tr>
            </thead>
            <tbody>{findings.map((finding, index) => (
              <tr key={`${finding.source_document}-${finding.test_name}-${index}`}>
                <td>{finding.source_document}</td>
                <td>{tr(language, finding.extraction_source === "corrected" ? "Corrected" : "Automatic")}</td>
                <td>{finding.test_name}</td>
                <td>{finding.value}</td>
                <td>{finding.unit || tr(language, "Not provided")}</td>
                <td>{finding.reference_range || tr(language, "Not provided")}</td>
                <td>{finding.abnormal ? tr(language, "Abnormal") : "—"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="muted">{tr(language, "Not provided")}</p>}
    </section>
  );
}

function PdfPage({ sessionId, pdfUrl, busy, language, onBack, onDeleteSession }) {
  const url = `${pdfUrl}?session=${encodeURIComponent(sessionId)}`;
  return (
    <section className="content-card pdf-page">
      <PageHeading
        eyebrow={tr(language, "Step 6 of 6")}
        title={tr(language, "PDF preview and download")}
        description={tr(language, "The PDF contains the current summary approved by the reviewing physician.")}
      />
      <div className="pdf-toolbar">
        <p><span className="status-dot" /> {tr(language, "PDF generated successfully")}</p>
        <a className="button button-primary" href={url} download={`Clinical_Summary_${sessionId}.pdf`}>
          {tr(language, "Download PDF")}
        </a>
      </div>
      <iframe className="pdf-frame" title={tr(language, "Clinical summary PDF preview")} src={url} />
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>{tr(language, "Back to summary")}</button>
        <button className="button button-danger" disabled={busy} onClick={onDeleteSession}>{tr(language, "Delete session data")}</button>
      </div>
    </section>
  );
}

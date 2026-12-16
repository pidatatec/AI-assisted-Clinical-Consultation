async function request(path, options = {}) {
  const response = await fetch(path, options);
  const contentType = response.headers.get("content-type") || "";
  const responseText = await response.text();
  const body = contentType.includes("application/json") && responseText.trim()
    ? JSON.parse(responseText)
    : null;

  if (!response.ok) {
    const message =
      body?.detail || `Request failed with status ${response.status}.`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return body;
}

export const api = {
  getDoctorProfile: () => request("/api/doctors/me"),
  getDoctorSignature: () => request("/api/doctors/me/signature"),
  uploadDoctorSignature: (file) => {
    const formData = new FormData();
    formData.append("file", file);
    return request("/api/doctors/me/signature", { method: "PUT", body: formData });
  },
  listPatients: () => request("/api/patients"),
  createPatient: (patient) =>
    request("/api/patients", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patient),
    }),
  getPatient: (patientId) => request(`/api/patients/${patientId}`),
  updatePatient: (patientId, patient) =>
    request(`/api/patients/${patientId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patient),
    }),
  listConsultations: (patientId) =>
    request(
      `/api/consultations${patientId ? `?patient_id=${encodeURIComponent(patientId)}` : ""}`,
    ),
  createConsultation: (patientId) =>
    request("/api/consultations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ patient_id: patientId }),
    }),
  getConsultation: (consultationId) =>
    request(`/api/consultations/${consultationId}`),
  saveDoctorRecommendations: (consultationId, recommendations) =>
    request(`/api/consultations/${consultationId}/recommendations`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(recommendations),
    }),
  generatePatientRecommendations: (consultationId) =>
    request(`/api/consultations/${consultationId}/patient-recommendations/generate`, { method: "POST" }),
  savePatientRecommendations: (consultationId, recommendations) =>
    request(`/api/consultations/${consultationId}/patient-recommendations`, {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(recommendations),
    }),
  approveConsultation: (consultationId, approved = true) =>
    request(`/api/consultations/${consultationId}/approval`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    }),
  saveRecordingMetadata: (consultationId, metadata) =>
    request(`/api/consultations/${consultationId}/recording`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(metadata),
    }),
  uploadAudioChunk: (consultationId, chunk, chunkIndex, durationSeconds) => {
    const formData = new FormData();
    formData.append("chunk", chunk);
    formData.append("chunk_index", String(chunkIndex));
    formData.append("duration_seconds", String(durationSeconds));
    return request(`/api/consultations/${consultationId}/audio-chunks`, {
      method: "POST",
      body: formData,
    });
  },
  getTranscript: (consultationId) =>
    request(`/api/consultations/${consultationId}/transcript`),
  createTranscript: (consultationId, rawTranscript) =>
    request(`/api/consultations/${consultationId}/transcript`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_transcript: rawTranscript }),
    }),
  transcribeConsultation: (consultationId) =>
    request(`/api/consultations/${consultationId}/transcript/transcribe`, {
      method: "POST",
    }),
  updateTranscript: (consultationId, editedTranscript) =>
    request(`/api/consultations/${consultationId}/transcript`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ edited_transcript: editedTranscript }),
    }),
  createSession: (language = "en") =>
    request("/api/patient/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language }),
    }),
  setLanguage: (sessionId, language) =>
    request(`/api/patient/${sessionId}/language`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language }),
    }),
  punctuate: (text, language) =>
    request("/api/punctuation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language }),
    }),
  nextQuestion: (sessionId, language, consent) =>
    request(`/api/patient/${sessionId}/conversation/next`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language, consent }),
    }),
  setRecordingConsent: (sessionId, consent) =>
    request(`/api/patient/${sessionId}/recording-consent`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ consent }),
    }),
  processTranscript: (text) =>
    request("/api/transcripts/process", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),
  askPatientQuestion: (sessionId, question, consent) =>
    request(`/api/patient/${sessionId}/questions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, consent }),
    }),
  reportExtractions: (sessionId) =>
    request(`/api/patient/${sessionId}/reports/extraction`),
  updateReportExtraction: (sessionId, documentId, labValues) =>
    request(`/api/patient/${sessionId}/reports/${documentId}/extraction`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lab_values: labValues }),
    }),
  getInformation: (sessionId) =>
    request(`/api/patient/${sessionId}/information`),
  saveInformation: (sessionId, information) =>
    request(`/api/patient/${sessionId}/information`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(information),
    }),
  saveResponses: (sessionId, responses) =>
    request(`/api/patient/${sessionId}/responses`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ responses }),
    }),
  uploadDocuments: (sessionId, files) => {
    const formData = new FormData();
    files.forEach((file) => formData.append("files", file));
    return request(`/api/patient/${sessionId}/documents`, {
      method: "POST",
      body: formData,
    });
  },
  listDocuments: (sessionId) =>
    request(`/api/patient/${sessionId}/documents`),
  removeDocument: (sessionId, documentId) =>
    request(`/api/patient/${sessionId}/documents/${documentId}`, {
      method: "DELETE",
    }),
  generateSummary: (sessionId) =>
    request(`/api/clinical-summary/${sessionId}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ consent: true }),
    }),
  updateSummary: (sessionId, summary, approved = false) =>
    request(`/api/clinical-summary/${sessionId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ summary, approved }),
    }),
  createPdf: (sessionId) =>
    request(`/api/clinical-summary/${sessionId}/pdf`, { method: "POST" }),
  deleteSession: (sessionId) =>
    request(`/api/patient/${sessionId}`, { method: "DELETE" }),
};

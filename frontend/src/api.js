async function request(path, options = {}) {
  const response = await fetch(path, options);
  const contentType = response.headers.get("content-type") || "";
  const body = contentType.includes("application/json")
    ? await response.json()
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
  nextQuestion: (sessionId, language) =>
    request(`/api/patient/${sessionId}/conversation/next`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ language }),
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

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
  createSession: () =>
    request("/api/patient/session", { method: "POST" }),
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
  updateSummary: (sessionId, summary) =>
    request(`/api/clinical-summary/${sessionId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ summary }),
    }),
  createPdf: (sessionId) =>
    request(`/api/clinical-summary/${sessionId}/pdf`, { method: "POST" }),
  deleteSession: (sessionId) =>
    request(`/api/patient/${sessionId}`, { method: "DELETE" }),
};

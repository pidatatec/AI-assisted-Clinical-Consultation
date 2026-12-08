import { useEffect, useMemo, useState } from "react";
import { api } from "./api.js";

const STEPS = [
  "Patient details",
  "Conversation",
  "Documents",
  "Review",
  "AI summary",
  "PDF",
];
const STANDARD_QUESTIONS = [
  "What health problem or symptom is bothering you most?",
  "When did it start, and how long has it been happening?",
  "Are the symptoms continuous or occasional? What makes them better or worse?",
  "What other symptoms have you noticed?",
];
const TODAY = new Date().toISOString().slice(0, 10);
const TEMPORARY_GEMINI_ERROR_PREFIX = "Gemini temporarily unavailable:";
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
  const [information, setInformation] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [responses, setResponses] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [summaryRecord, setSummaryRecord] = useState(null);
  const [pdfUrl, setPdfUrl] = useState("");
  const [consent, setConsent] = useState(false);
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
  const isTemporaryGeminiUnavailable = error.startsWith(
    TEMPORARY_GEMINI_ERROR_PREFIX,
  );

  async function restoreSession(savedId) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await api.getInformation(savedId);
      setSessionId(savedId);
      setInformation(saved.information);
      setForm(formFromInformation(saved.information));
      setResponses(saved.responses || []);
      setDocuments(saved.documents || []);
      setSummaryRecord(saved.summary || null);
      setPage(saved.summary ? "summary" : saved.information ? "conversation" : "information");
    } catch (requestError) {
      if (requestError.status === 404) {
        sessionStorage.removeItem("patientSessionId");
        setSessionId("");
        setNotice("The saved session has expired or was deleted. Start a new interaction.");
      } else {
        setSessionId(savedId);
        setError(`Could not restore the saved session. Check the backend, then retry. ${requestError.message}`);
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
    }
  }, []);

  async function beginSession() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const created = await api.createSession();
      sessionStorage.setItem("patientSessionId", created.session_id);
      setSessionId(created.session_id);
      setInformation(null);
      setResponses([]);
      setDocuments([]);
      setSummaryRecord(null);
      setPdfUrl("");
      setConsent(false);
      setPage("information");
    } catch (requestError) {
      setError(requestError.message);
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
          : STANDARD_QUESTIONS.map((question) => ({ question, answer: "" })),
      );
      setPage("conversation");
    } catch (requestError) {
      setError(requestError.message);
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
        answer: response.answer.trim() || "Not provided",
      }));
      await api.saveResponses(sessionId, normalized);
      setResponses(normalized);
      setPage("documents");
    } catch (requestError) {
      setError(requestError.message);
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
          answer: response.answer.trim() || "Not provided",
        })),
      );
      setResponses(saved.responses);
      const generated = await api.generateSummary(sessionId);
      setSummaryRecord(generated);
      setPdfUrl("");
      setPage("summary");
    } catch (requestError) {
      setError(requestError.message);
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
      setNotice("A new AI-generated draft is ready for review.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function saveEditedSummary(updatedSummary) {
    setBusy(true);
    setError("");
    try {
      const saved = await api.updateSummary(sessionId, updatedSummary);
      setSummaryRecord(saved);
      setNotice(saved.is_edited ? "Manual edits saved." : "Summary saved.");
      return true;
    } catch (requestError) {
      setError(requestError.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function makePdf(updatedSummary) {
    const saved = await saveEditedSummary(updatedSummary);
    if (!saved) return;
    setBusy(true);
    setError("");
    try {
      const pdf = await api.createPdf(sessionId);
      setPdfUrl(pdf.download_url);
      setPage("pdf");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function endSession() {
    if (!window.confirm("Delete this session and its locally stored documents and PDF?")) {
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.deleteSession(sessionId);
      sessionStorage.removeItem("patientSessionId");
      setSessionId("");
      setInformation(null);
      setResponses([]);
      setDocuments([]);
      setSummaryRecord(null);
      setPdfUrl("");
      setPage("home");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  if (!restoreChecked) {
    return <main className="loading-screen">Restoring your local session…</main>;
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
          <span>CareNote <small>Patient interaction</small></span>
        </a>
        <div className="header-note">Clinical documentation draft · Local prototype</div>
      </header>

      {page !== "home" && (
        <nav className="stepper" aria-label="Consultation progress">
          {STEPS.map((step, index) => (
            <div
              className={`step ${index === activeStep ? "active" : ""} ${index < activeStep ? "complete" : ""}`}
              key={step}
              aria-current={index === activeStep ? "step" : undefined}
            >
              <span className="step-number">{index < activeStep ? "✓" : index + 1}</span>
              <span>{step}</span>
            </div>
          ))}
        </nav>
      )}

      <main className="main-content">
        {error && (
          <div className="alert alert-error" role="alert">
            <strong>
              {isTemporaryGeminiUnavailable
                ? "Gemini is temporarily unavailable."
                : "Something went wrong."}
            </strong>{" "}
            {isTemporaryGeminiUnavailable
              ? error.slice(TEMPORARY_GEMINI_ERROR_PREFIX.length).trim()
              : error}
          </div>
        )}
        {notice && <div className="alert alert-success" role="status">{notice}</div>}

        {page === "home" && (
          <HomePage
            busy={busy}
            hasSavedSession={Boolean(sessionId)}
            onStart={sessionId ? () => restoreSession(sessionId) : beginSession}
          />
        )}
        {page === "information" && (
          <InformationPage
            form={form}
            setForm={setForm}
            busy={busy}
            onContinue={saveInformationAndContinue}
          />
        )}
        {page === "conversation" && (
          <ConversationPage
            responses={responses}
            setResponses={setResponses}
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
            onBack={() => setPage("conversation")}
            onContinue={() => setPage("review")}
          />
        )}
        {page === "review" && (
          <ReviewPage
            information={information}
            responses={responses}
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
            busy={busy}
            onBack={() => setPage("summary")}
            onDeleteSession={endSession}
          />
        )}
        {sessionId && page !== "home" && (
          <p className="session-note">Local session ID: <code>{sessionId}</code></p>
        )}
      </main>
      <footer className="site-footer">
        AI-generated summaries are drafts for qualified physician review. This prototype
        is not a diagnostic service and is not production or regulatory compliant.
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

function HomePage({ busy, hasSavedSession, onStart }) {
  return (
    <section className="hero-card">
      <div className="hero-copy">
        <span className="eyebrow">Patient intake · Clinical draft</span>
        <h1>A clearer starting point for every consultation.</h1>
        <p>
          Collect a patient’s own account, review supporting records, and prepare
          an AI-assisted summary for a physician to review.
        </p>
        <button className="button button-primary button-large" onClick={onStart} disabled={busy}>
          {busy ? "Loading…" : hasSavedSession ? "Retry saved session" : "Start a new patient interaction"}
          <span aria-hidden="true">→</span>
        </button>
        <p className="privacy-note">
          Patient data is stored locally for this prototype. Information is sent to
          Google Gemini only after consent at the review step.
        </p>
      </div>
      <div className="hero-side" aria-label="Workflow overview">
        <div className="workflow-item"><span>01</span><div><b>Listen</b><small>Patient-reported information</small></div></div>
        <div className="workflow-item"><span>02</span><div><b>Review</b><small>Relevant documents and history</small></div></div>
        <div className="workflow-item"><span>03</span><div><b>Prepare</b><small>Draft summary and PDF for a doctor</small></div></div>
        <div className="draft-badge"><span aria-hidden="true">✦</span> Physician review required</div>
      </div>
    </section>
  );
}

function InformationPage({ form, setForm, busy, onContinue }) {
  const update = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));
  return (
    <section className="content-card">
      <PageHeading
        eyebrow="Step 1 of 6"
        title="Patient information"
        description="Enter the details available for this consultation. Unknown or unavailable details may be left blank."
      />
      <form className="form-grid" onSubmit={onContinue}>
        <label className="field">
          <span>Patient name <b aria-hidden="true">*</b></span>
          <input required maxLength="120" value={form.name} onChange={update("name")} autoComplete="name" />
        </label>
        <label className="field">
          <span>Age <small>Optional</small></span>
          <input type="number" min="0" max="130" value={form.age} onChange={update("age")} />
        </label>
        <label className="field">
          <span>Gender <small>Optional</small></span>
          <input maxLength="80" value={form.gender} onChange={update("gender")} />
        </label>
        <label className="field">
          <span>Contact information <small>Optional</small></span>
          <input maxLength="200" value={form.contact_information} onChange={update("contact_information")} autoComplete="tel" />
        </label>
        <label className="field">
          <span>Consultation date</span>
          <input type="date" required value={form.consultation_date} onChange={update("consultation_date")} />
        </label>
        <div className="form-divider"><span>Medical history</span></div>
        <TextListField label="Existing medical conditions" value={form.medical_conditions} onChange={update("medical_conditions")} />
        <TextListField label="Previous surgeries" value={form.previous_surgeries} onChange={update("previous_surgeries")} />
        <TextListField label="Current medications" value={form.current_medications} onChange={update("current_medications")} />
        <TextListField label="Known allergies" value={form.known_allergies} onChange={update("known_allergies")} />
        <div className="form-actions full-width">
          <span className="muted">Your statements are retained as provided.</span>
          <button className="button button-primary" type="submit" disabled={busy}>
            {busy ? "Saving…" : "Continue to questions"}
          </button>
        </div>
      </form>
    </section>
  );
}

function TextListField({ label, value, onChange }) {
  return (
    <label className="field">
      <span>{label} <small>One item per line</small></span>
      <textarea rows="3" value={value} onChange={onChange} placeholder="Leave blank if unknown or not provided" />
    </label>
  );
}

function ConversationPage({ responses, setResponses, busy, onBack, onContinue }) {
  const [index, setIndex] = useState(0);
  const [newQuestion, setNewQuestion] = useState("");
  const current = responses[index] || { question: "", answer: "" };
  const updateAnswer = (answer) => {
    setResponses((items) =>
      items.map((item, itemIndex) => itemIndex === index ? { ...item, answer } : item),
    );
  };
  const addQuestion = () => {
    const question = newQuestion.trim();
    if (!question) return;
    setResponses((items) => [...items, { question, answer: "" }]);
    setIndex(responses.length);
    setNewQuestion("");
  };
  const isLast = index >= responses.length - 1;
  return (
    <section className="content-card">
      <PageHeading
        eyebrow="Step 2 of 6"
        title="Patient conversation"
        description="Answer one question at a time. Use “Not provided” if the patient does not know or prefers not to answer."
      />
      {responses.length > 0 ? (
        <>
          <div className="question-count">Question {index + 1} <span>of {responses.length}</span></div>
          <div className="question-panel">
            <h2>{current.question}</h2>
            <label className="field">
              <span className="visually-hidden">Patient response</span>
              <textarea
                rows="5"
                maxLength="5000"
                value={current.answer}
                onChange={(event) => updateAnswer(event.target.value)}
                placeholder="Record the patient's response in their own words…"
                autoFocus
              />
            </label>
            <button className="text-button" type="button" onClick={() => updateAnswer("Not provided")}>
              Patient does not know / answer not provided
            </button>
          </div>
          <div className="form-actions">
            <button className="button button-quiet" onClick={onBack}>Back to patient details</button>
            <div className="button-group">
              <button
                className="button button-secondary"
                disabled={index === 0}
                onClick={() => setIndex((value) => Math.max(0, value - 1))}
              >
                Previous
              </button>
              {isLast ? (
                <button className="button button-primary" disabled={busy} onClick={onContinue}>
                  {busy ? "Saving…" : "Continue to documents"}
                </button>
              ) : (
                <button className="button button-primary" onClick={() => setIndex((value) => value + 1)}>
                  Next question
                </button>
              )}
            </div>
          </div>
        </>
      ) : <p className="muted">No questions are available. Return to patient details and continue again.</p>}
      <div className="add-question">
        <label className="field">
          <span>Add a doctor/operator question</span>
          <input
            value={newQuestion}
            maxLength="500"
            onChange={(event) => setNewQuestion(event.target.value)}
            placeholder="Enter an additional question"
          />
        </label>
        <button className="button button-secondary" onClick={addQuestion} disabled={!newQuestion.trim()}>
          Add question
        </button>
      </div>
    </section>
  );
}

function DocumentsPage({ sessionId, documents, setDocuments, busy, setBusy, setError, onBack, onContinue }) {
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
      setError(requestError.message);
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
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="content-card">
      <PageHeading
        eyebrow="Step 3 of 6"
        title="Medical documents"
        description="Add reports or images that may be relevant. Files stay in this local session until it is deleted or expires."
      />
      <label className="upload-zone">
        <span className="upload-icon" aria-hidden="true">↑</span>
        <strong>{busy ? "Processing files…" : "Choose medical records"}</strong>
        <small>PDF, DOCX, TXT, JPG, JPEG, or PNG · 15 MB per file · up to 10 files</small>
        <input
          type="file"
          accept=".pdf,.docx,.txt,.jpg,.jpeg,.png"
          multiple
          disabled={busy}
          onChange={upload}
        />
      </label>
      {documents.length > 0 ? (
        <div className="document-list" aria-label="Uploaded documents">
          {documents.map((document) => (
            <div className="document-row" key={document.document_id}>
              <span className="file-icon" aria-hidden="true">{document.filename.split(".").pop().toUpperCase()}</span>
              <div className="document-name"><b>{document.filename}</b><small>{(document.size / 1024).toFixed(0)} KB</small></div>
              <button className="icon-button" onClick={() => remove(document.document_id)} disabled={busy} aria-label={`Remove ${document.filename}`}>Remove</button>
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-documents">No documents added. You can continue without attachments.</div>
      )}
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>Back to conversation</button>
        <button className="button button-primary" onClick={onContinue} disabled={busy}>Review information</button>
      </div>
    </section>
  );
}

function ReviewPage({ information, responses, documents, consent, setConsent, busy, onBack, onGenerate }) {
  return (
    <section className="content-card">
      <PageHeading
        eyebrow="Step 4 of 6"
        title="Review before submission"
        description="Check the collected information and uploaded files. The AI summary remains a draft for physician review."
      />
      <div className="review-grid">
        <ReviewCard title="Patient information">
          <p><b>{information?.name}</b> · Age {information?.age ?? "Not provided"}</p>
          <p>Gender: {information?.gender || "Not provided"} · Consultation: {information?.consultation_date}</p>
          <ReviewList label="Medical conditions" items={information?.medical_conditions} />
          <ReviewList label="Previous surgeries" items={information?.previous_surgeries} />
          <ReviewList label="Current medications" items={information?.current_medications} />
          <ReviewList label="Known allergies" items={information?.known_allergies} />
        </ReviewCard>
        <ReviewCard title="Patient responses">
          {responses.map((entry, index) => (
            <div className="response-preview" key={`${entry.question}-${index}`}>
              <b>{entry.question}</b><p>{entry.answer || "Not provided"}</p>
            </div>
          ))}
        </ReviewCard>
        <ReviewCard title={`Medical documents (${documents.length})`}>
          {documents.length ? documents.map((file) => <p key={file.document_id}>{file.filename}</p>) : <p>None provided</p>}
        </ReviewCard>
      </div>
      <label className="consent-box">
        <input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
        <span>
          <b>Consent to external AI processing</b>
          <small>
            I confirm the patient has been informed that the information and uploaded
            documents will be sent to Google Gemini using the configured service tier.
            On the free tier, Google may use submitted content to improve its products.
          </small>
        </span>
      </label>
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>Back to documents</button>
        <button className="button button-primary" onClick={onGenerate} disabled={!consent || busy}>
          {busy ? <><span className="spinner" /> Generating draft…</> : "Generate AI clinical summary"}
        </button>
      </div>
    </section>
  );
}

function ReviewCard({ title, children }) {
  return <section className="review-card"><h2>{title}</h2>{children}</section>;
}

function ReviewList({ label, items = [] }) {
  return <p><b>{label}:</b> {items.length ? items.join(", ") : "Not provided"}</p>;
}

function SummaryPage({ record, busy, onBack, onRegenerate, onSave, onMakePdf }) {
  const [editedText, setEditedText] = useState(record.summary.ai_generated_clinical_summary || "");
  const [saving, setSaving] = useState(false);
  const summary = record.summary;
  useEffect(() => {
    setEditedText(record.summary.ai_generated_clinical_summary || "");
  }, [record]);
  const hasLocalEdits = editedText !== summary.ai_generated_clinical_summary;
  const makeUpdatedSummary = () => ({ ...summary, ai_generated_clinical_summary: editedText });
  async function save() {
    setSaving(true);
    try {
      await onSave(makeUpdatedSummary());
    } finally {
      setSaving(false);
    }
  }
  async function makePdf() {
    setSaving(true);
    try {
      await onMakePdf(makeUpdatedSummary());
    } finally {
      setSaving(false);
    }
  }
  async function regenerate() {
    if (typeof onRegenerate !== "function") return;
    if (
      (record.is_edited || hasLocalEdits) &&
      !window.confirm("Regenerating will replace the current edited summary. Continue?")
    ) {
      return;
    }
    await onRegenerate();
  }
  return (
    <section className="content-card summary-page">
      <PageHeading
        eyebrow="Step 5 of 6"
        title="AI clinical summary"
        description="Review the generated draft carefully. Patient information and original answers remain separately stored."
      />
      <div className="summary-status">
        <span className="status-dot" />
        {record.is_edited || hasLocalEdits ? "Edited draft — changes are visibly marked" : "AI-generated draft — not yet reviewed by a doctor"}
        <time>{new Date(record.generated_at).toLocaleString()}</time>
      </div>
      <SummaryPatientCard information={summary.patient_information} />
      <SummarySection title="Chief complaints" items={summary.chief_complaints} />
      <SummarySection title="History of present illness" text={summary.history_of_present_illness} />
      <SummarySection title="Associated symptoms" items={summary.associated_symptoms} />
      <SummarySection title="Relevant medical history" items={summary.relevant_medical_history} />
      <SummarySection title="Current medications" items={summary.current_medications} />
      <SummarySection title="Known allergies" items={summary.known_allergies} />
      <ReportsSection reports={summary.previous_investigation_reports} />
      <section className={`editable-summary ${hasLocalEdits || record.is_edited ? "edited" : ""}`}>
        <div className="editable-heading">
          <h2>AI-generated clinical summary</h2>
          {(hasLocalEdits || record.is_edited) && <span className="edited-label">Manual edits</span>}
        </div>
        <p className="field-hint">Editable text · Review all changes before creating the PDF</p>
        <textarea rows="9" value={editedText} onChange={(event) => setEditedText(event.target.value)} />
      </section>
      <SummarySection title="Missing or unavailable information" items={summary.missing_or_unavailable_information} />
      <p className="draft-disclaimer">
        This is an AI-generated draft, not a confirmed diagnosis or prescription. A qualified
        physician must review and correct it before clinical use.
      </p>
      <div className="form-actions summary-actions">
        <button className="button button-quiet" onClick={onBack}>Back to patient review</button>
        <div className="button-group">
          <button className="button button-secondary" disabled={busy || saving || !onRegenerate} onClick={regenerate}>Regenerate</button>
          <button className="button button-secondary" disabled={busy || saving} onClick={save}>{saving ? "Saving…" : "Save edits"}</button>
          <button className="button button-primary" disabled={busy || saving} onClick={makePdf}>Create PDF</button>
        </div>
      </div>
    </section>
  );
}

function SummaryPatientCard({ information }) {
  return (
    <section className="summary-patient">
      <span className="eyebrow">Patient information</span>
      <h2>{information.name}</h2>
      <p>Age {information.age ?? "Not provided"} · {information.gender || "Gender not provided"} · Consultation {information.consultation_date}</p>
    </section>
  );
}

function SummarySection({ title, items, text }) {
  const content = text ? [text] : items || [];
  return (
    <section className="summary-section">
      <h2>{title}</h2>
      {content.length ? content.map((item, index) => <p key={index}>{item}</p>) : <p className="muted">Not provided</p>}
    </section>
  );
}

function ReportsSection({ reports }) {
  return (
    <section className="summary-section">
      <h2>Previous investigation reports</h2>
      {reports.length ? (
        <div className="table-scroll">
          <table>
            <thead><tr><th>Source document</th><th>Findings</th><th>Test values / units</th></tr></thead>
            <tbody>{reports.map((report, index) => (
              <tr key={`${report.source_document}-${index}`}>
                <td>{report.source_document}</td><td>{report.findings || "Not provided"}</td>
                <td>{report.test_values.join(", ") || "Not provided"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="muted">No reports supplied or findings identified.</p>}
    </section>
  );
}

function PdfPage({ sessionId, pdfUrl, busy, onBack, onDeleteSession }) {
  const url = `${pdfUrl}?session=${encodeURIComponent(sessionId)}`;
  return (
    <section className="content-card pdf-page">
      <PageHeading
        eyebrow="Step 6 of 6"
        title="PDF preview and download"
        description="The PDF contains the current summary draft and is ready for a physician to review."
      />
      <div className="pdf-toolbar">
        <p><span className="status-dot" /> PDF generated successfully</p>
        <a className="button button-primary" href={url} download={`Clinical_Summary_${sessionId}.pdf`}>
          Download PDF
        </a>
      </div>
      <iframe className="pdf-frame" title="Clinical summary PDF preview" src={url} />
      <div className="form-actions">
        <button className="button button-quiet" onClick={onBack}>Back to summary</button>
        <button className="button button-danger" disabled={busy} onClick={onDeleteSession}>Delete session data</button>
      </div>
    </section>
  );
}

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import { api } from "./api.js";

vi.mock("./api.js", () => ({
  api: {
    getDoctorProfile: vi.fn(),
    listPatients: vi.fn(),
    listConsultations: vi.fn(),
    createPatient: vi.fn(),
    getPatient: vi.fn(),
    createConsultation: vi.fn(),
    getInformation: vi.fn(),
    setRecordingConsent: vi.fn(),
    saveRecordingMetadata: vi.fn(),
    uploadAudioChunk: vi.fn(),
  },
}));

class MockMediaRecorder {
  static instances = [];
  static isTypeSupported = vi.fn(() => true);

  constructor(stream, options = {}) {
    this.stream = stream;
    this.mimeType = options.mimeType || "audio/webm";
    this.state = "inactive";
    MockMediaRecorder.instances.push(this);
  }

  start(timeslice) {
    this.timeslice = timeslice;
    this.state = "recording";
  }

  pause() {
    this.state = "paused";
  }

  resume() {
    this.state = "recording";
  }

  stop() {
    this.state = "inactive";
    this.ondataavailable?.({
      data: new Blob(["captured audio"], { type: this.mimeType }),
    });
    this.onstop?.();
  }
}

let patientRecord;
let getUserMedia;
let originalMediaDevices;
let stream;

function installMediaDevices() {
  originalMediaDevices = Object.getOwnPropertyDescriptor(navigator, "mediaDevices");
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia },
  });
  vi.stubGlobal("MediaRecorder", MockMediaRecorder);
}

function restoreMediaDevices() {
  if (originalMediaDevices) {
    Object.defineProperty(navigator, "mediaDevices", originalMediaDevices);
  } else {
    delete navigator.mediaDevices;
  }
  vi.unstubAllGlobals();
}

async function openLiveConsultation() {
  render(<App />);
  await screen.findByText("No patients registered yet");
  fireEvent.click(screen.getByRole("button", { name: "Register first patient" }));
  fireEvent.change(screen.getByLabelText("Patient name *"), {
    target: { value: "Asha Patient" },
  });
  fireEvent.change(screen.getByLabelText("Gender"), {
    target: { value: "Female" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Save patient" }));
  await screen.findByText("Asha Patient", { selector: "h1" });
  fireEvent.click(screen.getByRole("button", { name: "Start consultation" }));
  await screen.findByText("Patient consent to record");
}

beforeEach(() => {
  vi.clearAllMocks();
  MockMediaRecorder.instances = [];
  patientRecord = null;
  stream = {
    getTracks: () => [{ stop: vi.fn() }],
  };
  getUserMedia = vi.fn().mockResolvedValue(stream);
  installMediaDevices();

  api.getDoctorProfile.mockResolvedValue({
    doctor_id: "local-doctor",
    name: "Local Doctor",
    specialty: "",
    clinic: "",
  });
  api.listPatients.mockImplementation(async () => (
    patientRecord ? [patientRecord] : []
  ));
  api.listConsultations.mockResolvedValue([]);
  api.createPatient.mockImplementation(async (patient) => {
    patientRecord = {
      ...patient,
      patient_id: "patient-1",
      doctor_id: "local-doctor",
      created_at: "2026-12-10T00:00:00Z",
      updated_at: "2026-12-10T00:00:00Z",
    };
    return patientRecord;
  });
  api.getPatient.mockImplementation(async () => patientRecord);
  api.createConsultation.mockResolvedValue({
    consultation_id: "consultation-1",
  });
  api.getInformation.mockImplementation(async () => ({
    session_id: "consultation-1",
    patient_id: patientRecord?.patient_id,
    doctor_id: "local-doctor",
    recording_consent_at: null,
    recording: null,
    information: {
      name: patientRecord?.name,
      age: patientRecord?.age,
      gender: patientRecord?.gender,
      contact_information: patientRecord?.contact_information,
      consultation_date: "2026-12-10",
      medical_conditions: [],
      previous_surgeries: [],
      current_medications: [],
      known_allergies: [],
    },
    transcript: null,
    doctor_recommendations: null,
    approval: null,
    responses: [],
    patient_questions: [],
    documents: [],
    summary: null,
  }));
  api.setRecordingConsent.mockImplementation(async (sessionId, consent) => ({
    recording_consent_at: consent ? "2026-12-10T00:00:00Z" : null,
  }));
  api.saveRecordingMetadata.mockImplementation(async (sessionId, metadata) => ({
    recording: {
      ...metadata,
      audio_chunk_count: MockMediaRecorder.instances.length,
      updated_at: "2026-12-10T00:00:00Z",
    },
  }));
  api.uploadAudioChunk.mockImplementation(async (sessionId, chunk) => ({
    byte_count: chunk.size,
  }));
});

afterEach(() => {
  restoreMediaDevices();
});

describe("doctor patient registration and recording", () => {
  it("offers only the configured gender choices and persists the selection", async () => {
    render(<App />);
    await screen.findByText("No patients registered yet");
    fireEvent.click(screen.getByRole("button", { name: "Register first patient" }));
    fireEvent.change(screen.getByLabelText("Patient name *"), {
      target: { value: "Asha Patient" },
    });

    const gender = screen.getByLabelText("Gender");
    expect(gender.tagName).toBe("SELECT");
    expect(Array.from(gender.options, (option) => option.textContent)).toEqual([
      "Select gender",
      "Male",
      "Female",
      "Other",
    ]);
    fireEvent.change(gender, { target: { value: "Female" } });
    fireEvent.click(screen.getByRole("button", { name: "Save patient" }));

    await screen.findByText("Female");
    expect(api.createPatient).toHaveBeenCalledWith(
      expect.objectContaining({ name: "Asha Patient", gender: "Female" }),
    );
    expect(patientRecord.gender).toBe("Female");
  });

  it("keeps recording disabled until persisted recording consent is checked", async () => {
    await openLiveConsultation();
    const consent = screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    });
    const start = screen.getByRole("button", { name: "Start recording" });
    let resolveConsent;
    api.setRecordingConsent.mockImplementationOnce(
      () => new Promise((resolve) => { resolveConsent = resolve; }),
    );

    expect(consent).not.toBeChecked();
    expect(start).toBeDisabled();
    expect(getUserMedia).not.toHaveBeenCalled();

    fireEvent.click(consent);
    expect(consent).toBeChecked();
    expect(start).toBeDisabled();
    expect(getUserMedia).not.toHaveBeenCalled();
    await act(async () => resolveConsent({
      recording_consent_at: "2026-12-10T00:00:00Z",
    }));
    await waitFor(() => expect(consent).toBeChecked());
    expect(api.setRecordingConsent).toHaveBeenCalledWith(
      "consultation-1",
      true,
    );
    expect(screen.getByRole("button", { name: "Start recording" })).toBeEnabled();
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it("requests the microphone after consent and supports start, pause, resume, stop, and chunk upload", async () => {
    await openLiveConsultation();
    fireEvent.click(screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    }));
    const start = await screen.findByRole("button", { name: "Start recording" });
    await waitFor(() => expect(start).toBeEnabled());

    fireEvent.click(start);
    await screen.findByText("Recording", { selector: "b" });
    expect(getUserMedia).toHaveBeenCalledWith({ audio: true });
    expect(MockMediaRecorder.instances).toHaveLength(1);
    expect(MockMediaRecorder.instances[0].timeslice).toBe(10000);

    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await screen.findByText("Paused", { selector: "b" });
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    await screen.findByText("Recording", { selector: "b" });
    fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));

    await waitFor(() => expect(api.uploadAudioChunk).toHaveBeenCalledTimes(1));
    expect(api.uploadAudioChunk).toHaveBeenCalledWith(
      "consultation-1",
      expect.any(Blob),
      0,
      expect.any(Number),
    );
    await waitFor(() =>
      expect(api.saveRecordingMetadata).toHaveBeenCalledWith(
        "consultation-1",
        expect.objectContaining({ status: "stopped" }),
      ),
    );
    await screen.findByText("Recording stopped", { selector: "b" });
    const newRecording = screen.getByRole("button", {
      name: "Start a new recording",
    });
    expect(newRecording).toBeEnabled();
    fireEvent.click(newRecording);
    await screen.findByText("Recording", { selector: "b" });
    fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));
    await waitFor(() => expect(api.uploadAudioChunk).toHaveBeenCalledTimes(2));
    expect(api.uploadAudioChunk.mock.calls.map((call) => call[2])).toEqual([0, 1]);
    await waitFor(() =>
      expect(
        api.saveRecordingMetadata.mock.calls.at(-1)[1].status,
      ).toBe("stopped"),
    );
  });

  it("serializes metadata updates so stopping wins over pending recording states", async () => {
    let finishInitialSave;
    api.saveRecordingMetadata.mockImplementationOnce(
      (sessionId, metadata) => new Promise((resolve) => {
        finishInitialSave = () => resolve({
          recording: {
            ...metadata,
            audio_chunk_count: 0,
            updated_at: "2026-12-10T00:00:00Z",
          },
        });
      }),
    );
    await openLiveConsultation();
    fireEvent.click(screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    }));
    const start = await screen.findByRole("button", { name: "Start recording" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    await screen.findByText("Recording", { selector: "b" });
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await screen.findByText("Paused", { selector: "b" });
    fireEvent.click(screen.getByRole("button", { name: "Stop recording" }));

    expect(api.saveRecordingMetadata).toHaveBeenCalledTimes(1);
    await act(async () => finishInitialSave());
    await waitFor(() => {
      expect(api.saveRecordingMetadata.mock.calls.map((call) => call[1].status))
        .toEqual(["recording", "paused", "stopped"]);
      expect(
        screen.getByRole("button", { name: "Start a new recording" }),
      ).toBeEnabled();
    });
  });

  it("shows a microphone permission error and allows retry", async () => {
    getUserMedia
      .mockRejectedValueOnce(Object.assign(new Error("denied"), { name: "NotAllowedError" }))
      .mockResolvedValueOnce(stream);
    await openLiveConsultation();
    fireEvent.click(screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    }));
    const start = await screen.findByRole("button", { name: "Start recording" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Microphone permission was denied. Allow access and retry.",
    );
    expect(screen.getByRole("button", { name: "Start recording" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Start recording" }));
    await screen.findByText("Recording", { selector: "b" });
    expect(getUserMedia).toHaveBeenCalledTimes(2);
  });

  it("locks initialization while microphone permission is pending", async () => {
    let resolveAccess;
    getUserMedia.mockImplementationOnce(
      () => new Promise((resolve) => { resolveAccess = resolve; }),
    );
    await openLiveConsultation();
    fireEvent.click(screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    }));
    const start = await screen.findByRole("button", { name: "Start recording" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);

    expect(
      screen.getByRole("button", { name: "Requesting microphone…" }),
    ).toBeDisabled();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    await act(async () => resolveAccess(stream));
    await screen.findByText("Recording", { selector: "b" });
    expect(MockMediaRecorder.instances).toHaveLength(1);
  });

  it("reports unsupported recording APIs without starting microphone access", async () => {
    vi.stubGlobal("MediaRecorder", undefined);
    await openLiveConsultation();
    fireEvent.click(screen.getByRole("checkbox", {
      name: /Patient consent to record/,
    }));
    const start = await screen.findByRole("button", { name: "Start recording" });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Audio recording is not supported by this browser.",
    );
    expect(getUserMedia).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Start recording" })).toBeEnabled();
  });
});

import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "./api.js";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("API response handling", () => {
  it("parses a JSON response from session deletion", async () => {
    const fetch = vi.fn().mockResolvedValue({
      headers: { get: () => "application/json" },
      ok: true,
      status: 200,
      text: async () => JSON.stringify({ message: "Session data deleted successfully." }),
    });
    vi.stubGlobal("fetch", fetch);

    await expect(api.deleteSession("session-123")).resolves.toEqual({
      message: "Session data deleted successfully.",
    });
    expect(fetch).toHaveBeenCalledWith("/api/patient/session-123", {
      method: "DELETE",
    });
  });

  it("accepts an empty successful response, even with a JSON content type", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      headers: { get: () => "application/json" },
      ok: true,
      status: 204,
      text: async () => "",
    }));

    await expect(api.deleteSession("session-123")).resolves.toBeNull();
  });
});

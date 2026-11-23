// The API client sends the user to /login only when the session is gone, not when a password was wrong
// (Spec 0013: a wrong current password in "change password" is a 401 on a live session).
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiPost, setUnauthorizedHandler } from "../api/client";

function reply(status: number, detail: string) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail }), { status, headers: { "Content-Type": "application/json" } }));
}

afterEach(() => {
  setUnauthorizedHandler(null);
  vi.unstubAllGlobals();
});

describe("401 handling", () => {
  it("keeps the session for a wrong password", async () => {
    const onLost = vi.fn();
    setUnauthorizedHandler(onLost);
    vi.stubGlobal("fetch", reply(401, "invalid_credentials"));
    await expect(apiPost("/api/auth/password", {})).rejects.toBeInstanceOf(ApiError);
    expect(onLost).not.toHaveBeenCalled();
  });

  it("hands a lost session to the sign-in redirect", async () => {
    const onLost = vi.fn();
    setUnauthorizedHandler(onLost);
    vi.stubGlobal("fetch", reply(401, "account_disabled"));
    await expect(apiPost("/api/me/active-role", {})).rejects.toBeInstanceOf(ApiError);
    expect(onLost).toHaveBeenCalledWith("account_disabled");
  });
});

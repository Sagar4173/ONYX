import { describe, it, expect, vi, afterEach } from "vitest";
import api, { usersAPI } from "./api";

describe("usersAPI admin mutations", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("updates a user role with PUT and the backend query parameter", async () => {
    const putSpy = vi.spyOn(api, "put").mockResolvedValue({ data: { ok: true } });
    const patchSpy = vi.spyOn(api, "patch");

    await usersAPI.updateUserRole("user-1", "admin");

    expect(putSpy).toHaveBeenCalledWith("/users/user-1/role", null, {
      params: { new_role: "admin" },
    });
    expect(patchSpy).not.toHaveBeenCalled();
  });

  it("updates a user status with PUT and the backend query parameter", async () => {
    const putSpy = vi.spyOn(api, "put").mockResolvedValue({ data: { ok: true } });

    await usersAPI.updateUserStatus("user-1", "suspended");

    expect(putSpy).toHaveBeenCalledWith("/users/user-1/status", null, {
      params: { new_status: "suspended" },
    });
  });
});

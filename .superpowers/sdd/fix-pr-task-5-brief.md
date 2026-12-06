### Task 5: `aiClient` state read + discard calls

**Files:**
- Modify: `frontend/src/services/aiClient.js` (append after `autoFixApprove`, current line 154)
- Test: `frontend/src/services/aiClient.test.js` (append describes after `autoFixApprove`, current line 335; add exports to the import at line 2-9)

**Interfaces:**
- Consumes: `api` (axios instance from `./api`).
- Produces: `autoFixGetState({scanId, findingId})` â†’ `GET /reports/{scanId}/auto-fix/{findingId}` returns `response.data`; `autoFixDiscard({scanId, findingId})` â†’ `DELETE` same path returns `response.data`. Both use the default axios instance timeout (no override).

- [ ] **Step 1: Write the failing tests**

In `frontend/src/services/aiClient.test.js` add to the import block (after `autoFixApprove,` at line 7):

```js
  autoFixGetState,
  autoFixDiscard,
```

Append at end of file:

```js
describe("autoFixGetState", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("gets the state endpoint and returns the payload", async () => {
    const state = { status: "awaiting_approval", finding_id: "f-1", diff: "d", file_path: "a.py" };
    const getSpy = vi.spyOn(api, "get").mockResolvedValue({ data: state });

    await expect(autoFixGetState({ scanId: "s1", findingId: "f-1" })).resolves.toEqual(state);
    expect(getSpy).toHaveBeenCalledWith("/reports/s1/auto-fix/f-1");
  });
});

describe("autoFixDiscard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("deletes the state endpoint and returns the payload", async () => {
    const deleteSpy = vi.spyOn(api, "delete").mockResolvedValue({ data: { status: "discarded" } });

    await expect(autoFixDiscard({ scanId: "s1", findingId: "f-1" })).resolves.toEqual({
      status: "discarded",
    });
    expect(deleteSpy).toHaveBeenCalledWith("/reports/s1/auto-fix/f-1");
  });
});
```

- [ ] **Step 2: Run the tests to verify they fail**

Run (workdir `frontend`): `cmd /c "npx vitest run src/services/aiClient.test.js"`

Expected: FAIL â€” `autoFixGetState is not a function` / import undefined.

- [ ] **Step 3: Implement the client calls**

Append to `frontend/src/services/aiClient.js`:

```js
export async function autoFixGetState({ scanId, findingId }) {
  const response = await api.get(`/reports/${scanId}/auto-fix/${findingId}`);
  return response.data;
}

export async function autoFixDiscard({ scanId, findingId }) {
  const response = await api.delete(`/reports/${scanId}/auto-fix/${findingId}`);
  return response.data;
}
```

- [ ] **Step 4: Run the tests to verify they pass**

Run (workdir `frontend`): `cmd /c "npx vitest run src/services/aiClient.test.js"`

Expected: all pass (pre-existing count + 2).

- [ ] **Step 5: Prettier + commit**

```powershell
cmd /c "npx prettier --write src/services/aiClient.js src/services/aiClient.test.js"
git add frontend/src/services/aiClient.js frontend/src/services/aiClient.test.js
git commit -m "feat(fix-pr): client calls for state read and discard"
```

---



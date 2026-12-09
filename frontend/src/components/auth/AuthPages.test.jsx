import { describe, it, expect, vi } from "vitest";
import { render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthRoutingHandler } from "./AuthPages";

// These pages fetch nothing on mount, but the contact form imports the API
// client, so keep the module cheap and side-effect free.
vi.mock("../../services/api", () => ({
  api: { post: vi.fn(), get: vi.fn() },
  getApiErrorMessage: (_error, fallback) => fallback,
}));

const renderAt = (path) => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <AuthRoutingHandler authModalOpen={false} setAuthModalOpen={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

const bodyText = () => document.body.textContent.replace(/\s+/g, " ");

/**
 * Every public marketing route must render its own page. The lazy imports are
 * declared once at module scope: when they were created during render, each
 * navigation produced a new lazy component that suspended again, so React kept
 * the previous page committed and the URL changed without the view following.
 *
 * Assertions read textContent because animated headings are split across
 * multiple elements and have no single accessible name.
 */
describe("AuthRoutingHandler public routes", () => {
  it.each([
    ["/", /before they start/i],
    ["/contact", /talk to the team/i],
    ["/docs", /ONYX Documentation/i],
    ["/about", /world-class security accessible/i],
    ["/privacy", /Privacy Policy/i],
    ["/terms", /Terms of Service/i],
    ["/legal", /Data Protection Policy/i],
  ])("renders %s", async (path, copy) => {
    renderAt(path);

    // Landing content animates in, and the full suite runs in parallel, so give
    // the lazy chunk room to resolve.
    await waitFor(() => expect(bodyText()).toMatch(copy), { timeout: 5000 });
  });
});

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ContactPage from "./ContactPage";

vi.mock("../../services/api", () => ({
  api: { post: vi.fn() },
  getApiErrorMessage: (error, fallback) =>
    error?.response?.data?.detail || error?.message || fallback,
}));

import { api } from "../../services/api";

const renderPage = () =>
  render(
    <MemoryRouter>
      <ContactPage />
    </MemoryRouter>
  );

const fillValidForm = () => {
  fireEvent.change(screen.getByLabelText(/^name$/i), {
    target: { value: "Ada Lovelace" },
  });
  fireEvent.change(screen.getByLabelText(/^email$/i), {
    target: { value: "ada@example.com" },
  });
  fireEvent.change(screen.getByLabelText(/^message$/i), {
    target: { value: "I have a question about the SARIF export in scan reports." },
  });
};

describe("ContactPage", () => {
  beforeEach(() => {
    api.post.mockReset();
  });

  it("shows validation errors instead of calling the API", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    expect(await screen.findByText(/please enter your name/i)).toBeInTheDocument();
    expect(screen.getByText(/enter a valid email address/i)).toBeInTheDocument();
    expect(screen.getByText(/at least 20 characters/i)).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });

  it("posts the message and shows the confirmation state", async () => {
    api.post.mockResolvedValue({ status: 202, data: { message: "ok" } });
    renderPage();
    fillValidForm();
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith("/contact", {
        name: "Ada Lovelace",
        email: "ada@example.com",
        topic: "general",
        message: "I have a question about the SARIF export in scan reports.",
        company: "",
      })
    );
    expect(await screen.findByText(/message received/i)).toBeInTheDocument();
  });

  it("surfaces a delivery failure and keeps the form", async () => {
    api.post.mockRejectedValue({
      response: { data: { detail: "We could not send your message." } },
    });
    renderPage();
    fillValidForm();
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("We could not send your message.");
    expect(screen.getByRole("button", { name: /send message/i })).toBeEnabled();
  });
});

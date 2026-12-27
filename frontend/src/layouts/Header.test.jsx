import { describe, it, expect, vi, afterEach } from "vitest";
import { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import Header from "./Header";

vi.mock("../components/auth", () => ({
  useAuth: () => ({
    user: { full_name: "Test User", email: "test@example.com", role: "developer" },
    logout: vi.fn(),
  }),
}));

const LocationProbe = () => {
  const location = useLocation();
  return <span data-testid="location">{location.pathname}</span>;
};

const NotificationHarness = ({ onOpenSearch = vi.fn() }) => {
  const [notifications, setNotifications] = useState([
    {
      id: "n1",
      type: "scan_update",
      message: "Scan completed for Payments",
      timestamp: new Date(),
      data: { project_id: "proj-1" },
    },
  ]);

  return (
    <MemoryRouter initialEntries={["/dashboard"]}>
      <Header
        notifications={notifications}
        onClearNotifications={() => setNotifications([])}
        onDismissNotification={(id) =>
          setNotifications((prev) => prev.filter((item) => item.id !== id))
        }
        onMarkAllRead={() =>
          setNotifications((prev) => prev.map((item) => ({ ...item, read: true })))
        }
        onCommandPaletteOpen={onOpenSearch}
      />
      <Routes>
        <Route path="*" element={<LocationProbe />} />
      </Routes>
    </MemoryRouter>
  );
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Header", () => {
  it("provides a mobile search trigger that opens the command palette", () => {
    const onOpenSearch = vi.fn();
    render(<NotificationHarness onOpenSearch={onOpenSearch} />);

    const searchButtons = screen.getAllByRole("button", { name: "Open search" });
    expect(searchButtons.length).toBeGreaterThanOrEqual(2);
    fireEvent.click(searchButtons[searchButtons.length - 1]);

    expect(onOpenSearch).toHaveBeenCalled();
  });

  it("marks activity read when opened and navigates to the project in-app", async () => {
    render(<NotificationHarness />);

    fireEvent.click(screen.getByRole("button", { name: "Activity (1 unread)" }));
    const notification = await screen.findByRole("button", {
      name: /Scan completed for Payments/,
    });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Activity" })).toBeInTheDocument()
    );

    fireEvent.click(notification);

    expect(screen.getByTestId("location")).toHaveTextContent("/project/proj-1");
  });
});

import { describe, it, expect, vi, beforeEach } from "vitest";
import { WebSocketService } from "./api";

class FakeWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static instances = [];

  constructor(url) {
    this.url = url;
    this.readyState = FakeWebSocket.OPEN;
    FakeWebSocket.instances.push(this);
  }

  close() {
    this.readyState = FakeWebSocket.CLOSED;
  }

  send() {}
}

describe("WebSocketService dispatch", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    FakeWebSocket.instances = [];
    vi.stubGlobal("WebSocket", FakeWebSocket);
  });

  it("delivers a scan_update message to its listener exactly once", () => {
    const service = new WebSocketService();
    service.connect();
    const listener = vi.fn();
    service.on("scan_update", listener);

    FakeWebSocket.instances[0].onmessage({
      data: JSON.stringify({
        type: "scan_update",
        data: { scan_id: "s1", status: "completed", project_name: "demo" },
      }),
    });

    expect(listener).toHaveBeenCalledTimes(1);
    expect(listener.mock.calls[0][0].data.status).toBe("completed");
  });
});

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

  it("delivers messages to every listener for a type", () => {
    const service = new WebSocketService();
    service.connect();
    const first = vi.fn();
    const second = vi.fn();
    service.on("scan_update", first);
    service.on("scan_update", second);

    FakeWebSocket.instances[0].onmessage({
      data: JSON.stringify({
        type: "scan_update",
        data: { scan_id: "s1", status: "running", progress: 42 },
      }),
    });

    expect(first).toHaveBeenCalledTimes(1);
    expect(second).toHaveBeenCalledTimes(1);
    expect(first.mock.calls[0][0].data.progress).toBe(42);
    expect(second.mock.calls[0][0].data.progress).toBe(42);
  });

  it("removes only the specified callback and supports removing all", () => {
    const service = new WebSocketService();
    service.connect();
    const first = vi.fn();
    const second = vi.fn();
    service.on("scan_update", first);
    service.on("scan_update", second);

    service.off("scan_update", first);
    FakeWebSocket.instances[0].onmessage({
      data: JSON.stringify({ type: "scan_update", data: { status: "running" } }),
    });
    expect(first).not.toHaveBeenCalled();
    expect(second).toHaveBeenCalledTimes(1);

    service.off("scan_update");
    FakeWebSocket.instances[0].onmessage({
      data: JSON.stringify({ type: "scan_update", data: { status: "completed" } }),
    });
    expect(second).toHaveBeenCalledTimes(1);
  });

  it("tracks connection state and emits connected/disconnected events", () => {
    const service = new WebSocketService();
    const connected = vi.fn();
    const disconnected = vi.fn();
    service.on("connected", connected);
    service.on("disconnected", disconnected);

    service.connect();
    expect(service.getStatus()).toBe("connecting");
    const socket = FakeWebSocket.instances[0];
    socket.onopen();
    expect(service.getStatus()).toBe("connected");
    expect(connected).toHaveBeenCalledWith(true);

    socket.onclose({ code: 1000 });
    expect(service.getStatus()).toBe("disconnected");
    expect(disconnected).toHaveBeenCalledTimes(1);
  });
});

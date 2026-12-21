import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import ApertureCanvas from "./ApertureCanvas";

const setViewport = (width, height) => {
  Object.defineProperty(window, "innerWidth", { configurable: true, value: width });
  Object.defineProperty(window, "innerHeight", { configurable: true, value: height });
};

const setMatchMedia = (matches) => {
  window.matchMedia = vi.fn((query) => ({
    matches,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  }));
};

const installImmediateObserver = () => {
  class Observer {
    constructor(callback) {
      this.callback = callback;
    }
    observe() {
      this.callback([{ isIntersecting: true }]);
    }
    disconnect() {}
    unobserve() {}
    takeRecords() {
      return [];
    }
  }
  global.IntersectionObserver = Observer;
  window.IntersectionObserver = Observer;
};

const installIdle = () => {
  window.requestIdleCallback = (callback) => {
    callback({ didTimeout: false, timeRemaining: () => 10 });
    return 1;
  };
  window.cancelIdleCallback = vi.fn();
};

let warnSpy;

beforeEach(() => {
  setViewport(1440, 900);
  setMatchMedia(false);
  installImmediateObserver();
  installIdle();
  warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
  warnSpy.mockRestore();
  vi.restoreAllMocks();
  delete window.requestIdleCallback;
  delete window.cancelIdleCallback;
});

describe("ApertureCanvas", () => {
  it("never requests the scene when motion is reduced", () => {
    setMatchMedia(true);
    const loadScene = vi.fn();
    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    expect(loadScene).not.toHaveBeenCalled();
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("never requests the scene on a small viewport or failed WebGL 2 probe", () => {
    setViewport(390, 844);
    const small = vi.fn();
    const first = render(<ApertureCanvas loadScene={small} probe={() => true} />);
    expect(small).not.toHaveBeenCalled();
    first.unmount();

    setViewport(1440, 900);
    const noWebgl = vi.fn();
    render(<ApertureCanvas loadScene={noWebgl} probe={() => false} />);
    expect(noWebgl).not.toHaveBeenCalled();
    expect(screen.getByRole("img")).toBeInTheDocument();
  });

  it("renders the still and does not retry when the lazy import rejects", async () => {
    const loadScene = vi.fn().mockRejectedValue(new Error("chunk blocked"));
    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    await waitFor(() => expect(loadScene).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(warnSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(loadScene).toHaveBeenCalledTimes(1);
  });

  it("falls back permanently when the scene reports a construction error", async () => {
    const fakeScene = {
      mount: vi.fn(),
      setState: vi.fn(),
      resize: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      dispose: vi.fn(),
    };
    let onError;
    const loadScene = vi.fn().mockResolvedValue({
      createApertureScene: (options) => {
        onError = options.onError;
        fakeScene.mount.mockImplementation(() => onError(new Error("renderer failed")));
        return fakeScene;
      },
    });
    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    await waitFor(() => expect(fakeScene.dispose).toHaveBeenCalledTimes(1));
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("img")).toBeInTheDocument();
    expect(screen.getByTestId("aperture-live")).toHaveClass("opacity-0");
    expect(loadScene).toHaveBeenCalledTimes(1);
  });

  it("ignores an in-flight scene load if the stage leaves view before it resolves", async () => {
    let notify;
    class ControlledObserver {
      constructor(callback) {
        this.callback = callback;
      }
      observe() {
        notify = (isIntersecting) => this.callback([{ isIntersecting }]);
        this.callback([{ isIntersecting: true }]);
      }
      disconnect() {}
      unobserve() {}
      takeRecords() {
        return [];
      }
    }
    global.IntersectionObserver = ControlledObserver;
    window.IntersectionObserver = ControlledObserver;

    let resolveFirst;
    const firstLoad = new Promise((resolve) => {
      resolveFirst = resolve;
    });
    const staleScene = {
      mount: vi.fn(),
      setState: vi.fn(),
      resize: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      dispose: vi.fn(),
    };
    const staleModule = { createApertureScene: vi.fn(() => staleScene) };
    const liveScene = {
      mount: vi.fn(),
      setState: vi.fn(),
      resize: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      dispose: vi.fn(),
    };
    const liveModule = { createApertureScene: vi.fn(() => liveScene) };
    const loadScene = vi.fn().mockReturnValueOnce(firstLoad).mockResolvedValueOnce(liveModule);

    render(<ApertureCanvas loadScene={loadScene} probe={() => true} />);
    await waitFor(() => expect(loadScene).toHaveBeenCalledTimes(1));
    act(() => {
      notify(false);
    });
    await act(async () => {
      resolveFirst(staleModule);
      await firstLoad;
    });
    expect(staleModule.createApertureScene).not.toHaveBeenCalled();
    expect(staleScene.mount).not.toHaveBeenCalled();
    expect(screen.getByRole("img")).toBeInTheDocument();

    await act(async () => {
      notify(true);
    });
    await waitFor(() => expect(liveScene.mount).toHaveBeenCalledTimes(1));
    expect(loadScene).toHaveBeenCalledTimes(2);
    expect(screen.getByTestId("aperture-live")).toHaveClass("opacity-100");
  });

  it("mounts once, seeds state, and disposes on unmount", async () => {
    const fakeScene = {
      mount: vi.fn(),
      setState: vi.fn(),
      resize: vi.fn(),
      pause: vi.fn(),
      resume: vi.fn(),
      dispose: vi.fn(),
    };
    const loadScene = vi.fn().mockResolvedValue({
      createApertureScene: () => fakeScene,
    });
    const stateRef = { current: { stage: "scan", stageIndex: 1 } };
    const sceneApiRef = { current: null };
    const { unmount } = render(
      <ApertureCanvas
        loadScene={loadScene}
        probe={() => true}
        stateRef={stateRef}
        sceneApiRef={sceneApiRef}
      />
    );
    await waitFor(() => expect(fakeScene.mount).toHaveBeenCalledTimes(1));
    expect(sceneApiRef.current).toBe(fakeScene);
    expect(fakeScene.setState).toHaveBeenCalledWith(stateRef.current, { immediate: true });
    expect(fakeScene.resize).toHaveBeenCalled();
    unmount();
    expect(fakeScene.dispose).toHaveBeenCalledTimes(1);
  });
});

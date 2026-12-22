import { afterEach, describe, expect, it, vi } from "vitest";
import { BrowserSpeechRecognitionProvider } from "./providers";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("BrowserSpeechRecognitionProvider", () => {
  it("reports unsupported when the browser exposes no recognition API", async () => {
    vi.stubGlobal("window", {});
    const provider = new BrowserSpeechRecognitionProvider();
    expect(provider.isSupported()).toBe(false);
    expect(await provider.localAvailability("en-US")).toBe("unsupported");
  });

  it("passes the chosen live track, language, and on-device requirement to recognition", () => {
    const start = vi.fn();
    let instance: {
      lang: string;
      continuous: boolean;
      interimResults: boolean;
      processLocally?: boolean;
      onstart: (() => void) | null;
      onresult: ((event: Event & { results: ArrayLike<{ isFinal: boolean; 0?: { transcript?: string } }> }) => void) | null;
      onerror: ((event: Event & { error?: string }) => void) | null;
      onend: (() => void) | null;
      start: typeof start;
      stop: () => void;
      abort: () => void;
    } | undefined;
    class Recognition {
      lang = "";
      continuous = true;
      interimResults = false;
      processLocally?: boolean;
      onstart: (() => void) | null = null;
      onresult: ((event: Event & { results: ArrayLike<{ isFinal: boolean; 0?: { transcript?: string } }> }) => void) | null = null;
      onerror: ((event: Event & { error?: string }) => void) | null = null;
      onend: (() => void) | null = null;
      start = start;
      stop = vi.fn();
      abort = vi.fn();
      constructor() { instance = this; }
    }
    Object.defineProperty(Recognition, "available", { value: vi.fn().mockResolvedValue("available") });
    vi.stubGlobal("window", { SpeechRecognition: Recognition });
    const track = { readyState: "live" } as MediaStreamTrack;
    const onStart = vi.fn();
    const provider = new BrowserSpeechRecognitionProvider();
    const session = provider.start(track, "ta-IN", "on-device", {
      onStart,
      onTranscript: vi.fn(),
      onEnd: vi.fn(),
      onError: vi.fn(),
    });

    expect(instance?.lang).toBe("ta-IN");
    expect(instance?.continuous).toBe(false);
    expect(instance?.interimResults).toBe(true);
    expect(instance?.processLocally).toBe(true);
    expect(start).toHaveBeenCalledWith(track);
    instance?.onstart?.();
    expect(onStart).toHaveBeenCalledOnce();
    session.stop();
    expect(instance?.stop).toHaveBeenCalledOnce();
    session.abort();
    expect(instance?.abort).toHaveBeenCalledOnce();
  });
});

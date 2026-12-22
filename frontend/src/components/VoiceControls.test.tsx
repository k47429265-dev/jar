import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VoiceControls } from "./VoiceControls";
import type { RecognitionCallbacks, SpeechRecognitionProvider } from "../voice/providers";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function createRecognition(availability: "available" | "unavailable" = "available") {
  let callbacks: RecognitionCallbacks | undefined;
  const stop = vi.fn(() => callbacks?.onEnd());
  const abort = vi.fn();
  const provider: SpeechRecognitionProvider = {
    isSupported: () => true,
    localAvailability: vi.fn().mockResolvedValue(availability),
    start: vi.fn((_track, _language, _mode, handlers) => {
      callbacks = handlers;
      handlers.onStart();
      return { stop, abort };
    }),
  };
  return { provider, stop, abort, transcript: (text: string) => callbacks?.onTranscript(text, "") };
}

function mediaDevicesMock() {
  const track = { readyState: "live", stop: vi.fn() };
  const stream = { getAudioTracks: () => [track], getTracks: () => [track] };
  const devices = {
    enumerateDevices: vi.fn().mockResolvedValue([{ kind: "audioinput", deviceId: "mic-1", label: "Desk microphone" }]),
    getUserMedia: vi.fn().mockResolvedValue(stream),
  };
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: devices });
  return { track, devices };
}

const baseProps = {
  conversationId: "conversation-1",
  assistantText: "Hello there.",
  assistantMessageId: "assistant-1",
  newlyCompletedAssistantId: null,
  disabled: false,
  privateMode: false,
  onSendTranscript: vi.fn(),
  synthesisProvider: {
    isSupported: () => false,
    voices: () => [],
    speak: vi.fn(),
    pause: vi.fn(),
    resume: vi.fn(),
    cancel: vi.fn(),
  },
};

describe("VoiceControls", () => {
  it("uses an explicitly selected microphone and sends only a reviewed final transcript", async () => {
    const { provider, transcript, stop } = createRecognition();
    const { track, devices } = mediaDevicesMock();
    const onSendTranscript = vi.fn();
    render(<VoiceControls {...baseProps} onSendTranscript={onSendTranscript} recognitionProvider={provider} />);
    await waitFor(() => expect(devices.enumerateDevices).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Microphone"), { target: { value: "mic-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Start push-to-talk" }));
    await waitFor(() => expect(provider.start).toHaveBeenCalled());
    expect(devices.getUserMedia).toHaveBeenCalledWith({ audio: { deviceId: { exact: "mic-1" } } });
    expect(provider.start).toHaveBeenCalledWith(track, "en-US", "on-device", expect.any(Object));
    expect(screen.getByText("Listening — microphone is active")).toBeTruthy();
    act(() => transcript("Turn on the desk lamp"));
    await waitFor(() => expect((screen.getByLabelText("Recognized text — review before sending") as HTMLTextAreaElement).value).toBe("Turn on the desk lamp"));
    expect(onSendTranscript).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Stop listening" }));
    expect(stop).toHaveBeenCalledOnce();
    expect(track.stop).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Send transcript to JARVIS" }));
    expect(onSendTranscript).toHaveBeenCalledWith("Turn on the desk lamp");
  });

  it("requires an explicit opt-in before browser-managed recognition", async () => {
    const { provider } = createRecognition();
    const { track } = mediaDevicesMock();
    render(<VoiceControls {...baseProps} recognitionProvider={provider} />);
    fireEvent.click(screen.getByLabelText("Allow browser-managed recognition (may send audio to a browser provider)"));
    fireEvent.click(screen.getByRole("button", { name: "Start push-to-talk" }));
    await waitFor(() => expect(provider.start).toHaveBeenCalledWith(track, "en-US", "browser-managed", expect.any(Object)));
    expect(provider.localAvailability).not.toHaveBeenCalled();
  });

  it("does not request microphone access when on-device recognition is unavailable", async () => {
    const { provider } = createRecognition("unavailable");
    const { devices } = mediaDevicesMock();
    render(<VoiceControls {...baseProps} recognitionProvider={provider} />);
    fireEvent.click(screen.getByRole("button", { name: "Start push-to-talk" }));
    expect(await screen.findByText(/On-device speech recognition is unavailable/)).toBeTruthy();
    expect(devices.getUserMedia).not.toHaveBeenCalled();
  });

  it("supports speech playback and immediate interruption", () => {
    const synthesisProvider = {
      isSupported: () => true,
      voices: () => [],
      speak: vi.fn((_text: string, _voice: string, _rate: number, callbacks: { onStart: () => void }) => callbacks.onStart()),
      pause: vi.fn(),
      resume: vi.fn(),
      cancel: vi.fn(),
    };
    render(<VoiceControls {...baseProps} synthesisProvider={synthesisProvider} />);
    fireEvent.click(screen.getByRole("button", { name: "Speak latest response" }));
    expect(synthesisProvider.speak).toHaveBeenCalledWith("Hello there.", "", 1, expect.any(Object));
    fireEvent.click(screen.getByRole("button", { name: "Interrupt speech" }));
    expect(synthesisProvider.cancel).toHaveBeenCalled();
  });

  it("releases the microphone and cancels playback when voice is disabled", async () => {
    const { provider } = createRecognition();
    const { track } = mediaDevicesMock();
    const synthesisProvider = { ...baseProps.synthesisProvider, cancel: vi.fn() };
    render(<VoiceControls {...baseProps} synthesisProvider={synthesisProvider} recognitionProvider={provider} />);
    fireEvent.click(screen.getByRole("button", { name: "Start push-to-talk" }));
    await waitFor(() => expect(provider.start).toHaveBeenCalled());
    fireEvent.click(screen.getByLabelText("Enable voice controls"));
    await waitFor(() => expect(track.stop).toHaveBeenCalledOnce());
    expect(synthesisProvider.cancel).toHaveBeenCalled();
    expect(screen.getByText("Microphone off")).toBeTruthy();
  });

  it("releases the microphone when voice controls unmount", async () => {
    const { provider } = createRecognition();
    const { track } = mediaDevicesMock();
    const { unmount } = render(<VoiceControls {...baseProps} recognitionProvider={provider} />);
    fireEvent.click(screen.getByRole("button", { name: "Start push-to-talk" }));
    await waitFor(() => expect(provider.start).toHaveBeenCalled());
    unmount();
    expect(track.stop).toHaveBeenCalledOnce();
  });
});

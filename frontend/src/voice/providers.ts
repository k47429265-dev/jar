export type SpeechProcessingMode = "on-device" | "browser-managed";

export type RecognitionAvailability = "available" | "downloadable" | "unavailable" | "unsupported";

export type SpeechVoice = {
  voiceURI: string;
  name: string;
  lang: string;
  default: boolean;
};

export type RecognitionCallbacks = {
  onStart: () => void;
  onTranscript: (finalText: string, interimText: string) => void;
  onEnd: () => void;
  onError: (message: string) => void;
};

export interface SpeechRecognitionProvider {
  isSupported(): boolean;
  localAvailability(language: string): Promise<RecognitionAvailability>;
  start(
    track: MediaStreamTrack,
    language: string,
    mode: SpeechProcessingMode,
    callbacks: RecognitionCallbacks,
  ): { stop(): void; abort(): void };
}

export interface SpeechSynthesisProvider {
  isSupported(): boolean;
  voices(): SpeechVoice[];
  speak(
    text: string,
    voiceURI: string,
    rate: number,
    callbacks: { onStart: () => void; onEnd: () => void; onError: () => void },
  ): void;
  pause(): void;
  resume(): void;
  cancel(): void;
}

type RecognitionResult = { isFinal: boolean; 0?: { transcript?: string } };
type RecognitionEvent = Event & { results: ArrayLike<RecognitionResult> };
type RecognitionErrorEvent = Event & { error?: string };

type RecognitionInstance = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  processLocally?: boolean;
  onstart: (() => void) | null;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: RecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start(track?: MediaStreamTrack): void;
  stop(): void;
  abort(): void;
};

type RecognitionConstructor = {
  new (): RecognitionInstance;
  available?: (options: { langs: string[]; processLocally: boolean }) => Promise<string>;
};

type SpeechWindow = Window & {
  SpeechRecognition?: RecognitionConstructor;
  webkitSpeechRecognition?: RecognitionConstructor;
};

function recognitionConstructor(): RecognitionConstructor | undefined {
  const speechWindow = window as SpeechWindow;
  return speechWindow.SpeechRecognition ?? speechWindow.webkitSpeechRecognition;
}

function recognitionErrorMessage(code: string | undefined): string {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Microphone or speech recognition permission was denied.";
    case "audio-capture":
      return "The selected microphone is unavailable.";
    case "no-speech":
      return "No speech was recognized. Try again in a quieter place.";
    case "network":
      return "The browser speech service could not complete recognition.";
    case "language-not-supported":
      return "The selected language is not available for speech recognition.";
    default:
      return "Speech recognition stopped unexpectedly.";
  }
}

export class BrowserSpeechRecognitionProvider implements SpeechRecognitionProvider {
  isSupported(): boolean {
    return Boolean(recognitionConstructor());
  }

  async localAvailability(language: string): Promise<RecognitionAvailability> {
    const constructor = recognitionConstructor();
    if (!constructor?.available) return "unsupported";
    try {
      const result = await constructor.available({ langs: [language], processLocally: true });
      if (result === "available" || result === "downloadable" || result === "unavailable") {
        return result;
      }
      return "unavailable";
    } catch {
      return "unavailable";
    }
  }

  start(
    track: MediaStreamTrack,
    language: string,
    mode: SpeechProcessingMode,
    callbacks: RecognitionCallbacks,
  ): { stop(): void; abort(): void } {
    const constructor = recognitionConstructor();
    if (!constructor) throw new Error("Speech recognition is not supported by this browser.");
    const recognition = new constructor();
    if (mode === "on-device" && !("processLocally" in recognition)) {
      throw new Error("This browser cannot guarantee on-device speech recognition.");
    }
    recognition.lang = language;
    recognition.continuous = false;
    recognition.interimResults = true;
    if ("processLocally" in recognition) recognition.processLocally = mode === "on-device";
    recognition.onstart = callbacks.onStart;
    recognition.onresult = (event) => {
      const finalParts: string[] = [];
      const interimParts: string[] = [];
      for (let index = 0; index < event.results.length; index += 1) {
        const result = event.results[index];
        const text = result?.[0]?.transcript?.trim();
        if (!text) continue;
        (result.isFinal ? finalParts : interimParts).push(text);
      }
      callbacks.onTranscript(finalParts.join(" "), interimParts.join(" "));
    };
    recognition.onerror = (event) => callbacks.onError(recognitionErrorMessage(event.error));
    recognition.onend = callbacks.onEnd;
    // Supplying the selected live track avoids silently switching to the browser's default mic.
    recognition.start(track);
    return {
      stop: () => recognition.stop(),
      abort: () => recognition.abort(),
    };
  }
}

export class BrowserSpeechSynthesisProvider implements SpeechSynthesisProvider {
  isSupported(): boolean {
    return typeof window !== "undefined" && "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  }

  voices(): SpeechVoice[] {
    if (!this.isSupported()) return [];
    return window.speechSynthesis.getVoices().map(({ voiceURI, name, lang, default: isDefault }) => ({
      voiceURI,
      name,
      lang,
      default: isDefault,
    }));
  }

  speak(
    text: string,
    voiceURI: string,
    rate: number,
    callbacks: { onStart: () => void; onEnd: () => void; onError: () => void },
  ): void {
    if (!this.isSupported()) throw new Error("Speech playback is not supported by this browser.");
    const utterance = new SpeechSynthesisUtterance(text);
    const voice = this.voices().find((item) => item.voiceURI === voiceURI);
    if (voice) {
      const nativeVoice = window.speechSynthesis.getVoices().find((item) => item.voiceURI === voiceURI);
      if (nativeVoice) utterance.voice = nativeVoice;
    }
    utterance.rate = Math.min(1.5, Math.max(0.75, rate));
    utterance.onstart = callbacks.onStart;
    utterance.onend = callbacks.onEnd;
    utterance.onerror = callbacks.onError;
    window.speechSynthesis.speak(utterance);
  }

  pause(): void {
    if (this.isSupported()) window.speechSynthesis.pause();
  }

  resume(): void {
    if (this.isSupported()) window.speechSynthesis.resume();
  }

  cancel(): void {
    if (this.isSupported()) window.speechSynthesis.cancel();
  }
}

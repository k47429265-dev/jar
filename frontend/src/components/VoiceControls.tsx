import { useEffect, useMemo, useRef, useState } from "react";
import { Mic, MicOff, Pause, Play, Square, Volume2 } from "lucide-react";
import {
  BrowserSpeechRecognitionProvider,
  BrowserSpeechSynthesisProvider,
  type SpeechRecognitionProvider,
  type SpeechSynthesisProvider,
  type SpeechVoice,
} from "../voice/providers";
import "../voice.css";

const LANGUAGES = [
  ["en-US", "English (United States)"],
  ["en-IN", "English (India)"],
  ["ta-IN", "Tamil (India)"],
  ["hi-IN", "Hindi (India)"],
  ["es-ES", "Spanish (Spain)"],
  ["fr-FR", "French (France)"],
] as const;
const MAX_LISTENING_MS = 60_000;
const MAX_SPOKEN_CHARACTERS = 5_000;
const DEFAULT_LANGUAGE = "en-US";

type VoicePreferences = { language: string; voiceURI: string; rate: number; autoSpeak: boolean };
type Microphone = { deviceId: string; label: string };
type RecognitionState = "idle" | "requesting" | "listening" | "stopping" | "error";
type PlaybackState = "idle" | "speaking" | "paused";

type VoiceControlsProps = {
  conversationId: string;
  assistantText: string;
  assistantMessageId: string | null;
  newlyCompletedAssistantId: string | null;
  disabled: boolean;
  privateMode: boolean;
  onSendTranscript: (transcript: string) => void | Promise<void>;
  recognitionProvider?: SpeechRecognitionProvider;
  synthesisProvider?: SpeechSynthesisProvider;
};

function readPreferences(): VoicePreferences {
  const fallback: VoicePreferences = {
    language: DEFAULT_LANGUAGE,
    voiceURI: "",
    rate: 1,
    autoSpeak: false,
  };
  try {
    const stored: unknown = JSON.parse(window.localStorage.getItem("jarvis-voice-preferences") ?? "null");
    if (typeof stored !== "object" || stored === null) return fallback;
    const candidate = stored as Partial<VoicePreferences>;
    return {
      language: LANGUAGES.some(([language]) => language === candidate.language) ? candidate.language! : fallback.language,
      voiceURI: typeof candidate.voiceURI === "string" && candidate.voiceURI.length < 300 ? candidate.voiceURI : "",
      rate: typeof candidate.rate === "number" && candidate.rate >= 0.75 && candidate.rate <= 1.5 ? candidate.rate : 1,
      autoSpeak: candidate.autoSpeak === true,
    };
  } catch {
    return fallback;
  }
}

function plainSpeechText(markdown: string): string {
  return markdown
    .replace(/```[\s\S]*?```/g, " code block omitted. ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1")
    .replace(/^\s{0,3}(#{1,6}|>|[-*+]\s|\d+\.\s)/gm, "")
    .replace(/[ *_~]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, MAX_SPOKEN_CHARACTERS);
}

export function VoiceControls({
  conversationId,
  assistantText,
  assistantMessageId,
  newlyCompletedAssistantId,
  disabled,
  privateMode,
  onSendTranscript,
  recognitionProvider,
  synthesisProvider,
}: VoiceControlsProps) {
  const recognition = useMemo(
    () => recognitionProvider ?? new BrowserSpeechRecognitionProvider(),
    [recognitionProvider],
  );
  const synthesis = useMemo(
    () => synthesisProvider ?? new BrowserSpeechSynthesisProvider(),
    [synthesisProvider],
  );
  const [preferences, setPreferences] = useState(readPreferences);
  const [microphones, setMicrophones] = useState<Microphone[]>([]);
  const [selectedMicrophone, setSelectedMicrophone] = useState("");
  const [browserProcessingAllowed, setBrowserProcessingAllowed] = useState(false);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [recognitionState, setRecognitionState] = useState<RecognitionState>("idle");
  const [playbackState, setPlaybackState] = useState<PlaybackState>("idle");
  const [finalTranscript, setFinalTranscript] = useState("");
  const [interimTranscript, setInterimTranscript] = useState("");
  const [notice, setNotice] = useState("");
  const [voices, setVoices] = useState<SpeechVoice[]>([]);
  const recognitionSession = useRef<{ stop(): void; abort(): void } | null>(null);
  const mediaStream = useRef<MediaStream | null>(null);
  const maximumTimer = useRef<ReturnType<typeof window.setTimeout> | null>(null);
  const releaseTimer = useRef<ReturnType<typeof window.setTimeout> | null>(null);
  const mounted = useRef(true);
  const captureGeneration = useRef(0);
  const currentConversation = useRef(conversationId);
  const lastAssistantMessage = useRef<string | null>(assistantMessageId);

  useEffect(() => {
    try {
      window.localStorage.setItem("jarvis-voice-preferences", JSON.stringify(preferences));
    } catch {
      // Voice preferences are optional and remain in memory if browser storage is disabled.
    }
  }, [preferences]);

  async function refreshMicrophones(): Promise<void> {
    const mediaDevices = navigator.mediaDevices;
    if (!mediaDevices?.enumerateDevices) {
      setNotice("This browser cannot list audio input devices.");
      return;
    }
    try {
      const inputs = (await mediaDevices.enumerateDevices()).filter((device) => device.kind === "audioinput");
      setMicrophones(inputs.map((device, index) => ({
        deviceId: device.deviceId,
        label: device.label.trim() || `Microphone ${index + 1} (label hidden until permission is granted)`,
      })));
      if (!inputs.length) setNotice("No microphone is available. Connect or enable one in browser settings.");
      else setNotice("");
    } catch {
      setNotice("Microphones could not be listed. Check this site's browser permissions.");
    }
  }

  useEffect(() => {
    mounted.current = true;
    void refreshMicrophones();
    const updateVoices = () => setVoices(synthesis.voices());
    updateVoices();
    if ("speechSynthesis" in window) window.speechSynthesis.addEventListener("voiceschanged", updateVoices);
    return () => {
      mounted.current = false;
      captureGeneration.current += 1;
      recognitionSession.current?.abort();
      recognitionSession.current = null;
      if (maximumTimer.current !== null) window.clearTimeout(maximumTimer.current);
      if (releaseTimer.current !== null) window.clearTimeout(releaseTimer.current);
      mediaStream.current?.getTracks().forEach((track) => track.stop());
      mediaStream.current = null;
      synthesis.cancel();
      if ("speechSynthesis" in window) window.speechSynthesis.removeEventListener("voiceschanged", updateVoices);
    };
  }, [recognition, synthesis]);

  function releaseMicrophone(): void {
    if (maximumTimer.current !== null) window.clearTimeout(maximumTimer.current);
    if (releaseTimer.current !== null) window.clearTimeout(releaseTimer.current);
    maximumTimer.current = null;
    releaseTimer.current = null;
    recognitionSession.current = null;
    mediaStream.current?.getTracks().forEach((track) => track.stop());
    mediaStream.current = null;
  }

  function abortListening(clearTranscript = false): void {
    captureGeneration.current += 1;
    recognitionSession.current?.abort();
    releaseMicrophone();
    setRecognitionState("idle");
    if (clearTranscript) {
      setFinalTranscript("");
      setInterimTranscript("");
    }
  }

  useEffect(() => {
    if (voiceEnabled) return;
    captureGeneration.current += 1;
    recognitionSession.current?.abort();
    releaseMicrophone();
    synthesis.cancel();
    setRecognitionState("idle");
    setPlaybackState("idle");
    setFinalTranscript("");
    setInterimTranscript("");
  }, [voiceEnabled, synthesis]);

  useEffect(() => {
    if (currentConversation.current === conversationId) return;
    currentConversation.current = conversationId;
    abortListening(true);
    setNotice("");
  }, [conversationId]);

  async function startListening(): Promise<void> {
    if (!voiceEnabled || disabled || recognitionState === "requesting" || recognitionState === "listening") return;
    if (!recognition.isSupported()) {
      setRecognitionState("error");
      setNotice("Speech recognition is not supported by this browser. You can still use the text chat.");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setRecognitionState("error");
      setNotice("Microphone capture is unavailable. Use HTTPS or localhost and check browser support.");
      return;
    }
    setRecognitionState("requesting");
    setNotice("");
    setFinalTranscript("");
    setInterimTranscript("");
    synthesis.cancel();
    setPlaybackState("idle");
    const mode = browserProcessingAllowed ? "browser-managed" : "on-device";
    const generation = ++captureGeneration.current;
    try {
      if (mode === "on-device") {
        const availability = await recognition.localAvailability(preferences.language);
        if (generation !== captureGeneration.current || !mounted.current) return;
        if (availability !== "available") {
          const message = availability === "downloadable"
            ? "An on-device speech language pack is available but not installed. Install it in your browser, or explicitly allow browser-managed processing."
            : "On-device speech recognition is unavailable for this browser or language. Install a supported local language pack, or explicitly allow browser-managed processing.";
          setRecognitionState("error");
          setNotice(message);
          return;
        }
      }
      const audio = selectedMicrophone
        ? { deviceId: { exact: selectedMicrophone } }
        : true;
      const stream = await navigator.mediaDevices.getUserMedia({ audio });
      if (generation !== captureGeneration.current || !mounted.current) {
        stream.getTracks().forEach((item) => item.stop());
        return;
      }
      const track = stream.getAudioTracks()[0];
      if (!track || track.readyState !== "live") {
        stream.getTracks().forEach((item) => item.stop());
        throw new Error("The selected microphone did not provide a live audio track.");
      }
      mediaStream.current = stream;
      void refreshMicrophones();
      recognitionSession.current = recognition.start(track, preferences.language, mode, {
        onStart: () => { if (mounted.current) setRecognitionState("listening"); },
        onTranscript: (finalText, interimText) => {
          if (!mounted.current) return;
          setFinalTranscript(finalText.slice(0, 20_000));
          setInterimTranscript(interimText.slice(0, 2_000));
        },
        onEnd: () => {
          releaseMicrophone();
          if (mounted.current) setRecognitionState("idle");
        },
        onError: (message) => {
          releaseMicrophone();
          if (mounted.current) {
            setRecognitionState("error");
            setNotice(message);
          }
        },
      });
      setRecognitionState("listening");
      maximumTimer.current = window.setTimeout(() => {
        if (mounted.current) {
          setNotice("The one-minute push-to-talk limit was reached.");
          setRecognitionState("stopping");
        }
        recognitionSession.current?.stop();
        releaseTimer.current = window.setTimeout(() => {
          releaseMicrophone();
          if (mounted.current) setRecognitionState("idle");
        }, 5_000);
      }, MAX_LISTENING_MS);
    } catch (error) {
      releaseMicrophone();
      if (mounted.current) {
        setRecognitionState("error");
        setNotice(error instanceof Error ? error.message : "The microphone could not be started.");
      }
    }
  }

  function stopListening(): void {
    if (recognitionState !== "listening") return;
    setRecognitionState("stopping");
    try {
      recognitionSession.current?.stop();
      releaseTimer.current = window.setTimeout(() => {
        releaseMicrophone();
        if (mounted.current) setRecognitionState("idle");
      }, 5_000);
    } catch {
      releaseMicrophone();
      setRecognitionState("error");
      setNotice("Speech recognition could not be stopped cleanly; microphone resources were released.");
    }
  }

  function speak(text: string): void {
    const spoken = plainSpeechText(text);
    if (!spoken) {
      setNotice("There is no speakable text in the latest response.");
      return;
    }
    if (!synthesis.isSupported()) {
      setNotice("Speech playback is not supported by this browser.");
      return;
    }
    synthesis.cancel();
    try {
      synthesis.speak(spoken, preferences.voiceURI, preferences.rate, {
        onStart: () => { if (mounted.current) setPlaybackState("speaking"); },
        onEnd: () => { if (mounted.current) setPlaybackState("idle"); },
        onError: () => {
          if (mounted.current) {
            setPlaybackState("idle");
            setNotice("The browser speech engine could not play this response.");
          }
        },
      });
      setNotice("");
    } catch {
      setPlaybackState("idle");
      setNotice("The browser speech engine could not start playback.");
    }
  }

  useEffect(() => {
    if (
      voiceEnabled &&
      preferences.autoSpeak &&
      assistantMessageId &&
      assistantMessageId === newlyCompletedAssistantId &&
      assistantMessageId !== lastAssistantMessage.current
    ) {
      lastAssistantMessage.current = assistantMessageId;
      speak(assistantText);
    } else if (assistantMessageId) {
      lastAssistantMessage.current = assistantMessageId;
    }
  }, [assistantMessageId, newlyCompletedAssistantId]);

  function sendTranscript(): void {
    const text = finalTranscript.trim();
    if (!text || disabled) return;
    void onSendTranscript(text);
    setFinalTranscript("");
    setInterimTranscript("");
    setNotice("");
  }

  const microphoneState = recognitionState === "requesting"
    ? "Requesting microphone permission…"
    : recognitionState === "listening"
      ? "Listening — microphone is active"
      : recognitionState === "stopping"
        ? "Stopping and finalizing transcript…"
        : recognitionState === "error"
          ? "Microphone is off — check the message below"
          : finalTranscript
            ? "Microphone off — transcript ready"
            : "Microphone off";

  return <section className="voice-controls" aria-labelledby="voice-controls-title">
    <div className="voice-controls-heading">
      <div><p className="eyebrow">OPTIONAL · PUSH TO TALK</p><h4 id="voice-controls-title">Voice controls</h4></div>
      <span className={`voice-microphone-state${recognitionState === "listening" || recognitionState === "requesting" ? " is-live" : ""}`} role="status" aria-live="polite">
        {recognitionState === "listening" || recognitionState === "requesting" ? <Mic aria-hidden="true" size={15} /> : <MicOff aria-hidden="true" size={15} />}
        {microphoneState}
      </span>
    </div>
    <p className="voice-privacy-note">Voice is off until you start it. On-device recognition is the default; audio stays on-device only when the browser confirms local processing. Browser-managed recognition may send audio to a browser/provider service and requires opt-in. Speech playback may use operating-system services.</p>
    <label className="voice-consent-toggle voice-enable-toggle">
      <input type="checkbox" checked={voiceEnabled} onChange={(event) => setVoiceEnabled(event.target.checked)} />
      Enable voice controls
    </label>
    <div className="voice-preferences" aria-disabled={!voiceEnabled}>
      <label>Input language
        <select value={preferences.language} disabled={!voiceEnabled || recognitionState === "listening" || recognitionState === "requesting"} onChange={(event) => setPreferences((current) => ({ ...current, language: event.target.value }))}>
          {LANGUAGES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label>Microphone
        <select aria-label="Microphone" value={selectedMicrophone} disabled={!voiceEnabled || recognitionState === "listening" || recognitionState === "requesting"} onChange={(event) => setSelectedMicrophone(event.target.value)}>
          <option value="">Default microphone</option>
          {microphones.map((microphone, index) => <option key={`${microphone.deviceId}-${index}`} value={microphone.deviceId}>{microphone.label}</option>)}
        </select>
      </label>
      <button className="voice-secondary-button" type="button" onClick={() => void refreshMicrophones()} disabled={!voiceEnabled || recognitionState === "listening" || recognitionState === "requesting"}>Refresh microphones</button>
      <label>Speech voice
        <select aria-label="Speech voice" value={preferences.voiceURI} onChange={(event) => setPreferences((current) => ({ ...current, voiceURI: event.target.value }))} disabled={!voices.length}>
          <option value="">System default</option>
          {voices.map((voice) => <option key={voice.voiceURI} value={voice.voiceURI}>{voice.name} · {voice.lang}{voice.default ? " · default" : ""}</option>)}
        </select>
      </label>
      <label>Speech speed
        <select aria-label="Speech speed" value={String(preferences.rate)} onChange={(event) => setPreferences((current) => ({ ...current, rate: Number(event.target.value) }))}>
          <option value="0.75">Slow</option><option value="1">Normal</option><option value="1.25">Fast</option><option value="1.5">Fastest</option>
        </select>
      </label>
    </div>
    <label className="voice-consent-toggle">
      <input type="checkbox" checked={browserProcessingAllowed} onChange={(event) => setBrowserProcessingAllowed(event.target.checked)} disabled={!voiceEnabled || recognitionState === "listening" || recognitionState === "requesting"} />
      Allow browser-managed recognition (may send audio to a browser provider)
    </label>
    <label className="voice-consent-toggle">
      <input type="checkbox" checked={preferences.autoSpeak} disabled={!voiceEnabled} onChange={(event) => setPreferences((current) => ({ ...current, autoSpeak: event.target.checked }))} />
      Speak each new JARVIS response automatically
    </label>
    <div className="voice-actions">
      {recognitionState === "listening" ? (
        <button className="voice-primary-button is-recording" type="button" aria-pressed="true" onClick={stopListening}>Stop listening</button>
      ) : (
        <button className="voice-primary-button" type="button" aria-pressed="false" onClick={() => void startListening()} disabled={!voiceEnabled || disabled || recognitionState === "requesting" || recognitionState === "stopping"}>
          {recognitionState === "requesting" ? "Requesting permission…" : "Start push-to-talk"}
        </button>
      )}
      <span className="voice-route-note">Transcript will be sent using the current chat model, privacy mode, budgets, tool permissions and approvals.</span>
    </div>
    {(finalTranscript || interimTranscript) && <div className="voice-transcript">
      <label htmlFor="voice-transcript">Recognized text — review before sending</label>
      <textarea id="voice-transcript" value={`${finalTranscript}${interimTranscript ? `${finalTranscript ? " " : ""}${interimTranscript}` : ""}`} readOnly rows={3} />
      {finalTranscript && <div className="voice-actions">
        <button className="voice-primary-button" type="button" disabled={!voiceEnabled || disabled} onClick={sendTranscript}>Send transcript to JARVIS</button>
        <button className="voice-secondary-button" type="button" onClick={() => { setFinalTranscript(""); setInterimTranscript(""); }}>Discard transcript</button>
      </div>}
    </div>}
    <div className="voice-playback">
      <button className="voice-secondary-button" type="button" disabled={!voiceEnabled || !assistantText || !synthesis.isSupported()} onClick={() => speak(assistantText)}><Volume2 aria-hidden="true" size={14} /> Speak latest response</button>
      {playbackState === "speaking" && <button className="voice-secondary-button" type="button" disabled={!voiceEnabled} onClick={() => { synthesis.pause(); setPlaybackState("paused"); }}><Pause aria-hidden="true" size={14} /> Pause speech</button>}
      {playbackState === "paused" && <button className="voice-secondary-button" type="button" disabled={!voiceEnabled} onClick={() => { synthesis.resume(); setPlaybackState("speaking"); }}><Play aria-hidden="true" size={14} /> Resume speech</button>}
      {playbackState !== "idle" && <button className="voice-secondary-button" type="button" disabled={!voiceEnabled} onClick={() => { synthesis.cancel(); setPlaybackState("idle"); }}><Square aria-hidden="true" size={14} /> Interrupt speech</button>}
    </div>
    <p className="voice-state-note" role="status" aria-live="polite">{notice || (recognitionState === "listening" ? `Press Stop listening to finish; maximum ${MAX_LISTENING_MS / 1000} seconds.` : privateMode ? "This chat is in private-turn mode; transcript persistence follows that existing setting." : "Transcripts are only sent after you review and confirm them.")}</p>
  </section>;
}

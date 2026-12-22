# Phase 14 architecture review — Voice Assistant

## Scope and module boundaries

Phase 14 is browser-side and deliberately adds no backend route, schema, provider credential, external dependency, or persistence migration. `VoiceControls` is lazy-loaded inside the existing selected-conversation workspace. It depends on two narrow browser provider interfaces in `frontend/src/voice/providers.ts`: recognition receives an already-authorized live track, locale, processing mode and callbacks; synthesis receives bounded plain text and voice/rate controls.

The UI owns permission prompts, microphone device selection, the capture stream/session lifecycle, explicit transcript review, browser-processing consent, voice settings, playback controls, visible status/errors and shutdown. The provider adapters own Web Speech API feature detection and event normalization. Browser support is optional: the text chat remains available when recognition or synthesis is not supported.

## Request and response flows

```text
User presses Start push-to-talk
  -> browser getUserMedia({ audio: selected device }) permission
  -> selected live MediaStreamTrack
  -> SpeechRecognition.start(track), locale + on-device/browser-managed mode
  -> bounded interim/final transcript display
  -> user reviews and explicitly sends final text
  -> existing sendChatContent -> POST /api/v1/conversations/{id}/chat (SSE)
  -> existing metering, privacy mode, agent policy and tool approvals

Completed assistant response
  -> optional user-initiated or preference-enabled speech
  -> browser SpeechSynthesisUtterance
  -> pause/resume/cancel controls
```

There is no independent transcript/chat backend. Existing local persistence/private-turn behavior and policy gates are unchanged. Browser TTS is outside the backend cost ledger because no backend provider is called; the operating system/browser may have its own processing behavior.

## Resource bounds and lifecycle

- No microphone request or recording occurs before explicit user action.
- One selected audio track is captured; recognition is non-continuous and each session is capped at 60 seconds.
- Stop, end, error, timeout, conversation switch, master disable, and unmount paths stop all captured media tracks and clear timers. A five-second fallback releases the selected track if recognition does not finish its stop handshake.
- Permission completion is generation-guarded: if the user disables voice or switches conversations while a permission/device promise is pending, a subsequently returned stream is stopped instead of attached.
- Final transcript buffer is capped at 20,000 characters; interim display is capped at 2,000; only user-confirmed final text is submitted. Speech output is plain-text normalized and capped at 5,000 characters.
- User-controlled settings (locale, voice URI, speed, auto-speak) are bounded and optional in localStorage. Raw microphone audio is not recorded to a file or sent to a JARVIS upload endpoint.

## Privacy/security and failure handling

The default policy only selects on-device recognition when the browser's local availability API returns `available`. A browser-managed recognition option is unchecked by default and states that audio may go to the browser/provider. The UI does not claim a browser vendor is private or that all browser recognition is local. Device permission denial, missing devices, missing secure context/API, unsupported locale/provider, no speech and service/network errors remain visible. The current browser interface does not expose a reliable universal capability probe for the `start(audioTrack)` overload; limited browser support can prevent this workflow from functioning on some devices, which is an explicit known limitation rather than a hidden backend fallback.

The transcript is not sent until confirmation, and voice-derived input goes through the existing standard chat request so cost, model, private-turn, tool and approval policies are preserved. Browser synthesis can use device-managed services. No key, audio payload or transcript is sent to a new cloud endpoint by this phase.

## Deliberately deferred

No continuous background microphone use, wake word, local wake-word model, VAD module, audio upload API, backend STT/TTS provider, Realtime stream, audio file storage, remote voice account, or paid speech model was added. These options need separate current provider, privacy, cost, licensing and browser compatibility review. The new interfaces allow later provider adapters without changing the chat policy boundary.

## Verification boundary

Automated tests verify local adapter contracts, UI state and cleanup with fake providers/media tracks. Existing chat regression tests verify the shared endpoint and SSE flow. They do not verify actual browser API support, permission UI, installed on-device language pack, track overload semantics, real transcription, speech playback, vendor data handling, screen-reader experience, or target-device performance. No live provider/audio call occurred. See `PHASE_14_COMPLETION_REPORT.md` and `KNOWN_ISSUES.md`.

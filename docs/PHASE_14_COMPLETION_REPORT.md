# Phase 14 completion report — Voice Assistant

**Date:** 2026-12-20 (UTC)
**Status:** Implemented and locally automated-tested; target-browser microphone, recognition, and playback behavior remain unverified. Stop at Phase 14 and wait for explicit approval before Phase 15.

## Delivered

- Added lazy-loaded, opt-in voice controls to the selected conversation. Microphone capture begins only after the user starts push-to-talk and grants browser permission. Recognition stops on user action, after a 60-second maximum, when the conversation changes, when voice is disabled, or when the component unmounts. A five-second stop fallback releases captured tracks even if browser recognition does not emit its end event.
- Added microphone enumeration/selection and explicit audio track capture. The selected live `MediaStreamTrack` is supplied to the browser recognition API; unsupported browser/API combinations show an actionable error instead of silently selecting a cloud provider. Device labels may be hidden until permission is granted.
- Added default on-device speech recognition where the browser exposes and confirms a ready local language pack. Browser-managed recognition is a separate, unchecked opt-in with an explicit audio-processing disclosure. Supported languages are selectable from a bounded list (English US/India, Tamil India, Hindi India, Spanish, French). Browser APIs remain optional and are not polyfilled.
- Final and interim recognized text are displayed. Only a final transcript, explicitly reviewed and submitted by the user, is sent via the same existing conversation chat stream function and payload as typed text. The current model, local budgets, privacy mode, agent/tool policies, and approval gates therefore remain the existing standard path. Transcripts are not sent automatically.
- Added browser-native speech playback with voice selection, speed choices, optional auto-speak for newly completed responses, manual speak, pause/resume and interrupt controls. Markdown/code fences are stripped or summarized before speech; spoken content is bounded to 5,000 characters. Voice preferences are stored in local browser storage; transcript content is not stored in voice settings.
- Added always-visible microphone/listening state, live-region messages, permission/device/service error messages, a master voice enable switch, and cleanup on disable/unmount/navigation. No microphone is active by default. No wake-word, background listening, speech-provider account, backend endpoint, credential, or new dependency was added.

## Provider and privacy decision

Voice uses browser-provided Web Speech APIs for recognition/synthesis. This avoids introducing a paid backend provider and avoids building new TTS on endpoints/models that current OpenAI documentation says are scheduled for shutdown on 2027-01-06. The provider contracts (`SpeechRecognitionProvider`, `SpeechSynthesisProvider`) isolate the browser adapters and permit a future reviewed provider implementation. Recognition availability is limited and varies by browser/OS; the optional `start(audioTrack)` overload is not universal. On-device mode is required by default and only enabled when local availability is explicitly reported as `available`; otherwise the UI offers browser-managed processing only after opt-in. Browser/OS speech synthesis may also invoke platform services.

## Validation

- New voice unit/component tests cover unsupported browser API, selected track and language pass-through, on-device mode, transcript review/submit gating, no microphone permission request when local recognition is unavailable, master-disable cleanup, and unmount cleanup.
- Existing `ConversationWorkspace` tests exercise the standard chat POST/SSE flow, including typed payload, model selection, privacy mode, streaming and stop/cancel behavior. Voice submits through that same internal send function; it does not create a separate chat endpoint.
- Frontend `npm run typecheck` passed; **31 Vitest tests passed in 11 files**; `npm run build` passed (TypeScript compile plus Vite production build).
- Backend regression: **140 pytest tests passed**. No backend source changed in Phase 14, so Ruff, Alembic migration, dependency and lock checks remain those recorded as passed for Phase 13; they were not rerun for this frontend-only phase.
- Repository `git diff --check` passed.

## Limits and unverified behavior

- No real microphone/device, permission prompt, browser recognition model/language pack, speech playback, or accessibility tool was manually tested. Automated tests use fake providers and mocked media tracks; they do not establish real browser compatibility, transcript accuracy/latency, or privacy behavior of a browser vendor.
- Web Speech API support is limited and differs across browsers. On-device recognition requires a browser implementation with local processing support and an installed language pack. The selected live track overload is also not widely implemented. Browser-managed recognition can transmit audio to the browser's speech service; this mode requires a separate explicit checkbox. Do not infer that browser-managed processing is local or private.
- On-device recording is captured using `getUserMedia` for the selected track and is released after each bounded push-to-talk session. Recognition may stop early based on browser behavior; final transcript quality may vary. No audio file is recorded, uploaded to JARVIS, or persisted by this feature.
- Speech synthesis is browser/OS-provided rather than a JARVIS-controlled provider: available voices, pronunciation, playback controls and any platform processing depend on the device. There is no generated audio file or server-side speech stream.
- Multilingual selection is limited to the six configured locales, and availability is not guaranteed. No optional local wake-word support was added.
- No live/paid provider call, account setup, billing change, credential configuration, or real external audio transmission was performed by this implementation/testing.

## Files

Implementation: `frontend/src/voice/providers.ts`, `frontend/src/components/VoiceControls.tsx`, `frontend/src/voice.css`, `frontend/src/components/ConversationWorkspace.tsx`. Tests: `frontend/src/voice/providers.test.ts`, `frontend/src/components/VoiceControls.test.tsx`.

See `PHASE_14_ARCHITECTURE_REVIEW.md`, ADR-0022, `SECURITY.md`, `TECH_RESEARCH.md`, and `KNOWN_ISSUES.md`.

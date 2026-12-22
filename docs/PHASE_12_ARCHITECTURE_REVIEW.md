# Phase 12 architecture review — Memory and Knowledge Base

**Date:** 2026-12-20 (UTC)
**Status:** Implemented and locally acceptance-tested; stop for approval before Phase 13.
**Authoritative scope:** `JARVIS_Master_Architecture_and_Development_Plan.docx`, Phase 12.

## Decision summary

Phase 12 reuses the existing SQLite/SQLAlchemy/Alembic store and local API. It adds three explicit knowledge entities plus one summary entity:

- `MemoryEntry`: user-authored memory text, category, user/project scope and timestamps.
- `KnowledgeDocument`: safe display filename, MIME label, SHA-256, scope and created time. Uploaded file bytes are deliberately not stored.
- `KnowledgeChunk`: bounded extracted text, ordinal and source location, cascaded with its document.
- `ConversationSummary`: extractive local digest, keyed by conversation and cascaded on conversation deletion.

Migration `20261220_0006` creates these tables and indexes. Existing SQLAlchemy/Alembic patterns are unchanged. The model adds only `pypdf==6.9.2` to extract PDF text; `uv.lock` is regenerated. DOCX and XLSX use standard-library ZIP/XML parsing. No FTS extension, vector database, embedding API, framework, upload middleware or office-parsing library was added.

## Memory behavior and scope

Memories are explicit rather than inferred from general conversation. Users can add/update/delete personal or project-scoped entries, categorize as preference/profile/project/fact, list, and keyword-filter them. A conservative leading phrase such as “Please remember that I prefer concise answers” is recognized on ordinary chat only; it creates one memory in personal scope unless the chat request explicitly selects a project. Other ordinary chat does not create memory. Credential-like memory values are rejected by the existing shared heuristic.

Retrieval filters personal records separately from a supplied project ID. Project records are only selected for the exact matching ID and never cross into another project's result set. The API is still a same-device, unauthenticated local API, and project scope is not an ACL against a hostile local API caller.

## Document extraction and retrieval

Raw upload requests are streamed and capped at 10 MiB. Extracted text is limited to five million characters. TXT, Markdown and CSV require UTF-8; DOCX and XLSX text is extracted from OOXML; PDFs use pypdf text extraction. Extracted passages retain line, page, paragraph or spreadsheet sheet/row locations where the format exposes them. Text is normalized and divided into approximately 1,200-character chunks with 120-character overlap. The database retains chunks and metadata only; original bytes are discarded after a successful index.

Keyword retrieval tokenizes Unicode words, compares unique query/document term overlap with a normalized score, returns a bounded top-k set (maximum 10), and includes excerpt, filename and source location. Chat context includes a few matching personal/project memories and document excerpts; it does not include a whole uploaded document. Completed chat responses append citations from the actual retrieved document metadata, even if the model omits citation formatting. No semantic/vector retrieval was added: the test corpus validates local keyword ranking and deletion, but there is not yet a representative quality benchmark to justify embeddings or another dependency.

Deletion removes document metadata and cascades its chunks from active retrieval. Memory deletion removes the entry from search. The application does not retain original documents for background reindex; the reindex endpoint takes replacement raw bytes and rebuilds chunks. This is an explicit privacy/storage choice rather than a source backup feature.

## Context summaries and private turn

After a conversation exceeds 30 stored messages, the backend generates a deterministic extractive digest from bounded earlier turns and stores it locally. Subsequent ordinary chat includes that digest plus the latest 12 messages, reducing repeated transcript context. The digest is not a replacement transcript and does not delete user-visible history. It is heuristic and contains selected message text; it is not a model-authored semantic summary.

Private-turn mode is request-scoped. The user prompt is sent to the selected configured model but not stored as a chat message; the generated assistant response is returned to the UI with an ephemeral ID and is not stored. In that mode, memory/document/summary retrieval, explicit remember creation and summary refresh are skipped. Provider metering/usage records and separate tool approval/audit records are governed by their own subsystems and can still persist. Thus the mode means “do not save this exchange in ordinary conversation/memory,” not zero provider retention or no operational metadata.

## Security/resource considerations

- Input, extracted character count, indexed chunks, provider context, memory text and search result count are bounded.
- Upload body consumption is streamed with an incremental size limit, not unbounded `Request.body()` accumulation.
- OOXML members and aggregate expanded ZIP content are limited to 5 MB/2,000 entries to reduce decompression-bomb exposure; parsers receive only known XML members. PDF parsing remains bounded by compressed upload and extracted text caps.
- Filenames are reduced to their basename; scope values are validated and never treated as paths.
- User/project content and document instructions remain untrusted. Retrieved content is context only and cannot change backend permissions.
- The SQLite database remains unencrypted at rest; API remains local/unauthenticated.
- Uploaded bytes are not stored, but extracted document content and explicit memory text are persisted locally in SQLite.

## Known limitations

1. Ranking is token overlap, not SQLite FTS5/BM25 or semantic search; relevance has only focused unit checks, not a representative benchmark.
2. Legacy Excel `.xls`, OCR, image-only PDF retrieval, PPTX, and HTML ingestion are unsupported.
3. Reindexing requires re-upload; originals are discarded. The UI makes this storage boundary explicit.
4. Citations point to retrieved source chunks but do not prove every generated claim is entailed by those chunks. Live model citation quality was not tested.
5. Extractive summaries use bounded source snippets and can omit important older context.
6. Private mode still sends the current prompt to the configured model and retains provider cost/usage data; tool activity has independent persistence.
7. Memory/project IDs are application-level scopes and the same-user API is not authenticated.
8. Automated tests and builds are not substitutes for manual responsive/accessibility/device QA.

## Verification evidence

- New tests cover memory restart persistence, personal/project isolation, query filtering, explicit command creation, private-turn no-save behavior, document source locations/search/deletion, chat citation output, text/DOCX/XLSX/PDF parsing and migration metadata.
- Final local verification is recorded in `PHASE_12_COMPLETION_REPORT.md` and `TESTING.md`.
- No live model request, cloud operation, account creation or paid action occurred.

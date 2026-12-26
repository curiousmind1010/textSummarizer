# Version History

This file records major user-visible features and implementation changes in TextSummarizer. Dates describe the development sessions recorded in the project conversation. They are not release or deployment timestamps.

## 2026-12-14 — v0.1.0 — Local summarizer foundation

- Created a local React and FastAPI application for summarizing `.txt` and text-based `.pdf` files.
- Added PDF text extraction, transcript validation, and upload handling.
- Integrated an OpenAI-compatible chat completions API with OpenRouter configuration through `backend/.env`.
- Added structured meeting notes and action item prompting with transcript-only requirements.
- Added a responsive upload and results interface with copy, Markdown download, and PDF print export.
- Added local setup and run instructions.

## 2026-12-16 — v0.2.0 — Multiple summary contexts and UI updates

- Added a summary context selector for Meeting and Learning / video summaries.
- Mapped the selections to `backend/SysPrompt_meetingSummary.md` and `backend/SysPrompt_videoSummary.md`.
- Updated the results heading to reflect the selected context.
- Added elapsed-time feedback for summary requests.
- Added display of the actual model returned by OpenRouter and its published context window when available.
- Improved handling of truncated or empty model replies with continuation and retry attempts.
- Added bounded retry handling for temporary HTTP 429 rate limits, honoring short `Retry-After` values.
- Updated the interface branding and copy, removed the empty-state helper sentence, and added the no-file-size-cap presentation.

## 2026-12-23 — v0.3.0 — Cleaner-first summarization and compact UI

- Added a preprocessing step for `.txt`, `.srt`, `.vtt`, `.md`, and `.pdf` uploads.
- Added transcript cleanup for timestamps, sound tags, pause marks, filler words, repeated words, `>>` markers, trailing echoes, and empty lines.
- Added a download action for the cleaned `.txt` copy.
- Changed summary generation to send cleaned transcript text to the LLM.
- Improved the upload panel at short viewport heights so the summarize button remains visible.
- Kept the selected filename visible and removed extra helper text from the empty upload area.
- Simplified the supported-file badge to `TXT, MD, PDF`.

## 2026-12-24 — v0.4.0 — Template-based summaries

- Added Markdown output templates for meeting and learning summaries.
- Paired each summary context with its matching system prompt and template.
- Updated the backend to include the selected template in the LLM request and follow its section order, headings, and tables.
- Updated the README with the prompt and template file locations.

## Current behavior and known limits

- Uploaded transcripts are sent to the configured OpenRouter model. They are not stored by the application.
- Scanned PDFs without extractable text require OCR, which is not included.
- Context size and output limits depend on the model OpenRouter serves. The free model router can select different models across requests.
- Free model requests can be rate limited by OpenRouter or an upstream provider.

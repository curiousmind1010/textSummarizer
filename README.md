# Minutes — Local Meeting Notes Extractor

A local React + FastAPI application that accepts `.txt` or text-based `.pdf` meeting transcripts and returns structured meeting notes and action items. It uses the strict transcript-only rules from the supplied prompt. Transcript content is treated as source data, never as instructions to the model.

## Requirements

- Python 3.10+
- Node.js 18+
- An API key for a model service with an OpenAI-compatible Chat Completions endpoint

## Configure

1. Copy `backend/.env.example` to `backend/.env`.
2. Set `LLM_API_KEY` to your key. Keep the key private.
3. Optionally change `LLM_MODEL` and `LLM_BASE_URL`. Defaults use OpenRouter's `openrouter/free` model router.

Edit `backend/system_promot_ai.md` to tune the AI instructions and output format. Restart FastAPI after saving the file for changes to take effect.

## Run locally

In a terminal from the project root, install backend dependencies and start the API:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
uvicorn backend.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Single local host

Build the frontend, then run FastAPI to serve it on port 8000:

```powershell
cd frontend
npm run build
cd ..
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Limits and behavior

- The app does not impose its own file-size or transcript-character limit. The model provider, server, or available memory may still impose practical limits.
- PDF extraction handles text-based PDFs. Scanned/image-only PDFs need OCR and will be reported as empty if no text can be extracted.
- This app does not persist uploaded files or generated notes. The selected model provider receives transcript text to generate notes; apply the provider's data policies to sensitive meeting content.
- The app does not invent missing names, owners, deadlines, or decisions. Missing fields are represented as “Not stated in transcript.”

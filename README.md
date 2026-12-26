# Text Summarizer

Text Summarizer is a local React and FastAPI application that prepares text files for summarization and creates meeting or learning notes with OpenRouter.

## Features

- Accepts `.txt`, `.srt`, `.vtt`, `.md`, and `.pdf` files.
- Extracts text from PDFs and pre-cleans uploaded text before summarization. Cleanup removes timestamps, sound tags, pause marks, filler words, repeated words, `>>` markers, trailing echoes, and empty lines.
- Lets the user download the cleaned transcript as a `.txt` file.
- Offers Meeting and Learning / video summary contexts.
- Uses a separate system prompt and Markdown template for each context.
- Displays the model used for the request, its published context window when available, and the input and output token counts returned by OpenRouter.
- Exports summaries as Markdown or through the browser's PDF print dialog.
- Keeps uploaded files and generated summaries in memory for the request. The selected model provider receives the cleaned transcript.

## Prompt and template files

Edit these files under `backend/` to customize instructions and output structure.

| Context | System prompt | Output template |
|---|---|---|
| Meeting | `SysPrompt_meetingSummary.md` | `template_meetingSummary.md` |
| Learning / video | `SysPrompt_videoSummary.md` | `template_videoSummary.md` |

Restart FastAPI after changing these files.

## Requirements

- Python 3.10+
- Node.js 18+
- An OpenRouter API key

## Configure

1. Copy `backend/.env.example` to `backend/.env`.
2. Set `LLM_API_KEY` to your OpenRouter key. Keep the key private.
3. Set `LLM_BASE_URL=https://openrouter.ai/api/v1` and choose a model in `LLM_MODEL`. The example defaults use `openrouter/free`.

## Run locally

In one terminal at the project root, install backend dependencies and start FastAPI.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
py -m uvicorn backend.main:app --reload
```

In a second terminal, start the React development server.

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Serve the built UI from FastAPI

Build the frontend, then start FastAPI from the project root.

```powershell
cd frontend
npm run build
cd ..
py -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Behavior and limits

- The application does not set a file-size or transcript-character cap. OpenRouter, the chosen model, server resources, and model context limits still apply.
- Token counts come from OpenRouter response usage data. If the backend continues a truncated response, reported counts include the continuation requests.
- `openrouter/free` may select different models for different requests. The context window and rate limits can vary with the selected model and provider.
- Free model requests can be rate limited by OpenRouter or an upstream provider. The app reports HTTP 429 details when OpenRouter includes them and retries short temporary limits.
- Scanned PDFs without embedded text need OCR, which is not included.

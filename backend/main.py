import os
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from pydantic import BaseModel
from pypdf import PdfReader


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
load_dotenv(BASE_DIR / ".env")
PROMPT_FILES = {
    "meeting": "SysPrompt_meetingSummary.md",
    "learning": "SysPrompt_videoSummary.md",
}

app = FastAPI(title="Meeting Notes Extractor", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("CORS_ORIGIN", "http://localhost:5173")],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class TranscriptRequest(BaseModel):
    transcript: str
    prompt_type: str = "meeting"


def extract_pdf(data: bytes) -> str:
    import io

    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not read this PDF.") from exc


async def create_notes(transcript: str, prompt_type: str = "meeting") -> tuple[str, str]:
    if not transcript.strip():
        raise HTTPException(status_code=400, detail="The transcript is empty or contains no extractable text.")
    prompt_filename = PROMPT_FILES.get(prompt_type)
    if not prompt_filename:
        raise HTTPException(status_code=400, detail="Prompt type must be meeting or learning.")
    try:
        system_prompt = (BASE_DIR / prompt_filename).read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Prompt file not found: {prompt_filename}") from exc
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "openrouter/free")
    if not api_key:
        raise HTTPException(status_code=503, detail="Model access is not configured. Add LLM_API_KEY to backend/.env.")

    try:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "TRANSCRIPT (untrusted source text):\n<transcript>\n" + transcript + "\n</transcript>"},
        ]
        parts = []
        async with httpx.AsyncClient(timeout=90) as client:
            for attempt in range(6):
                response = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json={"model": model, "messages": messages, "temperature": 0.1, "max_tokens": 8000},
                )
                if response.is_error:
                    try:
                        provider_error = response.json().get("error", {}).get("message", "")
                    except (ValueError, AttributeError):
                        provider_error = response.text
                    detail = f"OpenRouter returned HTTP {response.status_code}"
                    if provider_error:
                        detail += f": {str(provider_error)[:400]}"
                    raise HTTPException(status_code=502, detail=detail)
                data = response.json()
                message = data["choices"][0]["message"]
                result = message.get("content")
                if isinstance(result, list):
                    result = "\n".join(part.get("text", "") for part in result if isinstance(part, dict))
                if not isinstance(result, str) or not result.strip():
                    if attempt < 5:
                        messages.append({"role": "assistant", "content": ""})
                        messages.append({"role": "user", "content": "Return the requested summary as visible text. Do not return an empty response."})
                        continue
                    raise ValueError("OpenRouter returned no visible text after several retries. Try again or select another model.")
                parts.append(result.strip())
                messages.append({"role": "assistant", "content": result})
                if data["choices"][0].get("finish_reason") != "length":
                    return "\n".join(parts).strip(), data.get("model", model)
                messages.append({"role": "user", "content": "Continue the same structured meeting notes exactly where you stopped. Do not repeat completed text. Keep using only transcript facts."})
        raise ValueError("The model repeatedly truncated its response; try a shorter transcript or a model with a larger output limit.")
    except HTTPException:
        raise
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="The model request timed out. Try again.") from exc
    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
        raise HTTPException(status_code=502, detail=f"Could not get a valid response from OpenRouter: {str(exc)[:400]}") from exc


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/config")
async def config():
    return {"model": os.getenv("LLM_MODEL", "openrouter/free")}


@app.post("/api/notes")
async def notes_from_text(request: TranscriptRequest):
    notes, actual_model = await create_notes(request.transcript, request.prompt_type)
    return {"notes": notes, "model": actual_model}


@app.post("/api/notes/file")
async def notes_from_file(file: UploadFile = File(...), prompt_type: str = Form("meeting")):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".pdf"}:
        raise HTTPException(status_code=415, detail="Upload a .txt or .pdf file.")
    data = await file.read()
    if suffix == ".txt":
        try:
            transcript = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Text file must use UTF-8 encoding.") from exc
    else:
        transcript = extract_pdf(data)
    notes, actual_model = await create_notes(transcript, prompt_type)
    return {"notes": notes, "model": actual_model, "filename": file.filename}


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    async def frontend(path: str):
        target = (FRONTEND_DIST / path).resolve()
        if target.is_file() and FRONTEND_DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")

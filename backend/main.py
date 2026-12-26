import asyncio
import os
import re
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
TEMPLATE_FILES = {
    "meeting": "template_meetingSummary.md",
    "learning": "template_videoSummary.md",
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


TIMESTAMP = r"(?:\d{1,2}:)?\d{1,4}:\d{2}(?:[.,]\d{1,3})?"
TIMESTAMP_RANGE = re.compile(rf"^\s*{TIMESTAMP}\s*-->\s*{TIMESTAMP}.*$")
LEADING_TIMESTAMP = re.compile(rf"^\s*{TIMESTAMP}(?![\d:])(?:\s*[-–|]\s*{TIMESTAMP})?\s*[-–|]?\s*")
SOUND_TAGS = re.compile(r"\[[^\]\n]{0,40}\b(?:music|applause|laughter|laughs|laughing|chuckles|cheering|cheers|pause|silence|noise|coughs|coughing|sighs|crosstalk)\b[^\]\n]{0,40}\]|\([^)\n]{0,40}\b(?:music|applause|laughter|laughs|laughing|chuckles|cheering|cheers|pause|silence|noise|coughs|coughing|sighs|crosstalk)\b[^)\n]{0,40}\)|[♪♫]+", re.I)
FILLERS = re.compile(r"(?<![\w'’-])(?:u+m+|u+h+|uhm+|e+r|erm+|h+m+)(?![\w'’-])", re.I)
REPEATED_WORDS = re.compile(r"(?<![\w'’-])([\w]+(?:['’][\w]+)?)(?:[ \t]+\1)+(?![\w'’-])", re.I)
ECHO = re.compile(r"(?<![\w'’])([\w]+(?:['’][\w]+)?)(?:[\s.,!?;…-]+\1){2,}[.,!?;…]*", re.I)
TRAILING_ECHO = re.compile(r"(?<![\w'’])((?:[\w]+(?:['’][\w]+)?[ \t]+){1,5}[\w]+(?:['’][\w]+)?)(?:[ \t]*[,.;:!?…-]*[ \t]*\1){2,}[ \t]*[,.;:!?…-]*$", re.I)


def clean_transcript(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned = []
    for line in lines:
        if TIMESTAMP_RANGE.match(line) or re.match(r"^\s*WEBVTT\b", line):
            continue
        line = re.sub(r"\[\s*" + TIMESTAMP + r"(?:\s*[-–]\s*" + TIMESTAMP + r")?\s*\]|\(\s*" + TIMESTAMP + r"(?:\s*[-–]\s*" + TIMESTAMP + r")?\s*\)", " ", line)
        line = LEADING_TIMESTAMP.sub("", line)
        line = re.sub(r">>{2,}[ \t]*|>{2,}[ \t]*", "", line)
        line = SOUND_TAGS.sub(" ", line)
        line = re.sub(r"\.{2,}|…|(?<!<!)--+(?!>)", " ", line)
        line = FILLERS.sub(" ", line)
        line = REPEATED_WORDS.sub(r"\1", line)
        line = re.sub(r"[ \t]{2,}", " ", line).strip(" ,.;:!?")
        line = ECHO.sub("", line).strip()
        line = TRAILING_ECHO.sub("", line).strip()
        if line:
            cleaned.append(line)
    return "\n".join(cleaned)


async def create_notes(transcript: str, prompt_type: str = "meeting") -> tuple[str, str, int | None, dict[str, int]]:
    if not transcript.strip():
        raise HTTPException(status_code=400, detail="The transcript is empty or contains no extractable text.")
    prompt_filename = PROMPT_FILES.get(prompt_type)
    template_filename = TEMPLATE_FILES.get(prompt_type)
    if not prompt_filename or not template_filename:
        raise HTTPException(status_code=400, detail="Prompt type must be meeting or learning.")
    try:
        system_prompt = (BASE_DIR / prompt_filename).read_text(encoding="utf-8").strip()
        output_template = (BASE_DIR / template_filename).read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Prompt or template file is unavailable for {prompt_type} summary.") from exc
    system_prompt += (
        "\n\nFormat the answer using the following Markdown template. Preserve its headings, section order, and tables. "
        "Fill only fields supported by the cleaned source. Omit unsupported optional sections or mark required unknown fields as stated by the selected system prompt. "
        "Remove template guidance comments and placeholder instructions from the final answer.\n\n"
        "OUTPUT TEMPLATE:\n```markdown\n" + output_template + "\n```"
    )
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
        usage_totals = {"prompt_tokens": 0, "completion_tokens": 0}
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=20, read=None, write=60, pool=60)) as client:
            for attempt in range(6):
                for rate_attempt in range(2):
                    response = await client.post(
                        f"{base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        json={"model": model, "messages": messages, "temperature": 0.1, "max_tokens": 8000},
                    )
                    if response.status_code != 429:
                        break
                    try:
                        error = response.json().get("error", {})
                        if not isinstance(error, dict):
                            error = {"message": str(error)}
                        limit_source = str((error.get("metadata") or {}).get("limit_source", ""))
                        provider_error = str(error.get("message", ""))
                    except (ValueError, AttributeError, TypeError):
                        limit_source = ""
                        provider_error = response.text
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = float(retry_after) if retry_after else 2 ** (rate_attempt + 1)
                    except ValueError:
                        delay = 16
                    if rate_attempt == 1 or "daily" in limit_source.lower() or delay > 5:
                        break
                    await asyncio.sleep(max(1, delay))
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After")
                    headers = {"Retry-After": retry_after} if retry_after else None
                    source_note = f" Limit source: {limit_source}." if limit_source else ""
                    if "upstream" in limit_source.lower() or "provider" in limit_source.lower():
                        detail = "The upstream model provider is rate-limiting this request."
                    elif limit_source:
                        detail = f"OpenRouter is rate-limiting this request ({limit_source})."
                    else:
                        detail = "OpenRouter or the upstream model provider is rate-limiting this request."
                    if retry_after:
                        detail += f" Retry after {retry_after} seconds."
                    if provider_error and provider_error.lower() not in detail.lower():
                        detail += f" Provider message: {provider_error[:250]}"
                    raise HTTPException(status_code=429, detail=detail + source_note, headers=headers)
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
                usage_data = data.get("usage") or {}
                usage_totals["prompt_tokens"] += int(usage_data.get("prompt_tokens", 0) or 0)
                usage_totals["completion_tokens"] += int(usage_data.get("completion_tokens", 0) or 0)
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
                    actual_model = data.get("model", model)
                    context_length = None
                    try:
                        model_response = await client.get(
                            f"{base_url}/model/{actual_model}",
                            headers={"Authorization": f"Bearer {api_key}"},
                        )
                        if model_response.is_success:
                            context_length = model_response.json().get("data", {}).get("context_length")
                    except (httpx.HTTPError, ValueError, AttributeError):
                        pass
                    return "\n".join(parts).strip(), actual_model, context_length, usage_totals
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
    cleaned = clean_transcript(request.transcript)
    notes, actual_model, context_length, usage = await create_notes(cleaned, request.prompt_type)
    return {"notes": notes, "model": actual_model, "context_length": context_length, "usage": usage}


@app.post("/api/notes/file")
async def notes_from_file(file: UploadFile = File(...), prompt_type: str = Form("meeting")):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".srt", ".vtt", ".md", ".pdf"}:
        raise HTTPException(status_code=415, detail="Upload a .txt, .srt, .vtt, .md, or .pdf file.")
    data = await file.read()
    if suffix == ".txt":
        try:
            transcript = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Text file must use UTF-8 encoding.") from exc
    else:
        transcript = extract_pdf(data)
    notes, actual_model, context_length, usage = await create_notes(clean_transcript(transcript), prompt_type)
    return {"notes": notes, "model": actual_model, "context_length": context_length, "usage": usage, "filename": file.filename}


@app.post("/api/clean/file")
async def clean_file(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".srt", ".vtt", ".md", ".pdf"}:
        raise HTTPException(status_code=415, detail="Upload a .txt, .srt, .vtt, .md, or .pdf file.")
    data = await file.read()
    if suffix == ".pdf":
        transcript = extract_pdf(data)
    else:
        try:
            transcript = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Text file must use UTF-8 encoding.") from exc
    cleaned = clean_transcript(transcript)
    if not cleaned:
        raise HTTPException(status_code=400, detail="No text remains after cleaning this file.")
    return {"cleaned_text": cleaned, "filename": file.filename}


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    async def frontend(path: str):
        target = (FRONTEND_DIST / path).resolve()
        if target.is_file() and FRONTEND_DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")

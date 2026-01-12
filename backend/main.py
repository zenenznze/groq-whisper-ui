import os
import shutil
import uuid
import logging
from typing import Dict, List, Optional
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from transcriber import ElevenLabsTranscriber, TranscriptionConfig, sec_to_hhmmss

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("elevenlabs-whisper-backend")

# Load environment variables
load_dotenv()

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
UPLOAD_DIR = Path("uploads")
OUTPUT_DIR = UPLOAD_DIR / "outputs"

# Ensure directories exist
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


class TaskStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


class TaskInfo(BaseModel):
    id: str
    filename: str
    status: str
    progress: float
    message: str
    result_path: Optional[str] = None
    error: Optional[str] = None


class TranscribeRequest(BaseModel):
    file_id: str
    speed: float = 1.0  # Default speed changed to 1.0 as we rely on native speed or handle it same way
    language: str = "en"  # Default to English or keep 'zh' if user prefers
    model: str = "scribe_v2"
    api_key: Optional[str] = None


# In-memory storage for task status
task_store: Dict[str, TaskInfo] = {}

# Global Transcriber instance
transcriber: Optional[ElevenLabsTranscriber] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global transcriber, ELEVENLABS_API_KEY
    ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")
    if not ELEVENLABS_API_KEY:
        logger.warning("ELEVENLABS_API_KEY not found in environment variables.")
    else:
        transcriber = ElevenLabsTranscriber(api_key=ELEVENLABS_API_KEY)
    yield
    # Cleanup if needed


app = FastAPI(lifespan=lifespan)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For development, allow all. In production, be specific.
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    file_id = str(uuid.uuid4())
    filename = file.filename or "unknown_file"
    file_ext = Path(filename).suffix
    file_path = UPLOAD_DIR / f"{file_id}{file_ext}"

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    task_store[file_id] = TaskInfo(
        id=file_id,
        filename=filename,
        status=TaskStatus.PENDING,
        progress=0,
        message="Uploaded",
    )

    return {"file_id": file_id, "filename": filename}


def run_transcription(
    file_id: str, config: TranscriptionConfig, api_key: Optional[str] = None
):
    task = task_store.get(file_id)
    if not task:
        return

    try:
        # Find the file
        files = list(UPLOAD_DIR.glob(f"{file_id}.*"))
        if not files:
            raise FileNotFoundError(f"File for ID {file_id} not found")
        file_path = files[0]

        # Determine which transcriber to use
        active_transcriber = transcriber
        if api_key:
            logger.info(f"Using custom API key for task {file_id}")
            active_transcriber = ElevenLabsTranscriber(api_key=api_key)

        if not active_transcriber:
            raise RuntimeError(
                "Transcriber not initialized (missing API Key on server and no custom key provided)"
            )

        task.status = TaskStatus.PROCESSING
        task.message = "Starting..."

        def progress_callback(percent, msg):
            task.progress = percent
            task.message = msg
            logger.info(f"Task {file_id}: {percent}% - {msg}")

        result = active_transcriber.transcribe(file_path, config, progress_callback)

        # Save result
        output_filename = f"{Path(task.filename).stem}.transcript.md"
        output_path = OUTPUT_DIR / output_filename

        # Format Custom Markdown
        md_content = f"# {Path(task.filename).stem}\n\n"
        md_content += "## Metadata\n\n"
        for k, v in result["metadata"].items():
            md_content += f"- **{k}**: {v}\n"
        md_content += "\n## Transcript\n\n"
        md_content += result["text"]
        md_content += "\n\n## Segments\n\n"
        md_content += "<details><summary>Show segments</summary>\n\n"
        for seg in result["segments"]:
            start = sec_to_hhmmss(seg["start"])
            end = sec_to_hhmmss(seg["end"])
            md_content += f"- **{start}-{end}** {seg['text']}\n"
        md_content += "\n</details>\n"

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        task.result_path = output_filename
        task.status = TaskStatus.COMPLETED
        task.progress = 100
        task.message = "Done"

    except Exception as e:
        logger.error(f"Error processing task {file_id}: {e}", exc_info=True)
        task.status = TaskStatus.ERROR
        task.message = str(e)
        task.error = str(e)


@app.post("/transcribe")
async def start_transcription(
    req: TranscribeRequest, background_tasks: BackgroundTasks
):
    if req.file_id not in task_store:
        raise HTTPException(status_code=404, detail="File ID not found")

    task = task_store[req.file_id]
    if task.status == TaskStatus.PROCESSING:
        return {"message": "Task already running"}

    # Check if we have a valid configuration (either global key or custom key)
    if not ELEVENLABS_API_KEY and not req.api_key:
        raise HTTPException(
            status_code=400,
            detail="ELEVENLABS_API_KEY not configured on server and no custom API Key provided.",
        )

    config = TranscriptionConfig(
        speed=req.speed, language=req.language, model=req.model
    )

    background_tasks.add_task(run_transcription, req.file_id, config, req.api_key)
    return {"message": "Transcription started"}


@app.get("/tasks")
async def get_tasks():
    return list(task_store.values())


@app.get("/download/{filename}")
async def download_result(filename: str):
    from urllib.parse import quote

    file_path = OUTPUT_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    # Handle UTF-8 filenames correctly
    encoded_filename = quote(filename)
    return FileResponse(
        file_path,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=utf-8''{encoded_filename}"
        },
    )


@app.delete("/tasks/{file_id}")
async def delete_task(file_id: str):
    if file_id in task_store:
        # Ideally cleanup files too
        del task_store[file_id]
    return {"message": "Deleted"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)

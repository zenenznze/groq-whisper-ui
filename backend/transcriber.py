import json
import math
import os
import random
import shutil
import subprocess
import time
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional, Callable

from groq import (
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
    DefaultHttpxClient,
    Groq,
)

# -----------------------------
# Configuration Defaults
# -----------------------------
DEFAULT_MODEL = "whisper-large-v3"
DEFAULT_LANGUAGE = "zh"
DEFAULT_SPEED = 1.5
TARGET_SR = 16000
TARGET_CH = 1
ENCODE_BITRATE = "48k"
MAX_UPLOAD_MB = 24.0
CHUNK_SEC = 600
OVERLAP_SEC = 10
RETRY_MAX = 5
RETRY_BACKOFF_BASE_SEC = 1.5
RETRY_BACKOFF_MAX_SEC = 20.0


@dataclass
class TranscriptionConfig:
    model: str = DEFAULT_MODEL
    language: str = DEFAULT_LANGUAGE
    prompt: str = "Use Simplified Chinese. The audio might be fast."
    speed: float = DEFAULT_SPEED
    chunk_sec: int = CHUNK_SEC
    overlap_sec: int = OVERLAP_SEC
    max_mb: float = MAX_UPLOAD_MB
    retries: int = RETRY_MAX


@dataclass
class ChunkSpec:
    path: Path
    offset_sec: float
    leading_overlap_sec: float


class GroqTranscriber:
    def __init__(self, api_key: str):
        self.api_key = api_key
        http_client = DefaultHttpxClient(headers={"Accept-Encoding": "identity"})
        self.client = Groq(api_key=api_key, http_client=http_client)

    def _run_cmd(self, cmd: List[str]) -> None:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError(
                "Command failed:\n"
                + " ".join(cmd)
                + "\n\nSTDOUT:\n"
                + result.stdout
                + "\n\nSTDERR:\n"
                + result.stderr
            )

    def _get_duration(self, path: Path) -> float:
        cmd = [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path),
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe failed for {path}:\n{result.stderr}")
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])

    def _preprocess_speedup(self, in_path: Path, out_dir: Path, speed: float) -> Path:
        out_path = out_dir / f"{in_path.stem}__x{speed:.2f}.mp3"
        cmd = [
            "ffmpeg", "-y",
            "-i", str(in_path),
            "-vn",
            "-filter:a", f"atempo={speed}",
            "-ar", str(TARGET_SR),
            "-ac", str(TARGET_CH),
            "-c:a", "libmp3lame",
            "-b:a", ENCODE_BITRATE,
            str(out_path),
        ]
        self._run_cmd(cmd)
        return out_path

    def _split_into_chunks(self, audio_path: Path, out_dir: Path, chunk_sec: int, overlap_sec: int) -> List[ChunkSpec]:
        dur = self._get_duration(audio_path)
        n = max(1, math.ceil(dur / chunk_sec))
        chunks: List[ChunkSpec] = []

        for i in range(n):
            nominal_start = i * chunk_sec
            start = max(0.0, nominal_start - overlap_sec)
            end = min(dur, nominal_start + chunk_sec + overlap_sec)
            length = max(0.1, end - start)
            leading_overlap = 0.0 if i == 0 else min(overlap_sec, nominal_start - start)

            out_path = out_dir / f"{audio_path.stem}__chunk{i:04d}.mp3"
            cmd = [
                "ffmpeg", "-y",
                "-ss", f"{start:.3f}",
                "-i", str(audio_path),
                "-t", f"{length:.3f}",
                "-vn",
                "-ar", str(TARGET_SR),
                "-ac", str(TARGET_CH),
                "-c:a", "libmp3lame",
                "-b:a", ENCODE_BITRATE,
                str(out_path),
            ]
            self._run_cmd(cmd)
            chunks.append(ChunkSpec(path=out_path, offset_sec=start, leading_overlap_sec=leading_overlap))
        return chunks

    def _transcribe_chunk(self, audio_path: Path, config: TranscriptionConfig) -> Dict[str, Any]:
        attempt = 0
        while True:
            attempt += 1
            try:
                with open(audio_path, "rb") as handle:
                    resp = self.client.audio.transcriptions.create(
                        file=handle,
                        model=config.model,
                        response_format="verbose_json",
                        timestamp_granularities=["segment"],
                        language=config.language,
                        prompt=config.prompt,
                        temperature=0.0,
                    )
                
                # Normalize response
                if hasattr(resp, "model_dump"):
                    return resp.model_dump()
                if isinstance(resp, dict):
                    return resp
                if hasattr(resp, "json"):
                    return json.loads(resp.json())
                return json.loads(json.dumps(resp, default=str))

            except Exception as exc:
                is_retryable = False
                if isinstance(exc, (APIConnectionError, APITimeoutError)):
                    is_retryable = True
                elif isinstance(exc, APIStatusError) and exc.status_code in {408, 429, 500, 502, 503, 504}:
                    is_retryable = True
                
                if attempt >= config.retries or not is_retryable:
                    raise
                
                # Backoff
                delay = min(RETRY_BACKOFF_MAX_SEC, RETRY_BACKOFF_BASE_SEC * (2 ** (attempt - 1)))
                jitter = delay * 0.1 * random.random()
                time.sleep(delay + jitter)

    def _assemble_segments(self, chunk_results: List[Tuple[ChunkSpec, Dict[str, Any]]]) -> Tuple[str, List[Dict[str, Any]]]:
        merged_segments: List[Dict[str, Any]] = []
        texts: List[str] = []

        for spec, data in chunk_results:
            segs = data.get("segments", []) or []
            if not segs:
                text = (data.get("text") or "").strip()
                if text:
                    texts.append(text)
                continue

            for seg in segs:
                start = float(seg.get("start", 0.0))
                end = float(seg.get("end", 0.0))

                if spec.leading_overlap_sec > 0 and end <= spec.leading_overlap_sec + 1e-6:
                    continue

                gstart = start + spec.offset_sec
                gend = end + spec.offset_sec
                text = (seg.get("text") or "").strip()
                if not text:
                    continue

                merged_segments.append({"start": gstart, "end": gend, "text": text})
                texts.append(text)

        merged_segments.sort(key=lambda x: x["start"])
        full_text = "\n".join(texts).strip()
        return full_text, merged_segments

    def transcribe(self, 
                   file_path: Path, 
                   config: TranscriptionConfig, 
                   progress_callback: Optional[Callable[[float, str], None]] = None) -> Dict[str, Any]:
        """
        Main entry point to transcribe a single file.
        Returns a dictionary with 'text', 'segments', and 'metadata'.
        """
        if progress_callback:
            progress_callback(0, "Initializing...")

        with tempfile.TemporaryDirectory(prefix="groq_transcribe_") as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            
            # 1. Speedup
            if progress_callback:
                progress_callback(10, "Preprocessing audio...")
            
            sped_path = self._preprocess_speedup(file_path, tmp_dir, config.speed)
            sped_mb = sped_path.stat().st_size / (1024 * 1024)

            # 2. Chunking
            chunks = []
            if sped_mb > config.max_mb:
                if progress_callback:
                    progress_callback(20, "Chunking large file...")
                chunks = self._split_into_chunks(sped_path, tmp_dir, config.chunk_sec, config.overlap_sec)
            else:
                chunks = [ChunkSpec(path=sped_path, offset_sec=0.0, leading_overlap_sec=0.0)]

            # 3. Transcribe chunks
            total_chunks = len(chunks)
            chunk_results: List[Tuple[ChunkSpec, Dict[str, Any]]] = []
            
            for i, chunk in enumerate(chunks):
                if progress_callback:
                    percent = 20 + (i / total_chunks) * 70  # 20% to 90%
                    progress_callback(percent, f"Transcribing chunk {i+1}/{total_chunks}...")
                
                data = self._transcribe_chunk(chunk.path, config)
                chunk_results.append((chunk, data))

            if progress_callback:
                progress_callback(90, "Assembling results...")

            # 4. Assemble
            full_text, segments = self._assemble_segments(chunk_results)

            if progress_callback:
                progress_callback(100, "Done")

            return {
                "text": full_text,
                "segments": segments,
                "metadata": {
                    "source_file": file_path.name,
                    "model": config.model,
                    "language": config.language,
                    "speedup": f"{config.speed}x",
                    "chunking": f"{len(chunks)} chunk(s)",
                    "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                }
            }

def sec_to_hhmmss(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

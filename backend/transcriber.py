import json
import math
import os
import random
import shutil
import subprocess
import time
import tempfile
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple, Optional, Callable

from elevenlabs.client import ElevenLabs
from elevenlabs.core import ApiError

# -----------------------------
# Configuration Defaults
# -----------------------------
DEFAULT_MODEL = "scribe_v2"
DEFAULT_LANGUAGE = "en"
DEFAULT_SPEED = 1.0  # Default speed should be 1.0 for high quality models usually
TARGET_SR = 16000
TARGET_CH = 1
ENCODE_BITRATE = "48k"
MAX_UPLOAD_MB = 1024.0
CHUNK_SEC = 600
OVERLAP_SEC = 10
RETRY_MAX = 5
RETRY_BACKOFF_BASE_SEC = 1.5
RETRY_BACKOFF_MAX_SEC = 20.0
REQUEST_TIMEOUT_SEC = 3600.0
REQUEST_MAX_RETRIES = 2


@dataclass
class TranscriptionConfig:
    model: str = DEFAULT_MODEL
    language: str = DEFAULT_LANGUAGE
    prompt: str = ""
    speed: float = DEFAULT_SPEED
    chunk_sec: int = CHUNK_SEC
    overlap_sec: int = OVERLAP_SEC
    max_mb: float = MAX_UPLOAD_MB
    retries: int = RETRY_MAX
    request_timeout_sec: float = REQUEST_TIMEOUT_SEC
    request_max_retries: int = REQUEST_MAX_RETRIES


@dataclass
class ChunkSpec:
    path: Path
    offset_sec: float
    leading_overlap_sec: float


class ElevenLabsTranscriber:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = ElevenLabs(api_key=api_key)

        # Default to system binaries
        self.ffmpeg_path = "ffmpeg"
        self.ffprobe_path = "ffprobe"

        # Check for system availability
        has_sys_ffmpeg = self._is_command_available("ffmpeg")
        has_sys_ffprobe = self._is_command_available("ffprobe")

        # Try to use local bin if system is missing OR explicit override is safer
        # But permission error [Errno 13] usually means the local bin is not executable
        self.bin_dir = Path(__file__).parent / "bin"
        
        # If system ffmpeg is missing, look for local
        if not has_sys_ffmpeg:
            if (self.bin_dir / "ffmpeg.exe").exists():
                self.ffmpeg_path = str(self.bin_dir / "ffmpeg.exe")
            elif (self.bin_dir / "ffmpeg").exists():
                local_ffmpeg = self.bin_dir / "ffmpeg"
                self.ffmpeg_path = str(local_ffmpeg)
                # Try to make it executable
                try:
                    os.chmod(local_ffmpeg, 0o755)
                except Exception:
                    pass

        # If system ffprobe is missing, look for local
        if not has_sys_ffprobe:
            if (self.bin_dir / "ffprobe.exe").exists():
                self.ffprobe_path = str(self.bin_dir / "ffprobe.exe")
            elif (self.bin_dir / "ffprobe").exists():
                local_ffprobe = self.bin_dir / "ffprobe"
                self.ffprobe_path = str(local_ffprobe)
                # Try to make it executable
                try:
                    os.chmod(local_ffprobe, 0o755)
                except Exception:
                    pass

    def _is_command_available(self, cmd: str) -> bool:
        return shutil.which(cmd) is not None

    def _run_cmd(self, cmd: List[str]) -> None:
        # Replace command name with full path if available
        if cmd[0] == "ffmpeg":
            cmd[0] = self.ffmpeg_path
        elif cmd[0] == "ffprobe":
            cmd[0] = self.ffprobe_path

        result = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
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
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ]
        # Manual run_cmd here to use path replacement logic inside _run_cmd?
        # No, _run_cmd is void, we need output. Let's replicate replacement logic or refactor.
        # Refactoring to avoid duplication.

        if cmd[0] == "ffprobe":
            cmd[0] = self.ffprobe_path

        result = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe failed for {path}:\n{result.stderr}")
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])

    def _preprocess_speedup(self, in_path: Path, out_dir: Path, speed: float) -> Path:
        if abs(speed - 1.0) < 0.01:
            return in_path

        out_path = out_dir / f"{in_path.stem}__x{speed:.2f}.mp3"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(in_path),
            "-vn",
            "-filter:a",
            f"atempo={speed}",
            "-ar",
            str(TARGET_SR),
            "-ac",
            str(TARGET_CH),
            "-c:a",
            "libmp3lame",
            "-b:a",
            ENCODE_BITRATE,
            str(out_path),
        ]
        self._run_cmd(cmd)
        return out_path

    def _split_into_chunks(
        self, audio_path: Path, out_dir: Path, chunk_sec: int, overlap_sec: int
    ) -> List[ChunkSpec]:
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
                "ffmpeg",
                "-y",
                "-ss",
                f"{start:.3f}",
                "-i",
                str(audio_path),
                "-t",
                f"{length:.3f}",
                "-vn",
                "-ar",
                str(TARGET_SR),
                "-ac",
                str(TARGET_CH),
                "-c:a",
                "libmp3lame",
                "-b:a",
                ENCODE_BITRATE,
                str(out_path),
            ]
            self._run_cmd(cmd)
            chunks.append(
                ChunkSpec(
                    path=out_path, offset_sec=start, leading_overlap_sec=leading_overlap
                )
            )
        return chunks

    def _transcribe_chunk(
        self, audio_path: Path, config: TranscriptionConfig
    ) -> Dict[str, Any]:
        attempt = 0
        while True:
            attempt += 1
            try:
                with open(audio_path, "rb") as handle:
                    # Determine language code (ElevenLabs uses 3-letter codes usually, but check mapping if needed)
                    # Scribe v2 auto-detects if None, or takes 'eng', 'chi' etc.
                    # Assuming config.language is compatible or we let it auto-detect if 'auto'
                    lang_code = (
                        config.language
                        if config.language and config.language != "auto"
                        else None
                    )

                    resp = self.client.speech_to_text.convert(
                        file=handle,
                        model_id=config.model,  # e.g. "scribe_v2"
                        language_code=lang_code,
                        tag_audio_events=True,
                        diarize=True,
                        request_options={
                            "timeout_in_seconds": config.request_timeout_sec,
                            "max_retries": config.request_max_retries,
                        },
                    )

                # resp is likely SpeechToTextChunkResponseModel with .text and .words
                # Map to previous structure: {'text': str, 'segments': [{'start': float, 'end': float, 'text': str}]}

                # Check attributes dynamically to be safe
                text = getattr(resp, "text", "")
                words = getattr(resp, "words", [])

                if not text and words:
                    text = "".join([w.text for w in words])

                segments = []
                for w in words:
                    # SpeechToTextWordResponseModel has start, end, text
                    segments.append(
                        {
                            "start": getattr(w, "start", 0.0) or 0.0,
                            "end": getattr(w, "end", 0.0) or 0.0,
                            "text": getattr(w, "text", ""),
                            "speaker": getattr(w, "speaker_id", None)
                            or getattr(w, "speaker", None),
                        }
                    )

                return {"text": text, "segments": segments}

            except Exception as exc:
                is_retryable = False
                # Simple retry logic for network errors
                if isinstance(exc, ApiError):
                    # Check status code if available
                    if exc.status_code in {408, 429, 500, 502, 503, 504}:
                        is_retryable = True
                else:
                    # Generic network errors
                    is_retryable = True  # Be generous with retries for network glitches

                if attempt >= config.retries or not is_retryable:
                    raise

                # Backoff
                delay = min(
                    RETRY_BACKOFF_MAX_SEC, RETRY_BACKOFF_BASE_SEC * (2 ** (attempt - 1))
                )
                jitter = delay * 0.1 * random.random()
                time.sleep(delay + jitter)

    def _transcribe_chunk_with_timeout(
        self, audio_path: Path, config: TranscriptionConfig
    ) -> Dict[str, Any]:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._transcribe_chunk, audio_path, config)
            try:
                return future.result(timeout=config.request_timeout_sec)
            except FutureTimeoutError as exc:
                raise TimeoutError(
                    f"ElevenLabs request timed out after {config.request_timeout_sec}s"
                ) from exc

    def _assemble_segments(
        self, chunk_results: List[Tuple[ChunkSpec, Dict[str, Any]]]
    ) -> Tuple[str, List[Dict[str, Any]]]:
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

                # Handle overlap filtering
                if (
                    spec.leading_overlap_sec > 0
                    and end <= spec.leading_overlap_sec + 1e-6
                ):
                    continue

                gstart = start + spec.offset_sec
                gend = end + spec.offset_sec
                text = seg.get("text") or ""
                speaker = seg.get("speaker")

                if not text:
                    continue

                if merged_segments and merged_segments[-1].get("speaker") == speaker:
                    prev_text = merged_segments[-1]["text"]
                    add_space = (
                        prev_text
                        and text
                        and prev_text[-1].isascii()
                        and prev_text[-1].isalnum()
                        and text[0].isascii()
                        and text[0].isalnum()
                    )
                    merged_segments[-1]["text"] += (" " if add_space else "") + text
                    merged_segments[-1]["end"] = max(merged_segments[-1]["end"], gend)
                else:
                    merged_segments.append(
                        {
                            "start": gstart,
                            "end": gend,
                            "text": text,
                            "speaker": speaker,
                        }
                    )

        merged_segments.sort(key=lambda x: x["start"])

        full_text_parts: List[str] = []
        last_speaker: Optional[str] = None
        for seg in merged_segments:
            seg_text = (seg.get("text") or "").strip()
            if not seg_text:
                continue
            speaker = seg.get("speaker")
            if speaker != last_speaker:
                if full_text_parts:
                    full_text_parts.append("\n\n")
                if speaker:
                    full_text_parts.append(f"{speaker}: ")
                last_speaker = speaker
            full_text_parts.append(seg_text)

        full_text = "".join(full_text_parts)

        return full_text, merged_segments

    def transcribe(
        self,
        file_path: Path,
        config: TranscriptionConfig,
        progress_callback: Optional[Callable[[float, str], None]] = None,
    ) -> Dict[str, Any]:
        """
        Main entry point to transcribe a single file.
        Returns a dictionary with 'text', 'segments', and 'metadata'.
        """
        if progress_callback:
            progress_callback(0, "Initializing...")

        with tempfile.TemporaryDirectory(
            prefix="elevenlabs_transcribe_"
        ) as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)

            # 1. Speedup (Optional, defaults to 1.0 which skips)
            if progress_callback:
                progress_callback(10, "Preprocessing audio...")

            sped_path = self._preprocess_speedup(file_path, tmp_dir, config.speed)
            sped_mb = sped_path.stat().st_size / (1024 * 1024)

            # 2. Chunking
            chunks = []
            if sped_mb > config.max_mb:
                if progress_callback:
                    progress_callback(20, "Chunking large file...")
                chunks = self._split_into_chunks(
                    sped_path, tmp_dir, config.chunk_sec, config.overlap_sec
                )
            else:
                chunks = [
                    ChunkSpec(path=sped_path, offset_sec=0.0, leading_overlap_sec=0.0)
                ]

            # 3. Transcribe chunks
            chunk_results: List[Tuple[ChunkSpec, Dict[str, Any]]] = []

            if len(chunks) == 1:
                if progress_callback:
                    progress_callback(20, "Transcribing chunk 1/1...")
                try:
                    data = self._transcribe_chunk_with_timeout(chunks[0].path, config)
                    chunk_results.append((chunks[0], data))
                except TimeoutError:
                    if progress_callback:
                        progress_callback(
                            20, "Timeout on full audio, falling back to chunking..."
                        )
                    chunks = self._split_into_chunks(
                        sped_path, tmp_dir, config.chunk_sec, config.overlap_sec
                    )
                    total_chunks = len(chunks)
                    for i, chunk in enumerate(chunks):
                        if progress_callback:
                            percent = 20 + (i / total_chunks) * 70  # 20% to 90%
                            progress_callback(
                                percent,
                                f"Transcribing chunk {i + 1}/{total_chunks}...",
                            )
                        data = self._transcribe_chunk_with_timeout(chunk.path, config)
                        chunk_results.append((chunk, data))
            else:
                total_chunks = len(chunks)
                for i, chunk in enumerate(chunks):
                    if progress_callback:
                        percent = 20 + (i / total_chunks) * 70  # 20% to 90%
                        progress_callback(
                            percent, f"Transcribing chunk {i + 1}/{total_chunks}..."
                        )

                    data = self._transcribe_chunk_with_timeout(chunk.path, config)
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
                },
            }


def sec_to_hhmmss(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"

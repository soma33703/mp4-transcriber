import os
import secrets
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

app = Flask(__name__)
MAX_BYTES = 200 * 1024**2
MAX_SECONDS = 30 * 60
RATE = 16000
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES + 64 * 1024
lock = threading.Lock()
slot = threading.BoundedSemaphore(1)
jobs = {}
model = None


class MediaError(Exception):
    pass


def update(key, **values):
    with lock:
        jobs[key].update(values)


def expire(key):
    with lock:
        jobs.pop(key, None)


def transcribe(key, path, language):
    global model
    try:
        update(key, message="動画から音声を取り出しています")
        # Force the MP4 demuxer and decode only the first audio track.
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-protocol_whitelist", "file,pipe",
             "-f", "mov", "-i", str(path), "-map", "0:a:0", "-vn",
             "-t", str(MAX_SECONDS + 1), "-ac", "1", "-ar", str(RATE),
             "-f", "s16le", "pipe:1"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=300,
        )
        if result.returncode or not result.stdout:
            raise MediaError("音声を読み取れませんでした。音声トラックのあるMP4を選んでください。")
        samples = np.frombuffer(result.stdout, dtype="<i2")
        if samples.size > RATE * MAX_SECONDS:
            raise MediaError("音声が30分を超えています。動画を分割してお試しください。")
        audio = samples.astype(np.float32) / 32768.0
        path.unlink()
        if model is None:
            update(key, message="音声認識モデルを準備しています")
            model = WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu",
                                 compute_type="int8", cpu_threads=min(4, os.cpu_count() or 1))
        update(key, message="音声を文字起こししています")
        segments, info = model.transcribe(audio, language=language, vad_filter=True)
        rows = []
        for segment in segments:
            if segment.text.strip():
                rows.append(dict(start=segment.start, end=segment.end, text=segment.text.strip()))
            update(key, progress=min(99, round(100 * segment.end / info.duration)))
        update(key, state="done", progress=100, segments=rows, duration=info.duration)
    except MediaError as exc:
        update(key, state="error", message=str(exc))
    except Exception:
        app.logger.exception("Transcription failed")
        update(key, state="error", message="処理に失敗しました。時間をおいてもう一度お試しください。")
    finally:
        path.unlink(missing_ok=True)
        slot.release()
        timer = threading.Timer(3600, expire, args=(key,))
        timer.daemon = True
        timer.start()


@app.get("/")
def home():
    return render_template("index.html")


@app.errorhandler(RequestEntityTooLarge)
def too_large(_error):
    return jsonify(error="200 MiB以下のMP4を選んでください。"), 413


@app.post("/api/jobs")
def create_job():
    if not slot.acquire(blocking=False):
        return jsonify(error="別の動画を処理中です。完了後にもう一度お試しください。"), 429
    path = None
    started = False
    try:
        upload = request.files.get("file")
        language = request.form.get("language", "ja")
        if not upload or not upload.filename.lower().endswith(".mp4"):
            return jsonify(error="MP4ファイルを選んでください。"), 400
        if language not in {"auto", "ja", "en"}:
            return jsonify(error="音声の言語を選び直してください。"), 400
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as dest:
            path = Path(dest.name)
            shutil.copyfileobj(upload.stream, dest)
        if path.stat().st_size > MAX_BYTES:
            return too_large(None)
        key = secrets.token_urlsafe(24)
        with lock:
            jobs[key] = dict(state="running", message="処理を開始しています", progress=0)
        thread = threading.Thread(target=transcribe, args=(key, path, None if language == "auto" else language), daemon=True)
        thread.start()
        started = True
        return jsonify(id=key), 202
    finally:
        if not started:
            if path:
                path.unlink(missing_ok=True)
            slot.release()


@app.get("/api/jobs/<key>")
def job_status(key):
    with lock:
        job = jobs.get(key)
        if job is None:
            return jsonify(error="結果の保存期限が切れました。もう一度動画を選んでください。"), 404
        response = jsonify(job)
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "3000")), threaded=True)

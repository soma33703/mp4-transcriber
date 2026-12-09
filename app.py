import os
import secrets
import shutil
import tempfile
import threading
from pathlib import Path

from recognition import MAX_BYTES, MediaError, recognize
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_BYTES + 64 * 1024
lock = threading.Lock()
slot = threading.BoundedSemaphore(1)
jobs = {}


def update(key, **values):
    with lock:
        jobs[key].update(values)


def expire(key):
    with lock:
        jobs.pop(key, None)


def transcribe(key, path, language):
    def notify(message, progress):
        update(key, message=message, progress=progress)

    try:
        rows, duration = recognize(path, language, notify)
        update(key, state="done", progress=100, segments=rows, duration=duration)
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
    return jsonify(error="200 MiB以下のMP3を選んでください。"), 413


@app.post("/api/jobs")
def create_job():
    if not slot.acquire(blocking=False):
        return jsonify(error="別の音声を処理中です。完了後にもう一度お試しください。"), 429
    path = None
    started = False
    try:
        upload = request.files.get("file")
        language = request.form.get("language", "ja")
        if not upload or not upload.filename.lower().endswith(".mp3"):
            return jsonify(error="MP3ファイルを選んでください。"), 400
        if language not in {"auto", "ja", "en"}:
            return jsonify(error="音声の言語を選び直してください。"), 400
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as dest:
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
            return jsonify(error="結果の保存期限が切れました。もう一度音声を選んでください。"), 404
        response = jsonify(job)
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "3000")), threaded=True)

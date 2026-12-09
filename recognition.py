"""Shared MP3 recognition for the Windows and web interfaces."""
import os
from functools import lru_cache

import av
import numpy as np
from faster_whisper import WhisperModel

MAX_BYTES = 200 * 1024**2
MAX_SECONDS = 30 * 60
RATE = 16000


class MediaError(ValueError):
    pass


def decode_mp3(path):
    if path.suffix.lower() != ".mp3" or not 0 < path.stat().st_size <= MAX_BYTES:
        raise MediaError("200 MiB以下のMP3ファイルを選んでください。")
    chunks = []
    samples = 0
    try:
        with path.open("rb") as stream, av.open(stream, format="mp3") as media:
            resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
            def append(frames):
                nonlocal samples
                for frame in frames:
                    samples += frame.samples
                    if samples > MAX_SECONDS * RATE:
                        raise MediaError("音声が30分を超えています。分割してお試しください。")
                    chunks.append(frame.to_ndarray().ravel())
            for frame in media.decode(audio=0):
                append(resampler.resample(frame))
            append(resampler.resample(None))
    except (av.FFmpegError, IndexError) as exc:
        raise MediaError("音声を読み取れませんでした。再生できるMP3を選んでください。") from exc
    if not samples:
        raise MediaError("音声データがありません。")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


@lru_cache(maxsize=1)
def get_model():
    return WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu",
                        compute_type="int8", cpu_threads=min(4, os.cpu_count() or 1))


def recognize(path, language, notify):
    notify("音声を読み込んでいます", 0)
    audio = decode_mp3(path)
    notify("モデルを準備しています（初回は約500 MBをダウンロード）", 0)
    model = get_model()
    notify("文字起こし中です", 0)
    segments, info = model.transcribe(audio, language=language, vad_filter=True)
    rows = []
    for segment in segments:
        if segment.text.strip():
            rows.append(dict(start=segment.start, end=segment.end, text=segment.text.strip()))
        notify("文字起こし中です", min(99, round(100 * segment.end / info.duration)))
    return rows, info.duration

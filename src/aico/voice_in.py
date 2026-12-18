# -*- coding: utf-8 -*-
"""Овозли бошқарув: Telegram овозли хабарини ЛОКАЛ (бепул, интернетсиз) матнга айлантиради.
Пулли хизмат ва API калит КЕРАК ЭМАС. Усуллар (биринчи ишлаганини олади):
  1) faster-whisper (pip install faster-whisper) — тавсия;  2) `whisper` CLI (openai-whisper).
Ўрнатилмаган бўлса None қайтаради — бот эгага «овоз хизмати ўрнатилмаган» деб ёзади (ҳеч нарса бажарилмайди)."""
import os
import shutil
import subprocess
import tempfile


def available():
    try:
        import faster_whisper  # noqa: F401
        return "faster-whisper"
    except Exception:
        pass
    return "whisper-cli" if shutil.which("whisper") else None


def _decode(path):
    """FFmpeg орқали 16 кГц моно float32 массив (PyAV версиясига боғлиқ эмас)."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, timeout=300)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("ffmpeg декод қила олмади")
    return np.frombuffer(r.stdout, dtype=np.float32)


def transcribe(path, lang="uz", model=None):
    """Қайтаради: матн (str) ёки None (хизмат йўқ/ишламади). Матн ҳеч қачон автоматик ижро этилмайди: ботда ҳам оддий топшириқ каби."""
    kind = available()
    if not kind or not os.path.exists(path):
        return None
    try:
        if kind == "faster-whisper":
            from faster_whisper import WhisperModel
            m = WhisperModel(model or os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
            segs, _ = m.transcribe(_decode(path), language=lang)
            return " ".join(s.text.strip() for s in segs).strip() or None
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["whisper", path, "--language", lang, "--model", model or "small", "--output_format", "txt", "--output_dir", td],
                           capture_output=True, timeout=600, check=True)
            f = os.path.join(td, os.path.splitext(os.path.basename(path))[0] + ".txt")
            return open(f, encoding="utf-8").read().strip() or None
    except Exception:
        return None

# -*- coding: utf-8 -*-
"""Moonlight AI Creator: диктор овози.

ElevenLabs'га БУ ФАЙЛ УЛАНМАЙДИ ва API чақирмайди. Фақат:
  - estimate(): овоз учун белги ҳисоби (чақирувсиз)
  - local_test(): бепул локал TTS (Windows SAPI) билан синхрон тест. Ўзбек овози ЙЎҚ:
    рус овози + ҳарфларни яқинлаштириш (ў→у, қ→к, ғ→г, ҳ→х). Сифати паст, фақат синхронлаш синови учун.
  - build_track(): ҳар жумла овозини (локал ёки кейин ElevenLabs'дан келган файл) вақтга қўйиб, битта WAV
    ва cues.json (субтитр вақтлари) ясайди. Овоз манбаи алмашса, синхрон ўзгармайди.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "creator", "_cache", "voice")
TR = str.maketrans({"ў": "у", "Ў": "У", "қ": "к", "Қ": "К", "ғ": "г", "Ғ": "Г", "ҳ": "х", "Ҳ": "Х"})


def run(a):
    r = subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(" ".join(a)[:150] + "\n" + r.stderr[-400:])
    return r.stdout


def dur(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]).strip())


def estimate(script_path):
    d = json.load(open(script_path, encoding="utf-8"))
    chars = sum(len(s["text"]) for s in d["segments"])
    return {"belgi": chars, "elevenlabs_qoldiq_2026-12-17": 30021 - 11802,
            "foiz": round(100.0 * chars / (30021 - 11802), 2),
            "izoh": "Одатда 1 белги = 1 овоз кредити (Flash моделида ярми). Аниқ нарх ЧАҚИРИЛМАЙ ҳисобланди."}


def local_tts(text, wav, voice="Microsoft Irina Desktop", rate=0):
    os.makedirs(TMP, exist_ok=True)
    txt = os.path.join(TMP, "seg.txt")
    open(txt, "w", encoding="utf-8").write(text.translate(TR))
    ps = ("Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$s.SelectVoice('%s');$s.Rate=%d;$s.SetOutputToWaveFile('%s');"
          "$t=Get-Content -Raw -Encoding UTF8 '%s';$s.Speak($t);$s.Dispose()" % (voice, rate, wav, txt))
    run(["powershell", "-NoProfile", "-Command", ps])


def build_track(script_path, out_wav, out_cues, source="local", total=10.0):
    d = json.load(open(script_path, encoding="utf-8"))
    os.makedirs(TMP, exist_ok=True)
    parts, cues = [], []
    for i, s in enumerate(d["segments"]):
        raw = os.path.join(TMP, "seg%d_raw.wav" % i)
        if source == "local":
            local_tts(s["text"], raw)
        else:                                   # ElevenLabs'дан келган тайёр файл: creator/voice/eleven/segN.mp3|wav
            cand = [os.path.join(ROOT, "creator", "voice", "eleven", "seg%d.%s" % (i, e)) for e in ("mp3", "wav")]
            raw = next(c for c in cand if os.path.exists(c))
        window = s["end"] - s["start"]
        d0 = dur(raw)
        tempo = min(1.6, max(1.0, d0 / window))
        fit = os.path.join(TMP, "seg%d_fit.wav" % i)
        run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", "atempo=%.3f,aresample=44100" % tempo, "-ac", "1", fit])
        dd = dur(fit)
        parts.append((fit, s["start"]))
        cues.append({"text": s["text"], "start": s["start"], "end": round(min(s["start"] + dd, s["end"] + 0.3), 2),
                     "tempo": round(tempo, 2), "audio_seconds": round(dd, 2), "window": round(window, 2)})
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for p, _ in parts:
        cmd += ["-i", p]
    flt = ["[%d:a]adelay=%d|%d[a%d]" % (k, int(st * 1000), int(st * 1000), k) for k, (_, st) in enumerate(parts)]
    flt.append("%samix=inputs=%d:normalize=0,volume=1.6,apad,atrim=0:%s[o]" % ("".join("[a%d]" % k for k in range(len(parts))), len(parts), total))
    cmd += ["-filter_complex", ";".join(flt), "-map", "[o]", "-ar", "44100", "-ac", "2", out_wav]
    run(cmd)
    json.dump({"source": source, "cues": cues}, open(out_cues, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return cues


if __name__ == "__main__":
    sp = os.path.join(ROOT, "creator", "voice", "script_ep1.json")
    if sys.argv[1:] == ["estimate"]:
        print(json.dumps(estimate(sp), ensure_ascii=False, indent=2))
    else:
        out = os.path.join(ROOT, "creator", "remotion", "public")
        os.makedirs(out, exist_ok=True)
        c = build_track(sp, os.path.join(out, "voice_local.wav"), os.path.join(out, "voice_cues.json"))
        print(json.dumps(c, ensure_ascii=False, indent=2))

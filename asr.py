"""Local, single-user inference service for 16 kHz mono PCM from Even Hub."""
import json
import os
import time
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import torch
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

MODEL = os.environ.get("QR_MODEL", "LyngualLabs/yecs-asr-mms-plain")
REVISION = "5a02ef99717f0a539a0de51c2480e6eca06b845f"
processor = Wav2Vec2Processor.from_pretrained(MODEL, revision=REVISION)
processor.tokenizer.set_target_lang("yor")
model = Wav2Vec2ForCTC.from_pretrained(MODEL, revision=REVISION).eval()
# Opt-in diagnostics: QR_SAVE_AUDIO=<folder> keeps each take as a WAV plus its
# transcript in takes.jsonl. Off by default; audio otherwise stays in memory only.
SAVE_DIR = os.environ.get("QR_SAVE_AUDIO")


def save_take(pcm, text):
    folder = Path(SAVE_DIR).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    name = time.strftime("take-%Y%m%d-%H%M%S") + ".wav"
    with wave.open(str(folder / name), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(pcm)
    samples = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
    stats = {"seconds": round(len(samples) / 16000, 2),
             "peak": round(float(np.abs(samples).max()), 3),
             "rms": round(float(np.sqrt(np.mean(samples ** 2))), 4)}
    with open(folder / "takes.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({"file": name, "text": text, **stats}, ensure_ascii=False) + "\n")


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/api/transcribe":
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.send_error(400)
        if not 1600 <= size <= 16 * 32000 or size % 2:
            return self.send_error(400, "Expected a short mono PCM16 recording")
        pcm = self.rfile.read(size)
        audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
        try:
            inputs = processor(audio, sampling_rate=16000, return_tensors="pt")
            with torch.inference_mode():
                tokens = model(inputs.input_values).logits.argmax(dim=-1)
            text = processor.batch_decode(tokens)[0].strip()
        except Exception:
            return self.send_error(500, "Inference failed")
        if SAVE_DIR:
            try:
                save_take(pcm, text)
            except OSError as e:
                print("Could not save take:", e, flush=True)
        body = json.dumps({"text": text}, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    if SAVE_DIR:
        print("Saving takes to", Path(SAVE_DIR).expanduser().resolve(), flush=True)
    print("Speech service ready on 127.0.0.1:8765", flush=True)
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()

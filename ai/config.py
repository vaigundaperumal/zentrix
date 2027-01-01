"""Local-only Phase 1 runtime limits."""
from pathlib import Path
from threading import BoundedSemaphore

ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "qwen2.5:1.5b"
HOST = "http://127.0.0.1:11434"
GENERATION = BoundedSemaphore(1)
OPTIONS = dict(num_ctx=2048, num_predict=192, num_thread=3, temperature=0, seed=42)

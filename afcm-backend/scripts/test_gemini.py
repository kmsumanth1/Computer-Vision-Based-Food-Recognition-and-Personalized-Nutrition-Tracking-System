"""Calls Gemini on its own, without the web app, to show which model is used and how long it takes.

Run from the afcm-backend folder:
    python -m scripts.test_gemini
"""
import os
import time

from app.services import rag


def main():
    print("Provider:", rag.LLM_PROVIDER)
    print("GEMINI_MODEL from .env:", os.getenv("GEMINI_MODEL") or "(not set, will auto-detect)")
    print("Key loaded:", bool(os.getenv("GEMINI_API_KEY")))

    t = time.time()
    try:
        model = rag._gemini_model()
        print(f"Model: {model}  (looked up in {time.time() - t:.1f}s)")
    except Exception as e:
        print("Model lookup FAILED after", f"{time.time() - t:.1f}s:", repr(e))
        return

    t = time.time()
    try:
        reply = rag.generate([], "Reply with exactly five words about healthy eating.")
        print(f"Reply in {time.time() - t:.1f}s: {reply}")
    except Exception as e:
        print("Generation FAILED after", f"{time.time() - t:.1f}s:", repr(e))


if __name__ == "__main__":
    main()
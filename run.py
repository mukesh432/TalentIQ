"""Unified development launcher for FastAPI Backend and Streamlit Frontend."""

import os
import signal
import subprocess
import sys
import time
from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    backend_host = os.getenv("BACKEND_HOST", "127.0.0.1")
    backend_port = os.getenv("BACKEND_PORT", "8000")
    frontend_port = os.getenv("FRONTEND_PORT", "8501")

    backend_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.main:app",
        "--host",
        backend_host,
        "--port",
        backend_port,
        "--reload",
    ]
    frontend_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "frontend/app.py",
        "--server.port",
        frontend_port,
        "--server.headless",
        "true",
    ]

    print(f"Starting FastAPI Backend at http://{backend_host}:{backend_port} ...")
    backend_proc = subprocess.Popen(backend_cmd)
    time.sleep(2)

    print(f"Starting Streamlit Frontend at http://localhost:{frontend_port} ...")
    frontend_proc = subprocess.Popen(frontend_cmd)

    try:
        while True:
            if backend_proc.poll() is not None:
                print("Backend process exited. Shutting down frontend...")
                break
            if frontend_proc.poll() is not None:
                print("Frontend process exited. Shutting down backend...")
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down AI Interview Preparation Platform...")
    finally:
        for proc in (frontend_proc, backend_proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    main()

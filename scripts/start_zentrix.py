"""Start Zentrix locally on the existing Windows installation."""
import http.client
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import webbrowser

URL = "http://127.0.0.1:8768/"


def ready():
    conn = http.client.HTTPConnection("127.0.0.1", 8768, timeout=2)
    try:
        conn.request("GET", "/")
        response = conn.getresponse()
        return response.status == 200 and b"Zentrix" in response.read(4096)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def open_when_ready():
    for _ in range(60):
        if ready():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parents[1])
    try:
        subprocess.run(["docker", "compose", "start", "postgres", "redis"],
                       timeout=45, check=True)
    except (OSError, subprocess.SubprocessError):
        print("For saved strategies and combinations, open Docker Desktop and run "
              "docker compose start postgres redis. Continuing with the local website.")
    print(URL, flush=True)
    if ready():
        print("Zentrix is already running. Reusing the existing server.")
        webbrowser.open(URL)
    else:
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", 8768)) == 0:
                sys.exit("Port 8768 is busy. Check the running server before starting again.")
        sys.path.insert(0, os.getcwd())
        import uvicorn
        threading.Thread(target=open_when_ready, daemon=True).start()
        uvicorn.run("services.backend.backtest:app", host="127.0.0.1", port=8768)

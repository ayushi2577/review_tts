"""Starts the rating app and a temporary public link. Uses only Python's standard library."""
import json
import os
import platform
import re
import secrets
import socket
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
ENV = ROOT / ".env_app"
TOOLS = ROOT / ".tools"
WINDOWS = os.name == "nt"
DOWNLOADS = "https://github.com/cloudflare/cloudflared/releases/latest/download/"


def install():
    python = ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
    wanted = (APP / "requirements.txt").read_text()
    done = ENV / "installed.txt"
    if python.exists() and done.exists() and done.read_text() == wanted:
        return python
    print("First start: installing what the app needs. This can take a few minutes...")
    venv.create(ENV, with_pip=True, clear=True)
    subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                    "-r", str(APP / "requirements.txt")], check=True)
    done.write_text(wanted)
    return python


def link_tool():
    arm = platform.machine().lower() in ("arm64", "aarch64")
    name = {
        "Windows": "cloudflared-windows-amd64.exe",
        "Darwin": f"cloudflared-darwin-{'arm64' if arm else 'amd64'}.tgz",
        "Linux": f"cloudflared-linux-{'arm64' if arm else 'amd64'}",
    }[platform.system()]
    tool = TOOLS / ("cloudflared.exe" if WINDOWS else "cloudflared")
    if tool.exists():
        return tool
    print("Downloading Cloudflare's free link tool (cloudflared)...")
    TOOLS.mkdir(exist_ok=True)
    temp = TOOLS / "download.tmp"
    urllib.request.urlretrieve(DOWNLOADS + name, temp)
    if name.endswith(".tgz"):
        with tarfile.open(temp) as tar:
            tool.write_bytes(tar.extractfile("cloudflared").read())
        temp.unlink()
    else:
        temp.replace(tool)
    tool.chmod(0o755)
    return tool


def codes():
    """The codes stay the same between starts."""
    file = ROOT / "results" / "codes.json"
    if file.exists():
        return json.loads(file.read_text())
    file.parent.mkdir(exist_ok=True)
    new = {"access": "voice-" + secrets.token_hex(3), "results": secrets.token_hex(12)}
    file.write_text(json.dumps(new))
    return new


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_until_up(port, app):
    for _ in range(120):
        if app.poll() is not None:
            break
        try:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                f"http://127.0.0.1:{port}/_stcore/health", timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("the app did not start")


def public_link(port):
    """Returns (process, address). The address changes on every start."""
    # An empty config stops cloudflared from picking up another tunnel set up on this computer.
    tool = link_tool()
    config = TOOLS / "empty.yml"
    config.write_text("")
    process = subprocess.Popen(
        [str(tool), "tunnel", "--config", str(config), "--no-autoupdate",
         "--url", f"http://127.0.0.1:{port}"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    found, ready = [], threading.Event()

    def read():
        with open(ROOT / "results" / "link_log.txt", "w", encoding="utf-8") as log:
            for line in process.stdout:
                log.write(line)
                log.flush()
                match = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
                if match and not found:
                    found.append(match[0])
                    ready.set()
        ready.set()

    threading.Thread(target=read, daemon=True).start()
    ready.wait(60)
    return process, found[0] if found else None


def main():
    if sys.version_info < (3, 11):
        sys.exit(f"This needs Python 3.11 or newer, you have {platform.python_version()}. "
                 "Install it from https://www.python.org/downloads/ and start again.")
    python = install()
    code, port, running = codes(), free_port(), []
    try:
        app = subprocess.Popen(
            [str(python), "-m", "streamlit", "run", "app.py", "--server.headless", "true",
             "--server.address", "127.0.0.1", "--server.port", str(port)],
            cwd=APP, stdout=subprocess.DEVNULL,
            env={**os.environ, "TTS_ACCESS_CODE": code["access"], "TTS_RESULTS_CODE": code["results"]})
        running.append(app)
        wait_until_up(port, app)
        results = f"http://127.0.0.1:{port}/?results={code['results']}"
        address = None
        try:
            tunnel, address = public_link(port)
            running.append(tunnel)
        except OSError as e:
            print("Could not download or start the link tool:", e)
        print("\n" + "=" * 70)
        if address:
            link = f"{address}/?code={code['access']}"
            (ROOT / "WHATSAPP_LINK.txt").write_text(link + "\n")
            print("SEND THIS LINK ON WHATSAPP:\n\n  " + link)
            print("\nIt can take a minute before it opens.")
        else:
            print("No public link could be made. See results/link_log.txt.")
            print(f"On this laptop only, the app is at:\n\n  http://127.0.0.1:{port}/?code={code['access']}")
        print("\nYOUR RESULTS PAGE (only for you, it shows the model names):\n\n  " + results)
        print("\nKeep this window open and the laptop awake while people rate.")
        print("Closing it stops the link. To stop, press Ctrl+C.")
        print("=" * 70 + "\n", flush=True)
        webbrowser.open(results)
        while all(p.poll() is None for p in running):
            time.sleep(1)
        print("The app or the link stopped. Start again and send the new link. All scores are kept.")
    except KeyboardInterrupt:
        print("\nStopped. All scores are kept in the results folder.")
    finally:
        for p in running:
            if p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()

import json
import subprocess
import time
from pathlib import Path

WAIT = 10           # seconds the secrets container gets to make its certificate, the first time it starts
SYSTEM = "/etc/ssl/certs/ca-certificates.crt"      # what programs trust. compose.yaml names it too
ADDED = "/usr/local/share/ca-certificates/novum-secrets.crt"
FIREFOX, CHROMIUM = "/etc/firefox/policies/policies.json", "/etc/chromium/policies/managed/novum.json"       # browsers have a list of their own


def trust(certificate: Path) -> None:
    """Make programs and browsers trust the secrets container, also browsers that are installed later. Raises OSError if that does not work."""
    end = time.monotonic() + WAIT
    while not certificate.is_file() and time.monotonic() < end:
        time.sleep(0.2)
    text = certificate.read_text()
    _write(FIREFOX, json.dumps({"policies": {"Certificates": {"Install": [str(certificate)]}}}))
    _write(CHROMIUM, json.dumps({"CACertificates": ["".join(line for line in text.splitlines() if "-----" not in line)]}))
    system = Path(SYSTEM)
    if system.is_file() and text in system.read_text():      # as after every start but the first of a new container
        return
    _write(ADDED, text)
    done = subprocess.run(["update-ca-certificates"], capture_output=True, text=True, errors="replace", check=False)
    if done.returncode:
        raise OSError(f"update-ca-certificates failed: {done.stderr.strip()}")


def _write(file: str, text: str) -> None:
    Path(file).parent.mkdir(parents=True, exist_ok=True)
    Path(file).write_text(text)

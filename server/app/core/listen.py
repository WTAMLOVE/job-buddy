import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


def listen_settings(service: str) -> tuple[str, int]:
    prefix = "BACKEND" if service == "server" else "FRONTEND"
    default_port = 18765 if service == "server" else 5173
    values = dotenv_values(ROOT / service / ".env", interpolate=False)
    host = os.environ.get(f"{prefix}_HOST", values.get(f"{prefix}_HOST", "0.0.0.0"))
    port = int(os.environ.get(f"{prefix}_PORT", values.get(f"{prefix}_PORT", default_port)))
    if not host or not 1 <= port <= 65535:
        raise ValueError(f"请检查 {prefix}_HOST 和 {prefix}_PORT")
    return host, port


def service_url(service: str, *, probe: bool = True) -> str:
    host, port = listen_settings(service)
    if probe and host == "0.0.0.0":
        host = "127.0.0.1"
    elif probe and host == "::":
        host = "::1"
    if ":" in host:
        host = f"[{host}]"
    return f"http://{host}:{port}"

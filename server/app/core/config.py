import shutil
import tomllib
from pathlib import Path

from ..services.providers import PROVIDERS

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
PROFILES = DATA / "profiles"


def load_config():
    first_run = not PROFILES.exists()
    PROFILES.mkdir(parents=True, exist_ok=True)
    targets = [DATA / "config.toml", DATA / "rules.md", DATA / "prompt.md"]
    if first_run:
        targets.append(PROFILES / "default.md")
    for target in targets:
        if not target.exists():
            shutil.copyfile(ROOT / "examples" / target.name, target)
    config = tomllib.loads((DATA / "config.toml").read_text(encoding="utf-8-sig"))
    if config["provider"] not in PROVIDERS or not 1 <= config["timeout_seconds"] <= 300:
        raise ValueError("检查 provider 和 timeout_seconds")
    return config

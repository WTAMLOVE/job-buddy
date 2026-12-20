from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException

from ..core.config import PROFILES
from ..schemas.profile import ProfileInput


def profiles():
    return {p.stem: p for p in PROFILES.glob("*.md") if p.is_file() and not p.is_symlink()}


def read_profile(name: str):
    path = profiles().get(name)
    if path is None:
        raise HTTPException(404, "简历不存在，请刷新列表")
    raw = path.read_bytes()
    return {"name": name, "content": raw.decode("utf-8-sig"), "revision": sha256(raw).hexdigest()}


def check_revision(name: str, revision: str):
    if read_profile(name)["revision"] != revision:
        raise HTTPException(409, "简历已在其他位置修改，请保留草稿并刷新页面")
    return PROFILES / f"{name}.md"


def save_profile(profile: ProfileInput, original: Path | None = None):
    target = PROFILES / f"{profile.name}.md"
    # 在同一目录写完临时文件后再发布，避免生成任务读到半份简历。
    temp = NamedTemporaryFile(dir=PROFILES, delete=False)
    path = Path(temp.name)
    try:
        with temp:
            temp.write(profile.content.encode("utf-8"))
        if original == target:
            path.replace(target)
        else:
            try:
                target.hardlink_to(path)
            except FileExistsError:
                raise HTTPException(409, "已有同名简历，请更换名称")
            if original:
                try:
                    original.unlink()
                except OSError:
                    target.unlink()
                    raise
    finally:
        path.unlink(missing_ok=True)
    return read_profile(profile.name)

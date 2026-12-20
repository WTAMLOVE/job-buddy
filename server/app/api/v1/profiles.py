from fastapi import APIRouter

from ...schemas.profile import ProfileInput, ProfileUpdate
from ...services.profiles import check_revision, profiles, read_profile, save_profile

router = APIRouter(prefix="/profiles", tags=["简历"])


@router.get("")
async def list_profiles():
    return sorted(profiles())


@router.get("/{name}")
async def get_profile(name: str):
    return read_profile(name)


@router.post("", status_code=201)
async def create_profile(profile: ProfileInput):
    return save_profile(profile)


@router.put("/{name}")
async def update_profile(name: str, profile: ProfileUpdate):
    return save_profile(profile, check_revision(name, profile.revision))


@router.delete("/{name}", status_code=204)
async def delete_profile(name: str, revision: str):
    check_revision(name, revision).unlink()

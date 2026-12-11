from fastapi import APIRouter

from ..models.doctor import DoctorProfile
from ..services.doctor_service import get_local_doctor

router = APIRouter(prefix="/api/doctors", tags=["doctors"])


@router.get("/me", response_model=DoctorProfile)
def get_doctor_profile() -> DoctorProfile:
    return get_local_doctor()

from ..config import DOCTOR_CLINIC, DOCTOR_ID, DOCTOR_NAME, DOCTOR_SPECIALTY
from ..models.doctor import DoctorProfile


def get_local_doctor() -> DoctorProfile:
    return DoctorProfile(
        doctor_id=DOCTOR_ID,
        name=DOCTOR_NAME,
        specialty=DOCTOR_SPECIALTY,
        clinic=DOCTOR_CLINIC,
    )

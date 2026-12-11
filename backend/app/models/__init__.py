from .consultation import (
    ApprovalUpdate,
    ConsultationCreate,
    ConsultationRecord,
    DoctorApproval,
    DoctorRecommendations,
)
from .doctor import DoctorProfile
from .patient import PatientCreate, PatientRecord

__all__ = [
    "ConsultationCreate",
    "ConsultationRecord",
    "ApprovalUpdate",
    "DoctorApproval",
    "DoctorRecommendations",
    "DoctorProfile",
    "PatientCreate",
    "PatientRecord",
]

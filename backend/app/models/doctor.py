from pydantic import BaseModel, ConfigDict


class DoctorProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_id: str
    name: str
    specialty: str = ""
    clinic: str = ""

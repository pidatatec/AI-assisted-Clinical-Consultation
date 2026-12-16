"""Private per-doctor signature image storage and the clearly marked test asset."""
import hashlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config import DATA_ROOT

SIGNATURES_ROOT = DATA_ROOT / "doctor-signatures"
TEST_SIGNATURE_PATH = Path(__file__).resolve().parents[1] / "assets" / "test_signature.png"


def signature_path(doctor_id: str) -> Path:
    # IDs never become path components; stored file names are deterministic but opaque.
    key = hashlib.sha256(doctor_id.encode("utf-8")).hexdigest()
    return SIGNATURES_ROOT / f"{key}.png"


def create_test_signature(path: Path = TEST_SIGNATURE_PATH) -> Path:
    """Create the reusable test image; it is visibly not a real doctor's signature."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA", (760, 220), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    draw.text((18, 16), "TEST SIGNATURE", fill=(180, 35, 35, 255), font=font)
    draw.arc((130, 45, 560, 190), 195, 345, fill=(22, 54, 110, 255), width=5)
    draw.line((100, 180, 640, 180), fill=(120, 120, 120, 180), width=2)
    image.save(path, format="PNG", optimize=True)
    return path


def ensure_test_signature() -> Path:
    if not TEST_SIGNATURE_PATH.is_file():
        create_test_signature()
    return TEST_SIGNATURE_PATH

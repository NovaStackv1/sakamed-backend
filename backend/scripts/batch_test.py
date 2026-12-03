"""Run every image in test_images/ through the real prescription pipeline."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.medicine_matcher import match_medicine
from services.prescription_reader import prepare_image, read_prescription

TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
folder = Path(__file__).resolve().parent.parent / "test_images"

for path in sorted(folder.iterdir()):
    if path.suffix.lower() not in TYPES:
        continue
    print(f"\n=== {path.name} ===")
    try:
        jpeg, media_type = prepare_image(path.read_bytes(), TYPES[path.suffix.lower()])
        extracted = read_prescription(jpeg, media_type)
    except Exception as exc:
        print("FAILED:", exc)
        continue
    if not extracted.items:
        print("(nothing read)")
    for item in extracted.items:
        match = match_medicine(f"{item.name} {item.strength or ''}")
        found = f"{match.medicine.display_name} ({match.confidence:.2f})" if match else "NO MATCH"
        print(f"  read: {item.raw_text!r:30} -> {found}")

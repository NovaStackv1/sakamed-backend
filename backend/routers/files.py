"""Private file upload and HMAC-signed download endpoints."""

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core.config import settings
from core.security import CurrentUser, require_role
from services.storage import (
    create_signed_url,
    media_type_for_path,
    save_prescription_image,
    verify_signed_url,
)

router = APIRouter(prefix="/files", tags=["files"])


class PrescriptionUploadResponse(BaseModel):
    path: str
    url: str


@router.post("/prescriptions", response_model=PrescriptionUploadResponse, status_code=201)
def upload_prescription(
    image: UploadFile = File(...),
    user: CurrentUser = Depends(require_role("patient")),
) -> PrescriptionUploadResponse:
    """Upload a prescription image to private storage and return its path + signed URL."""
    raw = image.file.read(settings.max_upload_bytes + 1)
    rel_path = save_prescription_image(user_id=user.id, raw_bytes=raw)
    return PrescriptionUploadResponse(
        path=rel_path,
        url=create_signed_url(rel_path),
    )


@router.get("/{file_path:path}")
def download_signed_file(
    file_path: str,
    expires: int = Query(...),
    sig: str = Query(..., min_length=16),
) -> FileResponse:
    """Serve a private file when presented with a valid, unexpired HMAC signature."""
    target = verify_signed_url(file_path, expires=expires, sig=sig)
    return FileResponse(
        path=target,
        media_type=media_type_for_path(target),
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

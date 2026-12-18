import hashlib
from pathlib import Path
import uuid
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.malware_service import scan_and_enforce_upload

ALLOWED_DOCUMENT_SPECS = {
    ".pdf": {"mime_types": {"application/pdf"}, "magic": b"%PDF-"},
    ".jpg": {"mime_types": {"image/jpeg", "image/jpg"}, "magic": b"\xff\xd8\xff"},
    ".jpeg": {"mime_types": {"image/jpeg", "image/jpg"}, "magic": b"\xff\xd8\xff"},
    ".png": {"mime_types": {"image/png"}, "magic": b"\x89PNG\r\n\x1a\n"},
}

ALLOWED_IMAGE_SPECS = {
    ".jpg": {"mime_types": {"image/jpeg", "image/jpg"}, "magic": b"\xff\xd8\xff"},
    ".jpeg": {"mime_types": {"image/jpeg", "image/jpg"}, "magic": b"\xff\xd8\xff"},
    ".png": {"mime_types": {"image/png"}, "magic": b"\x89PNG\r\n\x1a\n"},
}


def run_malware_scan_hook(
    content: bytes,
    original_filename: str,
    *,
    mime_type: str = "application/octet-stream",
    entity_type: str = "document",
    db: Session | None = None,
    institution_id: uuid.UUID | None = None,
    uploaded_by_user_id: uuid.UUID | None = None,
) -> str:
    """Scan uploaded file bytes through ClamAV INSTREAM and persist scan audit metadata."""
    outcome = scan_and_enforce_upload(
        content=content,
        original_filename=original_filename,
        mime_type=mime_type,
        entity_type=entity_type,
        db=db,
        institution_id=institution_id,
        uploaded_by_user_id=uploaded_by_user_id,
    )
    return outcome.status


def ensure_within_base(base_dir: Path, target_path: Path) -> Path:
    resolved_base = base_dir.resolve()
    resolved_target = target_path.resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid storage path detected.",
        )
    return resolved_target


async def _read_and_validate_upload(upload: UploadFile, specs: dict) -> tuple[str, str, str, bytes]:
    original_name = Path(upload.filename or "file").name.strip()
    ext = Path(original_name).suffix.lower()
    if ext not in specs:
        allowed = ", ".join(sorted(specs.keys()))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed formats: {allowed}.",
        )

    spec = specs[ext]
    declared_mime = (upload.content_type or "").split(";")[0].strip().lower()
    if declared_mime not in spec["mime_types"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid MIME type '{declared_mime}' for {ext} file.",
        )

    max_bytes = settings.max_upload_size_bytes
    chunks: list[bytes] = []
    total_size = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
            )
        chunks.append(chunk)

    content = b"".join(chunks)
    if total_size == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    if not content.startswith(spec["magic"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File signature does not match the declared file format.",
        )

    return original_name[:255], ext, declared_mime, content


async def save_institution_document(
    *,
    institution_id: uuid.UUID,
    upload: UploadFile,
    db: Session | None = None,
    uploaded_by_user_id: uuid.UUID | None = None,
) -> dict:
    original_name, ext, declared_mime, content = await _read_and_validate_upload(
        upload, ALLOWED_DOCUMENT_SPECS
    )
    sha256_hex = hashlib.sha256(content).hexdigest()
    scan_status = run_malware_scan_hook(
        content,
        original_name,
        mime_type=declared_mime,
        entity_type="institution_document",
        db=db,
        institution_id=institution_id,
        uploaded_by_user_id=uploaded_by_user_id,
    )

    base_dir = Path(settings.STORAGE_BASE_DIR).resolve()
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    relative_path = Path("institutions") / str(institution_id) / stored_filename
    destination = ensure_within_base(base_dir, base_dir / relative_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)

    return {
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "storage_relative_path": relative_path.as_posix(),
        "mime_type": declared_mime,
        "file_size_bytes": len(content),
        "file_hash_sha256": sha256_hex,
        "malware_scan_status": scan_status,
    }


async def save_image_asset(
    *,
    sub_folder: Path,
    upload: UploadFile,
    db: Session | None = None,
    entity_type: str = "image_asset",
    institution_id: uuid.UUID | None = None,
    uploaded_by_user_id: uuid.UUID | None = None,
) -> str:
    original_name, ext, declared_mime, content = await _read_and_validate_upload(upload, ALLOWED_IMAGE_SPECS)
    run_malware_scan_hook(
        content,
        original_name,
        mime_type=declared_mime,
        entity_type=entity_type,
        db=db,
        institution_id=institution_id,
        uploaded_by_user_id=uploaded_by_user_id,
    )
    base_dir = Path(settings.STORAGE_BASE_DIR).resolve()
    relative_path = sub_folder / f"{uuid.uuid4().hex}{ext}"
    destination = ensure_within_base(base_dir, base_dir / relative_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return relative_path.as_posix()


def write_private_bytes(*, relative_path: Path, content: bytes, overwrite: bool = False) -> Path:
    base_dir = Path(settings.STORAGE_BASE_DIR).resolve()
    destination = ensure_within_base(base_dir, base_dir / relative_path)
    if destination.exists() and not overwrite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Finalized certificate artifact already exists and cannot be silently overwritten.",
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return destination


def resolve_stored_document_path(storage_relative_path: str) -> Path:
    if ".." in Path(storage_relative_path).parts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Path traversal blocked.")
    base_dir = Path(settings.STORAGE_BASE_DIR).resolve()
    candidate = ensure_within_base(base_dir, base_dir / storage_relative_path)
    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found.")
    return candidate

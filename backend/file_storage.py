import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from backend.database import BASE_DIR

UPLOAD_ROOT = BASE_DIR / "backend" / "uploads"
SPECIALIST_DOCS_DIR = UPLOAD_ROOT / "specialist_docs"
CROP_IMAGES_DIR = UPLOAD_ROOT / "crop_images"

ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_DOC_MIME_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}

_EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

CHUNK_SIZE = 1024 * 1024  # 1 MiB


@dataclass
class StoredFileInfo:
    original_filename: str
    stored_filename: str
    relative_path: str
    absolute_path: Path
    content_type: str
    size_bytes: int


def get_max_upload_size_bytes() -> int:
    raw_mb = os.getenv("MAX_UPLOAD_SIZE_MB", "5").strip()
    try:
        mb = int(raw_mb)
    except ValueError:
        mb = 5
    return max(mb, 1) * 1024 * 1024


def _matches_magic_bytes(ext: str, header: bytes) -> bool:
    if ext == ".pdf":
        return header.startswith(b"%PDF")
    if ext in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def _sanitize_original_filename(filename: str | None) -> str:
    if not filename:
        return "document"
    # Strip directory components to avoid path injection
    name = Path(filename.replace("\\", "/")).name.strip()
    return name[:255] if name else "document"


def get_specialist_docs_dir() -> Path:
    custom = os.getenv("SPECIALIST_DOCS_DIR", "").strip()
    target = Path(custom).resolve() if custom else SPECIALIST_DOCS_DIR.resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_crop_images_dir() -> Path:
    custom = os.getenv("CROP_IMAGES_DIR", "").strip()
    target = Path(custom).resolve() if custom else CROP_IMAGES_DIR.resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


async def _save_validated_upload(
    upload: UploadFile,
    *,
    target_dir: Path,
    relative_subdir: str,
    allowed_extensions: set[str],
    allowed_mime_types: set[str],
    label: str,
    allowed_label: str,
) -> StoredFileInfo:
    original_name = _sanitize_original_filename(upload.filename)
    ext = Path(original_name).suffix.lower()

    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported {label} format '{ext or 'none'}'. "
                f"Allowed formats: {allowed_label}."
            ),
        )

    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if content_type and content_type not in allowed_mime_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported {label} content type '{content_type}'. "
                f"Allowed types: {', '.join(sorted(allowed_mime_types))}."
            ),
        )

    max_bytes = get_max_upload_size_bytes()
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    destination = (target_dir / stored_filename).resolve()

    if destination.parent != target_dir:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid upload destination path.",
        )

    total_bytes = 0
    header = b""

    try:
        with destination.open("wb") as out_file:
            while True:
                chunk = await upload.read(CHUNK_SIZE)
                if not chunk:
                    break
                if len(header) < 16:
                    header += chunk[: 16 - len(header)]
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=(
                            f"Uploaded {label} exceeds maximum allowed size of "
                            f"{max_bytes // (1024 * 1024)} MB."
                        ),
                    )
                out_file.write(chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded {label} is empty.",
            )

        if not _matches_magic_bytes(ext, header):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file contents do not match the declared file extension.",
            )
    except Exception:
        remove_stored_file(destination)
        raise
    finally:
        await upload.close()

    return StoredFileInfo(
        original_filename=original_name,
        stored_filename=stored_filename,
        relative_path=f"{relative_subdir}/{stored_filename}",
        absolute_path=destination,
        content_type=content_type or _EXT_TO_MIME[ext],
        size_bytes=total_bytes,
    )


async def save_specialist_document(upload: UploadFile) -> StoredFileInfo:
    """Validate and safely store a specialist qualification document."""
    return await _save_validated_upload(
        upload,
        target_dir=get_specialist_docs_dir(),
        relative_subdir="specialist_docs",
        allowed_extensions=ALLOWED_DOC_EXTENSIONS,
        allowed_mime_types=ALLOWED_DOC_MIME_TYPES,
        label="document",
        allowed_label="PDF, JPG, JPEG, PNG, WEBP",
    )


async def save_crop_image(upload: UploadFile) -> StoredFileInfo:
    """Validate and safely store a farmer-submitted crop evidence image."""
    return await _save_validated_upload(
        upload,
        target_dir=get_crop_images_dir(),
        relative_subdir="crop_images",
        allowed_extensions=ALLOWED_IMAGE_EXTENSIONS,
        allowed_mime_types=ALLOWED_IMAGE_MIME_TYPES,
        label="image",
        allowed_label="JPG, JPEG, PNG, WEBP",
    )


def _resolve_private_path(base_dir: Path, stored_filename: str, label: str) -> Path:
    safe_name = Path(stored_filename).name
    if safe_name != stored_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} filename.",
        )
    target = (base_dir / safe_name).resolve()
    if target.parent != base_dir or not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Requested {label} file was not found.",
        )
    return target


def resolve_specialist_document_path(stored_filename: str) -> Path:
    """Resolve a stored specialist document path safely within the private docs dir."""
    return _resolve_private_path(get_specialist_docs_dir(), stored_filename, "document")


def resolve_crop_image_path(stored_filename: str) -> Path:
    """Resolve a stored crop image path safely within the private crop images dir."""
    return _resolve_private_path(get_crop_images_dir(), stored_filename, "image")


def remove_stored_file(path: Path | None) -> None:
    """Best-effort cleanup for partially written or rolled-back uploads."""
    if path is None:
        return
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass

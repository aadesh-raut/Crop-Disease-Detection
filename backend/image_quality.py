"""Basic pre-analysis image-quality checking using Pillow.

These checks catch obviously unsuitable images (corrupted, wrong format,
too small, severe blur, or extreme brightness/darkness) before invoking the
Gemini API. Passing these checks does NOT guarantee that an image is
diagnostically useful.
"""

from dataclasses import dataclass, field
from io import BytesIO

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

ALLOWED_GEMINI_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_GEMINI_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}

MIN_WIDTH = 224
MIN_HEIGHT = 224
MIN_BLUR_EDGE_VARIANCE = 18.0
MIN_MEAN_BRIGHTNESS = 25.0
MAX_MEAN_BRIGHTNESS = 235.0


@dataclass
class ImageQualityReport:
    is_readable: bool
    is_suitable_for_analysis: bool
    format_name: str | None = None
    mime_type: str | None = None
    width: int | None = None
    height: int | None = None
    file_size_bytes: int = 0
    mean_brightness: float | None = None
    edge_variance_score: float | None = None
    issues: list[str] = field(default_factory=list)
    note: str = (
        "Basic automated image checks detect obvious technical issues only and "
        "do not guarantee that the photograph is diagnostically sufficient."
    )

    def to_dict(self) -> dict:
        return {
            "is_readable": self.is_readable,
            "is_suitable_for_analysis": self.is_suitable_for_analysis,
            "format_name": self.format_name,
            "mime_type": self.mime_type,
            "width": self.width,
            "height": self.height,
            "file_size_bytes": self.file_size_bytes,
            "mean_brightness": self.mean_brightness,
            "edge_variance_score": self.edge_variance_score,
            "issues": self.issues,
            "note": self.note,
        }


def inspect_image_quality(
    image_bytes: bytes,
    declared_mime_type: str | None,
    *,
    max_size_bytes: int = 5 * 1024 * 1024,
) -> ImageQualityReport:
    """Validate format, readability, size, dimensions, blur, and brightness."""
    size_bytes = len(image_bytes or b"")
    issues: list[str] = []

    norm_mime = (declared_mime_type or "").split(";")[0].strip().lower()
    if norm_mime and norm_mime not in ALLOWED_GEMINI_MIME_TYPES:
        return ImageQualityReport(
            is_readable=False,
            is_suitable_for_analysis=False,
            mime_type=norm_mime,
            file_size_bytes=size_bytes,
            issues=[
                f"Unsupported image MIME type '{norm_mime}'. "
                "Allowed types: image/jpeg, image/png, image/webp."
            ],
        )

    if size_bytes == 0:
        return ImageQualityReport(
            is_readable=False,
            is_suitable_for_analysis=False,
            mime_type=norm_mime or None,
            file_size_bytes=0,
            issues=["Image file is empty."],
        )

    if size_bytes > max_size_bytes:
        return ImageQualityReport(
            is_readable=False,
            is_suitable_for_analysis=False,
            mime_type=norm_mime or None,
            file_size_bytes=size_bytes,
            issues=[
                f"Image exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB."
            ],
        )

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            fmt = (img.format or "").upper()
            width, height = img.size
            img.load()  # Force decode to catch truncated/corrupted payloads

            if fmt not in ALLOWED_GEMINI_IMAGE_FORMATS:
                return ImageQualityReport(
                    is_readable=True,
                    is_suitable_for_analysis=False,
                    format_name=fmt or None,
                    mime_type=norm_mime or None,
                    width=width,
                    height=height,
                    file_size_bytes=size_bytes,
                    issues=[
                        f"Unsupported image format '{fmt or 'UNKNOWN'}'. "
                        "Allowed formats: JPEG, PNG, WEBP."
                    ],
                )

            if width < MIN_WIDTH or height < MIN_HEIGHT:
                issues.append(
                    f"Image resolution ({width}×{height}) is too small "
                    f"(minimum recommended: {MIN_WIDTH}×{MIN_HEIGHT})."
                )

            gray = img.convert("L")
            # Downscale large images strictly for fast consistent quality heuristics
            if max(gray.size) > 512:
                gray.thumbnail((512, 512))

            brightness = round(float(ImageStat.Stat(gray).mean[0]), 2)
            if brightness < MIN_MEAN_BRIGHTNESS:
                issues.append(
                    f"Image appears too dark (mean brightness {brightness}/255). "
                    "Please retake in brighter natural light."
                )
            elif brightness > MAX_MEAN_BRIGHTNESS:
                issues.append(
                    f"Image appears overexposed/too bright (mean brightness {brightness}/255). "
                    "Please avoid harsh glare."
                )

            edges = gray.filter(ImageFilter.FIND_EDGES)
            edge_var = round(float(ImageStat.Stat(edges).var[0]), 2)
            if edge_var < MIN_BLUR_EDGE_VARIANCE:
                issues.append(
                    f"Image may be blurry or low in leaf detail (edge variance {edge_var}). "
                    "Please hold the camera steady and focus closely on the affected leaf."
                )

            inferred_mime = {
                "JPEG": "image/jpeg",
                "PNG": "image/png",
                "WEBP": "image/webp",
            }[fmt]

            return ImageQualityReport(
                is_readable=True,
                is_suitable_for_analysis=(len(issues) == 0),
                format_name=fmt,
                mime_type=norm_mime or inferred_mime,
                width=width,
                height=height,
                file_size_bytes=size_bytes,
                mean_brightness=brightness,
                edge_variance_score=edge_var,
                issues=issues,
            )
    except (UnidentifiedImageError, OSError, ValueError):
        return ImageQualityReport(
            is_readable=False,
            is_suitable_for_analysis=False,
            mime_type=norm_mime or None,
            file_size_bytes=size_bytes,
            issues=["Image file is corrupted or unreadable. Please upload a clearer photo."],
        )

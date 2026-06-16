from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from PIL import Image, ImageStat, UnidentifiedImageError

from .config import ReconstructionSettings
from .exceptions import ReconstructionError
from .models import ImageValidationResult, InvalidImage

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def find_image_files(input_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def validate_and_copy_images(
    input_dir: Path,
    destination_dir: Path,
    settings: ReconstructionSettings,
    log: Callable[[str], None] | None = None,
) -> ImageValidationResult:
    """Validate source images and copy only valid files into the job directory."""
    logger = log or (lambda _message: None)
    if not input_dir.exists() or not input_dir.is_dir():
        raise ReconstructionError("E001", str(input_dir), stage="VALIDATING")

    image_files = find_image_files(input_dir)
    if not image_files:
        raise ReconstructionError("E002", str(input_dir), stage="VALIDATING")

    destination_dir.mkdir(parents=True, exist_ok=True)
    invalid: list[InvalidImage] = []
    warnings: list[str] = []
    copied: list[str] = []

    for source in image_files:
        reason = _validate_one_image(source, settings)
        if reason:
            invalid.append(InvalidImage(str(source), reason))
            logger(f"[WARN] Invalid image skipped: {source} - {reason}")
            continue
        target = unique_target_path(destination_dir, source.name)
        shutil.copy2(source, target)
        copied.append(str(target))
        logger(f"[INFO] Copied valid image: {source} -> {target}")

    if len(copied) < settings.min_valid_images:
        raise ReconstructionError(
            "E003",
            f"valid={len(copied)}, required={settings.min_valid_images}",
            stage="VALIDATING",
        )

    if invalid:
        warnings.append(f"{len(invalid)} invalid image(s) were skipped.")

    return ImageValidationResult(
        input_image_count=len(image_files),
        valid_image_count=len(copied),
        invalid_images=invalid,
        warnings=warnings,
        copied_images=copied,
    )


def unique_target_path(destination_dir: Path, filename: str) -> Path:
    target = destination_dir / filename
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    index = 2
    while True:
        candidate = destination_dir / f"{stem}_{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1


def _validate_one_image(path: Path, settings: ReconstructionSettings) -> str | None:
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            image = image.convert("L")
            width, height = image.size
            if width < settings.min_width or height < settings.min_height:
                return f"image size too small: {width}x{height}"
            mean = ImageStat.Stat(image).mean[0]
            if mean <= settings.dark_mean_threshold:
                return f"image is too dark: mean={mean:.2f}"
            if mean >= settings.bright_mean_threshold:
                return f"image is overexposed: mean={mean:.2f}"
            blur = blur_variance(path, image)
            if blur is not None and blur < settings.blur_variance_threshold:
                return f"image is blurry: variance={blur:.2f}"
    except (OSError, UnidentifiedImageError) as exc:
        return f"cannot read image: {exc}"
    return None


def blur_variance(path: Path, fallback_image: Image.Image) -> float | None:
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        raw = np.fromfile(str(path), dtype=np.uint8)
        image = cv2.imdecode(raw, cv2.IMREAD_GRAYSCALE)
        if image is None:
            return None
        return float(cv2.Laplacian(image, cv2.CV_64F).var())
    except Exception:
        edges = fallback_image.filter(ImageFilter.FIND_EDGES) if _has_image_filter() else None
        if edges is None:
            return None
        return float(ImageStat.Stat(edges).var[0])


def _has_image_filter() -> bool:
    global ImageFilter
    try:
        from PIL import ImageFilter as _ImageFilter

        ImageFilter = _ImageFilter
        return True
    except Exception:
        return False


from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from PIL import Image

from services.reconstruction.config import ReconstructionSettings
from services.reconstruction.exceptions import ReconstructionError
from services.reconstruction.image_validator import validate_and_copy_images
from services.reconstruction.pipeline import ReconstructionPipeline


def make_checker_image(path: Path, size: int = 64) -> None:
    image = Image.new("RGB", (size, size), "white")
    pixels = image.load()
    for y in range(size):
        for x in range(size):
            pixels[x, y] = (20, 20, 20) if (x // 4 + y // 4) % 2 == 0 else (235, 235, 235)
    image.save(path)


def settings(tmp_path: Path, min_valid_images: int = 1) -> ReconstructionSettings:
    return ReconstructionSettings(
        root_dir=tmp_path,
        jobs_dir=tmp_path / "jobs",
        min_valid_images=min_valid_images,
        min_pose_count=1,
        blur_variance_threshold=1.0,
        process_fallback_matching_methods=(),
    )


def test_nonexistent_directory_fails(tmp_path: Path) -> None:
    with pytest.raises(ReconstructionError) as exc:
        validate_and_copy_images(tmp_path / "missing", tmp_path / "dest", settings(tmp_path))
    assert exc.value.code == "E001"


def test_empty_directory_fails(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    with pytest.raises(ReconstructionError) as exc:
        validate_and_copy_images(source, tmp_path / "dest", settings(tmp_path))
    assert exc.value.code == "E002"


def test_invalid_image_fails_with_insufficient_valid_images(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    (source / "bad.jpg").write_text("not an image", encoding="utf-8")
    with pytest.raises(ReconstructionError) as exc:
        validate_and_copy_images(source, tmp_path / "dest", settings(tmp_path))
    assert exc.value.code == "E003"


def test_valid_images_are_copied_without_modifying_source(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_checker_image(source / "valid.jpg")
    destination = tmp_path / "dest"

    result = validate_and_copy_images(source, destination, settings(tmp_path))

    assert result.input_image_count == 1
    assert result.valid_image_count == 1
    assert (destination / "valid.jpg").exists()
    assert (source / "valid.jpg").exists()


def test_zip_extraction_rejects_invalid_zip(tmp_path: Path) -> None:
    bad_zip = tmp_path / "bad.zip"
    bad_zip.write_text("not a zip", encoding="utf-8")
    pipeline = ReconstructionPipeline(settings(tmp_path))

    record = pipeline.run(name="bad zip", zip_file=bad_zip)

    assert record.status == "FAILED"
    assert record.error_code.startswith("E004")


def test_zip_extraction_supports_images(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    make_checker_image(source / "valid.jpg")
    zip_path = tmp_path / "images.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.write(source / "valid.jpg", arcname="nested/valid.jpg")

    class NoopRunner:
        def run(self, args, log_file, *, cancel_event=None, on_pid=None):
            from services.reconstruction.models import CommandResult

            output_dir = Path(args[args.index("--output-dir") + 1])
            output_dir.mkdir(parents=True, exist_ok=True)
            if args[0] == "ns-process-data":
                (output_dir / "transforms.json").write_text('{"frames": [{"file_path": "images/frame_001.jpg"}]}', encoding="utf-8")
            if args[0] == "ns-train":
                (output_dir / "run").mkdir()
                (output_dir / "run" / "config.yml").write_text("mock: true\n", encoding="utf-8")
            if args[0] == "ns-export":
                (output_dir / "gaussian_splat.ply").write_text("ply\n", encoding="utf-8")
            return CommandResult(list(args), 0, "", "", 123)

    pipeline = ReconstructionPipeline(settings(tmp_path), command_runner=NoopRunner())
    record = pipeline.run(name="zip scene", zip_file=zip_path)

    assert record.status == "COMPLETED"
    assert Path(record.export_file).exists()

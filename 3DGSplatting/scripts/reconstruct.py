from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.reconstruction.config import ReconstructionSettings
from services.reconstruction.pipeline import ReconstructionPipeline


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local 3D Gaussian Splatting reconstruction.")
    parser.add_argument("--name", required=True, help="Job name.")
    parser.add_argument("--input-dir", help="Directory containing .jpg/.jpeg/.png images.")
    parser.add_argument("--zip-file", help="ZIP file containing images.")
    parser.add_argument("--mode", choices=["test", "fast", "standard", "high", "ultra"], default="standard")
    parser.add_argument("--min-valid-images", type=int, help="Override minimum valid image count for testing.")
    args = parser.parse_args()

    settings = ReconstructionSettings.from_yaml()
    if args.min_valid_images is not None:
        settings = ReconstructionSettings(
            root_dir=settings.root_dir,
            jobs_dir=settings.jobs_dir,
            min_valid_images=args.min_valid_images,
            min_width=settings.min_width,
            min_height=settings.min_height,
            blur_variance_threshold=settings.blur_variance_threshold,
            dark_mean_threshold=settings.dark_mean_threshold,
            bright_mean_threshold=settings.bright_mean_threshold,
            ns_process_data=settings.ns_process_data,
            ns_train=settings.ns_train,
            ns_export=settings.ns_export,
            train_vis=settings.train_vis,
            modes=settings.modes,
        )
    pipeline = ReconstructionPipeline(settings)
    record = pipeline.run(
        name=args.name,
        input_dir=Path(args.input_dir).expanduser() if args.input_dir else None,
        zip_file=Path(args.zip_file).expanduser() if args.zip_file else None,
        mode=args.mode,
    )
    print(json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
    return 0 if record.status == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())

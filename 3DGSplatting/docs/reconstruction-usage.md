# 3DGSplatting usage

## Environment check

```powershell
cd C:\Users\13417\Desktop\Wheeled_robot_control\3DGSplatting
python scripts\check_environment.py
```

The script prints JSON details and ends with `READY` or `NOT READY`.

## GUI

```powershell
cd C:\Users\13417\Desktop\Wheeled_robot_control\3DGSplatting
python apps\reconstruction_gui\app.py
```

Use either:

- a ZIP file containing `.jpg`, `.jpeg`, or `.png` images, or
- a local image directory path that the Python process can read.

The GUI shows `job_id`, status, stage, valid image count, logs, error messages, and downloadable result files.

## Command line

```powershell
python scripts\reconstruct.py --name test_scene --input-dir C:\path\to\images
```

or:

```powershell
python scripts\reconstruct.py --name test_scene --zip-file C:\path\to\images.zip
```

For small smoke tests only:

```powershell
python scripts\reconstruct.py --name smoke --input-dir C:\path\to\images --min-valid-images 1
```

## Job output

Each run creates a new directory:

```text
data/jobs/<job_id>/
├── raw/images/
├── processed/
├── training/
├── exports/
├── logs/pipeline.log
└── job.json
```

The original input images are never modified. Only valid images are copied into `raw/images`.


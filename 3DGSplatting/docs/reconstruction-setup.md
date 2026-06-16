# 3DGSplatting setup

This directory is an independent local reconstruction MVP. It does not modify the WeChat Mini Program in `../miniprogram`.

## Current validated environment

- OS: Windows 11 / Windows NT 10.0.26200
- Base Python: 3.13.13 at `C:\Users\13417\miniconda3\python.exe`
- Reconstruction environment: `3dgs-nerfstudio`, Python 3.10.20
- GPU: NVIDIA GeForce RTX 4070 Laptop GPU, driver reports CUDA 12.5
- Reconstruction PyTorch: `2.1.2+cu118`; `torch.cuda.is_available()` returns `True`
- Nerfstudio: `1.1.5`; `ns-process-data`, `ns-train`, and `ns-export` are available
- FFmpeg: `8.1.1`, installed by winget
- COLMAP: `3.9.1` Windows CUDA build, installed under `C:\Users\13417\Tools\colmap-3.9.1-cuda`
- COLMAP wrapper: `C:\Users\13417\Tools\bin\colmap.cmd`, added to the user PATH
- Visual Studio 2022 Build Tools: installed with C++ tools; `cl`, `nmake`, `cmake`, and `ninja` are available after `vcvars64.bat`

The initial native Windows Nerfstudio install failed while building `fpsample` because `nmake` was unavailable. Installing Visual Studio 2022 Build Tools fixed this.

COLMAP latest release `4.1.0.dev0` was not used for Nerfstudio processing because its CLI renamed GPU options from `SiftExtraction/SiftMatching` to `FeatureExtraction/FeatureMatching`. Nerfstudio `1.1.5` still calls the older option names, so this setup uses COLMAP `3.9.1` CUDA.

Run the live check at any time:

```powershell
cd C:\Users\13417\Desktop\Wheeled_robot_control\3DGSplatting
conda activate 3dgs-nerfstudio
python scripts\check_environment.py
```

## Python application dependencies

Install normal Python dependencies in the active environment:

```powershell
python -m pip install -r requirements-reconstruction.txt
```

These are only the GUI, validation, and test dependencies. Nerfstudio, PyTorch CUDA, CUDA build tools, COLMAP, and FFmpeg are handled separately because they depend on OS and GPU compatibility.

`opencv-python` is pinned below `4.12` so it can coexist with `numpy<2`, which is safer for PyTorch 2.1.x on this Windows setup.

## Recommended isolated Nerfstudio environment

Windows Nerfstudio is known to be more fragile than Linux. Prefer an isolated conda environment:

```powershell
conda create -n 3dgs-nerfstudio -y python=3.10
conda activate 3dgs-nerfstudio
python -m pip install --upgrade pip setuptools wheel
```

Install a CUDA-enabled PyTorch build compatible with the machine. A commonly used starting point for Nerfstudio is CUDA 11.8:

```powershell
python -m pip install torch==2.1.2+cu118 torchvision==0.16.2+cu118 --extra-index-url https://download.pytorch.org/whl/cu118
python -m pip install "numpy<2"
```

Then install Nerfstudio:

```powershell
python -m pip install nerfstudio
ns-install-cli
```

If `python -m pip install nerfstudio` fails with `nmake` not found while building `fpsample`, install Visual Studio 2022 Build Tools with the Desktop development with C++ workload, then open a Developer PowerShell or run `vcvars64.bat` before retrying.

Install COLMAP and FFmpeg so these commands work:

```powershell
colmap -h
ffmpeg -version
ns-process-data --help
ns-train --help
ns-export --help
```

If native Windows installation fails, use WSL2/Linux for the training environment and keep this repository layout unchanged.

## Commands used for the validated Windows setup

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools --exact --accept-package-agreements --accept-source-agreements --override "--wait --passive --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
winget install --id Gyan.FFmpeg.Essentials --exact --accept-package-agreements --accept-source-agreements

conda activate 3dgs-nerfstudio
python -m pip install --upgrade pip setuptools wheel
python -m pip install torch==2.1.2+cu118 torchvision==0.16.2+cu118 "numpy<2" --extra-index-url https://download.pytorch.org/whl/cu118
python -m pip install -r requirements-reconstruction.txt

cmd /d /s /c "`"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat`" && `"C:\Users\13417\miniconda3\envs\3dgs-nerfstudio\python.exe`" -m pip install nerfstudio"
conda install -n 3dgs-nerfstudio -y --force-reinstall xz
```

COLMAP was installed from the official GitHub release asset `COLMAP-3.9.1-windows-cuda.zip` and exposed through `C:\Users\13417\Tools\bin\colmap.cmd`.

Validated smoke test:

```powershell
ns-process-data images --data "C:\Users\13417\Desktop\photo_test_rabbit\WPS图片批量处理" --output-dir "C:\Users\13417\Desktop\Wheeled_robot_control\3DGSplatting\data\jobs\rabbit_process_smoke_20260612_203041\processed"
```

Result: 40 images were processed, COLMAP registered 23 images, and `transforms.json` was generated. No `ns-train` run was started in this smoke test.

## Common failures

- `ns-process-data` not found: activate the Nerfstudio environment or install Nerfstudio CLI.
- `colmap` not found: install COLMAP and add it to PATH.
- `ffmpeg` not found: install FFmpeg and add it to PATH.
- `CUDA out of memory`: use fewer or smaller images, close other GPU processes, or switch to a GPU with more VRAM.
- CPU-only PyTorch: reinstall PyTorch with a CUDA wheel in the isolated environment.

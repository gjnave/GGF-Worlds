[![GGF Worlds on Get Going Fast](docs/cover.png)](https://getgoingfast.pro/tools/hy-nomas/)

# GGF Worlds for Windows

Create a scene, select a camera move and generate a turn. Keep the world directory together to resume later.

## Manual setup

This branch contains the manual source distribution. The [member download](https://getgoingfast.pro/tools/hy-nomas/) includes the Windows launchers and GGF Core. Keep separate installation directories for the two editions.

Use Windows x64 and Command Prompt. Clone into a writable directory. If using a ZIP, extract it and open Command Prompt inside the directory containing this README.

```bat
git clone --branch main https://github.com/gjnave/GGF-Worlds.git
cd GGF-Worlds
```

[Codeberg mirror](https://codeberg.org/Cognibuild/GGF-Worlds/src/branch/main) · [Guide and support](https://getgoingfast.pro/tools/hy-nomas/)

Install Python 3.11 x64 with the Windows py launcher and a suitable NVIDIA driver for CUDA 12.8. In the source directory, run each command separately. Stop on the first error.

```bat
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install torch==2.10.0 torchvision==0.25.0 torchaudio==2.10.0 --index-url https://download.pytorch.org/whl/cu128
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe app.py
```

Use the last command for subsequent launches. Run .venv\Scripts\python.exe fetch_models.py from the project directory before the first render. The pinned weights are verified locally.

## Maintenance and terms

Close the app and back up your work before switching revisions. Use git pull --ff-only on this branch, review the changes and repeat the dependency steps when necessary. Keep models, project data, local settings and outputs outside source control.

Model weights are separate downloads. Review the model terms and the accompanying licenses and notices before use or redistribution. Bundled dependencies retain their own license terms.

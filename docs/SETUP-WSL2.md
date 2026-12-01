# Setup: WSL2 + Ubuntu

## State on this machine (checked 2026-09-16)

Most of this is already done. Steps 1 and 2 below are reference only.

- WSL2 with **Ubuntu-22.04** — installed, WSL version 2, 16 cores, 15 GB RAM
- **Python 3.10.12** — present, the version with the widest OMPL wheel coverage
- **ompl 2.0.1** — wheel confirmed to exist and work (`cp310 manylinux`, 4.6 MB); all five
  planners solve, cost-threshold early stop works
- **Blocker:** `python3.10-venv` is not installed, so `python3 -m venv` fails with
  "ensurepip is not available". Fix it with the one sudo command in step 3.

## Why WSL2 and not Windows

OMPL's Python bindings are built around Boost.Python and a Linux toolchain. Prebuilt wheels
target Linux; on Windows you are looking at a source build with CMake, Boost and MSVC, which is a
multi-day fight with no guaranteed ending. WSL2 gives you a real Ubuntu with full CPU access and
costs about twenty minutes.

PyBullet runs headless (`p.DIRECT`) so nothing here needs a display.

**Timebox this to 3 hours.** If OMPL will not install by hour 3, switch to the Docker fallback at
the bottom rather than grinding on a source build.

## 1. Install WSL2

In **PowerShell as Administrator** on Windows:

```powershell
wsl --install -d Ubuntu-22.04
```

Reboot if it asks. On first launch you pick a Linux username and password (they are unrelated to
your Windows account).

Check the version is 2 — version 1 has much worse filesystem and CPU behaviour:

```powershell
wsl -l -v
```

## 2. Where to keep the project

Keep the repo on the **Linux filesystem**, not under `/mnt/d/`. Cross-filesystem I/O in WSL is
slow, and this project writes a lot of small files during data generation.

Clone or copy it to something like `~/planner-picker`, and reach it from Windows Explorer via
`\\wsl$\Ubuntu-22.04\home\<you>\planner-picker` when you want to look at files.

## 3. System packages

Inside the Ubuntu shell:

```bash
sudo apt update && sudo apt install -y python3.10 python3.10-venv python3-pip build-essential
```

## 4. Virtual environment

```bash
python3.10 -m venv ~/venvs/planner
source ~/venvs/planner/bin/activate
python -m pip install --upgrade pip
```

Add the activate line to `~/.bashrc` so you do not forget it.

## 5. OMPL first, on its own

```bash
pip install ompl
```

Then confirm it actually imports before installing anything else:

```bash
python -c "from ompl import base, geometric; print('ompl ok')"
```

If the wheel does not exist for your Python version, try 3.10 specifically (it has the widest
wheel coverage). If that still fails, go to the Docker fallback — do **not** start a source build.

## 6. Everything else

```bash
pip install -r requirements.txt
```

## 7. Verify

```bash
python scripts/00_check_env.py
```

This checks imports, runs a real OMPL solve on a toy problem, starts a headless PyBullet, and
benchmarks how many collision checks per second your machine does. That last number is the one
that sets your entire data budget, so write it down.

## Docker fallback

If OMPL will not install natively, use a prebuilt image instead of building from source:

```bash
docker run -it --rm -v ~/planner-picker:/work -w /work ompl/ompl:latest bash
```

Then `pip install -r requirements.txt` inside the container and carry on. You lose a little
convenience; you keep your week.

## Record what you used

Note the outcome — which route worked, which Python version, which
OMPL version. Timings are only comparable within one environment, so this matters later.

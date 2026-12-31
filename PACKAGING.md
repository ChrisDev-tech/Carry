# Carry release packaging (Linux x86-64)

Publish one `Carry.AppImage` using the `full` build target. AutoFit selects
the CPU internally when GPU placement is unavailable. Test the same artifact
with `--cpu-only` to skip managed accelerators and use CPU-specific settings.
The historical CPU build target and filename remain available for testing
older releases. They are unnecessary for a new distribution.
The launcher reads the internal edition marker independently of its filename.
The CPU flag can restrict a full image and cannot enable a GPU on a CPU build.
Strata remains optional, with its own independently maintained local runtime.
Custom engine adapters remain supported through the existing adapter catalog.

## Build a new candidate

Use Debian/Parrot x86-64 with C++17, GNU make, libncurses-dev, libjson-c-dev,
libcurl4-openssl-dev, libreadline8, libvulkan1, libgomp1, libssl3, libc6,
libc-bin, patchelf and ncurses-term. The full edition requires the existing
`runtime/` and (if used) `gpu/` trees. It does not require an installed
Strata engine or the Strata source/build toolchain. Do not mix optional Strata
files into the llama/native runtime directory. Keep the original working files.

The source checkout excludes the local `runtime/`, `gpu/`, `vendor/` and
`dist/` directories. The optional offline MAC vendor lookup needs a separate
IEEE OUI text table at `oui/oui.txt`. Without it, the packager omits that
lookup. Review the distribution terms for any external files you supply.

Supply an **already available, executable** appimagetool and matching local
Type 2 x86-64 runtime file. The scripts do not fetch them, and appimagetool
receives `--runtime-file` to avoid its optional runtime download. If you have not
saved a separate runtime file, you can reuse the Type 2 runtime from **one of
your own known-working local AppImages**. The official AppImage runtime reports
the byte offset of the SquashFS filesystem; copy only that prefix into a new
file, without changing the existing AppImage. Do not execute an untrusted
AppImage merely to inspect its offset.

```bash
(
  set -e
  image='/absolute/path/to/your-tested.AppImage'
  runtime="$HOME/Downloads/carry-type2-runtime-x86_64"
  offset=$("$image" --appimage-offset)
  python3 - "$image" "$runtime" "$offset" <<'PY_RUNTIME'
import sys
from pathlib import Path
source, target = map(Path, sys.argv[1:3])
raw = sys.argv[3]
if not raw.isascii() or not raw.isdecimal():
    raise SystemExit("Invalid runtime offset")
count = int(raw)
if not 4096 <= count <= 64 * 1024**2 or count >= source.stat().st_size:
    raise SystemExit("Implausible runtime length")
with source.open("rb") as f:
    data = f.read(count)
    if len(data) != count or data[:4] != b"\x7fELF" or data[8:11] != b"AI\x02":
        raise SystemExit("Not a Type 2 ELF runtime")
with target.open("xb") as f:  # Never overwrite a saved runtime.
    f.write(data)
print(target)
PY_RUNTIME
)
```

Use the printed file as the third argument below. If the existing image cannot
report a valid offset, use a previously saved matching Type 2 runtime instead.
The extraction is a local copy, not a new binary build; qualify the resulting
AppImage on your actual machine.

```bash
bash packaging/build-release.sh full /path/appimagetool.AppImage /path/runtime-x86_64
```

A CPU build must have CPU-only `llama-server` and `llama-fit-params` plus their
CPU dependencies. The builder refuses known accelerator shared libraries and
accelerator dependencies instead of stripping needed libraries from a GPU build.
The source runtime is not changed. Neither edition installs or bundles Strata,
its CUDA/Python dependencies, or host drivers. A legacy `CARRY_STRATA_BUILD` environment
setting no longer adds Strata to a core build.

For each build, the script creates a fresh `dist/candidates/<unique>/` directory,
with the exact named AppImage, its AppDir, and an AppImage SHA-256 sidecar.
Neither a tested stable AppImage nor existing ZIPs are overwritten. The old
direct `build-appdir.sh` remains available for development; use explicit
`CARRY_EDITION=cpu` or `full` for named release candidates.

## Optional Strata package (separate from Carry)

An existing tested installation at `~/Applications/Carry-Strata` or the
previous managed location remains usable without rebuilding it. An explicit
trusted `CARRY_STRATA_ROOT=/absolute/runtime/path` selects a different existing
runtime for this launch; it does not persist old absolute engine paths. If that
explicit runtime is missing, Strata is unavailable. Auto may instead use
llama.cpp; explicitly selected Strata reports the failure.

For a new portable installation, put the completed runtime, named
`Carry-Strata`, beside `Carry.AppImage`. Move the two together. The runtime
must have its installer-generated `complete` (source revision) and
`runtime-protocol` (`carry-strata-v1`) markers plus its launcher, executable,
Python environment, server and planner. An unmarked adjacent directory is not
auto-selected. These markers establish layout/version, not publisher identity:
install and place only a runtime you trust. Automatically discovered runtime
launch files and markers must be owned by the current user and not writable by
other users. Existing older runtime layouts can
be chosen explicitly through `CARRY_STRATA_ROOT`. There is no automatic
network request or installation when a sidecar is missing.

Build the separate setup directory from an already compiled, compatible local
SM75 Strata checkout. It includes the pinned executable, installation assets,
profile, licenses, and optional NemoChonk launcher files. The builder checks
the pinned revision and SM75 build cache, stages a copy, strips/normalizes only
the copy, then writes a revision receipt and file checksums. It refuses to put
the setup inside an AppDir or overwrite another setup. No source download or
driver installation occurs during packaging.

```bash
CARRY_STRATA_BUILD="$HOME/Applications/Carry-Strata" \
  bash packaging/bundle-strata.sh /absolute/path/Carry-Strata-setup

# Verify the external setup before use or after transferring it.
(cd /absolute/path/Carry-Strata-setup && sha256sum -c setup.sha256)
```

The setup and runtime are *different* directories. To make a fresh installation
on connected, compatible hardware, explicitly run the setup. Omitting
`--target` installs to the original managed location. No existing runtime is
overwritten.

```bash
python3 /absolute/path/Carry-Strata-setup/install.py --install \
  --target /absolute/portable/Carry-Strata
```

For air-gapped installation, prepare the pinned archive/wheel cache explicitly
on a connected computer, choosing the target CPython minor version
(`311`, `312`, `313` or `314`; e.g. 313 below). Transfer the verified setup
folder and cache to the offline computer and install with both local paths.
The offline mode fails on missing or corrupt artifacts and never downloads.

```bash
python3 /absolute/path/Carry-Strata-setup/install.py \
  --prepare-cache /absolute/new/Strata-offline-cache --python-version 313

python3 /absolute/path/Carry-Strata-setup/install.py --install \
  --offline-cache /absolute/path/Strata-offline-cache \
  --target /absolute/portable/Carry-Strata
```

The setup targets the existing CUDA 12.4.1/SM75 profile. The target host still
needs compatible Linux, glibc, CPython, NVIDIA driver and GPU, and a filesystem
that supports executable modes and the Python venv symlinks. A relocated
venv/engine requires qualification on that host; the setup is not a universal
GPU driver installer. Keep existing working installations for rollback.
The experimental NemoChonk backend remains a separate tested PR build in
`Carry-Strata/nemochonk-pr10138`. If it already exists, install the detached
AutoFit launcher with
`bash /absolute/path/Carry-Strata-setup/nemochonk/install-autofit.sh /absolute/path/Carry-Strata/nemochonk-pr10138`.
It copies only matching/new launcher files and never replaces your backend.
See [NEMOCHONK-AUTOFIT.md](NEMOCHONK-AUTOFIT.md).

An explicit trusted `CARRY_STRATA_SETUP=/absolute/path/Carry-Strata-setup`
exposes the optional install action in the full Carry TUI; it does not
automatically discover or run a dropped setup folder. For offline installation
use the standalone `--offline-cache` command above. New Carry releases can
be built and replaced without rebuilding or modifying the tested Strata runtime.

## Test, then choose the exact artifact

Run the new candidate, not any old file that happens to be in `dist/`. Test
offline in a clean location with the chosen GGUF, record the engine, measured
generation and model/engine hashes, and run the physical regressions:

```bash
CARRY_TEST_APPIMAGE_FULL='/absolute/path/to/Carry.AppImage' make check
```

For the final artifact, record its SHA-256 after testing:

```bash
sha256sum '/absolute/path/to/Carry.AppImage'
```

The following commands require the exact verified SHA-256 and the explicit
candidate path. They revalidate the embedded edition marker. Replace
`TESTED_SHA256` with the 64 hexadecimal characters.

```bash
bash packaging/publish-release.sh '/absolute/path/to/Carry.AppImage' TESTED_SHA256
bash packaging/build-download.sh '/absolute/path/to/Carry.AppImage' TESTED_SHA256
```

Use the CPU filename to publish/package that edition instead. Publication
writes the chosen file to `dist/`. If that name already exists, publication
stops unless you explicitly add `--replace`, which saves and verifies the old
image in a new `dist/archive/` folder first. Existing download ZIPs are never
overwritten. Downloads are `dist/downloads/Carry.zip` or
`dist/downloads/Carry CPU only.zip`, with SHA-256 sidecars. The ZIP builder tests
the ZIP and separately hashes the **embedded image** against the tested SHA-256;
the ZIP-level checksum alone cannot prove image identity.

These checks validate artifact selection and packaging, not runtime performance,
CUDA compatibility, or signature trust. They use local build outputs only.

## Organize local build output

A two-edition update puts both named candidates in one fresh batch directory.
The stable release paths and explicit verification/promotion procedure stay unchanged.

```text
dist/
├── Carry.AppImage                 # Published full edition
├── candidates/                    # Unpublished test builds
│   └── <batch>/                   # Both images, hashes and staging AppDirs
├── downloads/                     # Verified distribution ZIPs
└── archive/                       # Previous releases and organized older builds
```

Preview a non-destructive cleanup from the project root:

```bash
python3 packaging/organize-dist.py
python3 packaging/organize-dist.py --apply  # Only after reviewing the preview
```

Only recognized legacy artifacts and superseded self-contained candidate folders
are moved to a new dated directory under `archive/`. The latest complete candidate
of each edition, stable releases, downloads, unexpected folders and candidates
with extra data/settings are left alone. No files are deleted. The archive has
a `MOVED.txt` list of moved relative paths; restore by moving them back after
checking for conflicts. Do not organize while a build or archived image is running.

## Portable state layout

```text
chosen-directory/
├── Carry.AppImage
├── TempFiles Carry/
│   ├── carry.settings            # Full edition, recent GGUF paths
│   ├── carry-server.log          # Created as needed
│   └── cpu/                      # Independent CPU settings and logs
├── models/                       # Optional permanent GGUF library
├── engine-pack/                  # Permanent imported engine packages
└── Carry-Strata/                 # Optional separate Strata runtime
```

For direct `Project Carry/Carry` launches, the disposable directory is next to
`Project Carry/`, while the permanent engine pack stays within the project.
To reset, close Carry and rename the temporary directory first; on the next
startup Carry creates a new one. Check older directories for any GGUF files
or legacy engine packs before deleting them. Moving only an AppImage or the
project into a new empty directory does not transfer saved paths.

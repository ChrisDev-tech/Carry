# Carry — Portable Local AI with AutoFit

**Take your AI from one Linux PC to the next on a USB drive.** Carry runs
your own GGUF model locally in the terminal. Get help writing code, testing
software and learning new skills, even in an air-gapped lab.

**[Download Carry for Linux x86-64](https://github.com/ChrisDev-tech/Carry/releases/latest/download/Carry.AppImage)** · [SHA-256 checksum](https://github.com/ChrisDev-tech/Carry/releases/latest/download/Carry.AppImage.sha256) · [Release notes](https://github.com/ChrisDev-tech/Carry/releases/latest) · [Nederlands](LEESMIJ.md)

## AutoFit adapts to your hardware

Moving from a GPU workstation to a CPU-only laptop? **AutoFit** checks the
available CPU resources, RAM and GPU memory at startup. It chooses how much of the
model to run on the GPU and sets the context window and output budget.
If no suitable GPU is available, Auto mode falls back to the CPU. You can
take the same model with you as long as it fits in the new machine's memory.

## Start a task with one model and finish it with another

1. In your project folder, turn on project memory with `/project on` before
   starting the task. It's off by default.
2. When you're ready to switch, use `/project note TEXT` to record what's done
   and what the next model should do.
3. Open `/model`, choose another GGUF and press **Enter**. In the same project
   folder, run `/resume`, review the summary and confirm to include it with
   your next request.

Switching clears the chat history. Carry shares your note and the latest
task and job status only with that next request.

## Switch engines from the same menu

Open `/model` and press **E**. Choose an engine without changing the model,
then press **Enter** to save. Press **A** in the engine menu for **Auto**.

| Key in the engine menu | Engine | Tested model |
| --- | --- | --- |
| **L** | **llama.cpp** (included in the AppImage) | **Nemotron** |
| **S** | [**Strata**](PACKAGING.md#optional-strata-package-separate-from-carry) (installed separately) | **Qwen** |

Compatibility depends on the specific GGUF, engine version and available hardware.

## Local AI for offline and air-gapped use

Copy `Carry.AppImage` to a USB drive and put a compatible `.gguf` file in a
`models` folder beside it. The AppImage supports CPU and Vulkan GPU inference.
Local inference needs no internet connection, cloud account or API key.

For classroom use, software testing or authorized red team training, prepare
the model and required tools before entering the lab. Use an approved, writable USB drive
and a Linux x86-64 PC that allows programs to run from it. Carry can access
websites on request, so network isolation is up to the lab.

[User manual](Carry-Manual.txt) · [Build and test](#build-and-test) · [Packaging](PACKAGING.md)

## Getting started

**From source**, install the [build dependencies](#build-and-test), run `make`
from the repository root, then check the installation with `./Carry /doctor`.
Use `./Carry --config` to select a local API or model. The source checkout
excludes compiled binaries, model weights, runtime libraries and user data.

**With a Carry.AppImage**, make the downloaded file executable and start it
in a terminal. The same image handles CPU and GPU inference.

```bash
chmod +x ./Carry.AppImage
./Carry.AppImage --config
./Carry.AppImage --cpu-only --config
```

AutoFit skips cards below 2048 MiB total VRAM and confirmed integrated
GPUs with shared memory. It checks free memory and fit separately. When
no compatible GPU fits, Auto falls back to CPU in the same session.
The optional first argument `--cpu-only` skips managed GPU routes and uses
the existing CPU settings directory. The regular Auto route retains its own
settings on fallback. No GGUF or external Strata installation is bundled.
For FUSE-free use, prepend `--appimage-extract-and-run` to the arguments.

The startup screen defaults to AutoFit. Paste a GGUF path, click the path field,
or press P/F to select a model. **B Chat Mode** is always visible below AutoFit
(default OFF); ON answers questions without model tools or action execution.
Use `/chat on` or `/chat off` inside Carry. Open **H Settings** to expose the controls;
R restores previous manual fitting choices for the current route.
CPU Threads always starts on Auto. In H Settings, press N to enter a
session-only count within the CPU budget. Press A inside the field for Auto.
The thread choice is excluded from saved profiles and the R shortcut.
The **E Engine** menu also offers qualified Carry Native builds and imported
adapters. On the main settings screen, **L** toggles an unmanaged local API.

One `TempFiles Carry` directory beside the AppImage stores local settings, logs,
derived caches and recently used GGUF paths. CPU settings live in its `cpu/`
subdirectory. Running the standalone executable uses a sibling directory beside
the project folder. Move only the AppImage or project to start clean. `CARRY_DATA`
is an explicit override. Existing legacy settings are not copied; select models
again if needed. No user files are removed. Keep GGUFs in your own model library
and installed engines in `engine-pack/` beside the application (within the
project for standalone builds). Existing legacy model/engine stores remain
available but aren't moved; before removing an old `TempFiles Carry`, check it
does not contain your own GGUFs or previously installed engines.

See [Carry-Manual.txt](Carry-Manual.txt) for the controls and commands; optional
standalone Strata setup and verified offline cache instructions are in
[PACKAGING.md](PACKAGING.md).

## Reading project files

Use `/read --files request` for file-only inspection. Simple requests start with
`find_files`, `inspect_file`, `search_text` and `read_text`. Requests for functions
or line numbers also offer `read_lines`, `list_functions` and `read_function`.
A failed whole-file read makes the bounded alternatives available immediately.
Ordinary `/read` also permits plans, job status, window inspection and optional
decisions. Carry reduces the initial tool list for clear file or program lookups.
The registry checks the actual task scope again before dispatch.

Use `/read which git` to find an installed command. `find_program` checks absolute
PATH entries, including the system administration directories on Parrot. It
runs no program. Execution still requires a suitable task and normal approvals.

`search_text` finds a literal term on a single line, including in files up to
1 MiB. It visits up to 1,000 entries at depth 10 or less and reads up to
12,000,000 bytes. It reports skipped files, omitted directories and limits.
Whole-file reads and replacements remain limited to 12,000 bytes.
For a targeted edit, `apply_patch` accepts one unique exact match and its
replacement, each up to 12,000 bytes. Both the original and the resulting
file must fit within 1 MiB.
For text files up to 1 MiB, request a range such as `/read --files show lines
90 to 120 in src/main.cpp`. Line numbers start at 1. Views return up to 200
lines or 12,000 bytes. Function detection uses syntax heuristics. For overloads,
supply the starting line from `list_functions` or use `read_lines` directly.

## Verification and diagnostics

In `/model`, expand **H Settings**, press **X Verify changes** and save with
Enter. This preference defaults to OFF, including for existing settings.
`/verify` displays it. `/verify on` and `/verify off` save it directly. When
enabled, Carry rereads saved text and compares bytes, checks the identity
and size of published downloads and asks the model to select a relevant
in-scope test for code changes. A successful write does not establish that
a build passed. Existing permissions apply to all commands.

`/doctor` displays local resource limits, runtime availability, settings and
the most recent tool error in this session. It makes no API or GPU probe.
On normal startup Carry removes recognized inactive launcher records and
temporary tokenizer directories from the optional Strata launcher once
they are at least seven days old. Active processes, prepared Strata caches,
models and preferences remain untouched.

## Decisions and Bash approvals

**Check `/status` after updating.** Carry keeps your existing settings.
Use **Y** in Settings or the commands below. The `/consult on` and
`/consult off` commands change the same setting.

- **`/decision on`** is the default for new settings. Carry asks about
  different outcomes and requests approval for most Bash commands and jobs.
  Recognized inspection commands can run directly. In `/build`, a short list
  of exact build and test commands can also run directly, including as jobs.
- **`/decision off`** lets the model choose how to proceed. Ordinary Bash
  commands and background jobs run without confirmation wherever the task
  allows them. They can change or delete files with your account's permissions.

Model-proposed TTY actions and direct `sudo` commands still require approval.
Use `/read` for inspection with shell commands and background jobs disabled.
See the [user manual](Carry-Manual.txt) for file tools and legacy settings.

## Intentional online work

In agent mode the selected GGUF can use `fetch_url` for current public
information, then summarize the returned page. `/online` limits the task to
`fetch_url` and `download_file`.

`/online` offers only fetch_url and download_file. Reading a site needs no
confirmation. Saving a download always requires explicit terminal approval,
even with Decisions OFF. The bounded `download_file` tool writes a new relative project
file (HTTPS or literal loopback HTTP), reports progress and rejects redirects,
existing targets and partial responses. The file is untrusted data and is
never executed by the downloader. Each download is limited to 512 MiB.

## Optional Vision

Press V to enable local image analysis through a matching llama.cpp vision
model/projector, then use `/image "path.png" question`. The feature is OFF by
default and does not add OCR or a second inference engine. See [VISION.md](VISION.md)
for supported inputs, resource limits and the real CPU vision proof.

## Steer and Continue

In an interactive session, type a correction while Carry works and press Enter.
When **Steer** is active, Carry stops the pending generation, keeps the correction
in the conversation and reconsiders its next action. An already running tool
returns first. Steer also works in Chat Mode. During a confirmation, decision or
human terminal, input belongs to that prompt. Commands inside a Steer message are
plain text and cannot switch scope.

Use `/steps` to see the limit on consecutive identical tool calls. Set it
for the session with `/steps 32` (range 1–64, default 64). Tasks have no
total action limit. After 64 consecutive executions with the same tool
and arguments, Carry skips further identical calls and returns a tool
message so the model can choose another step. A different tool or different
arguments reset the count. After three consecutive skips, Carry requests
one text-only answer and blocks further tool proposals for that response.
JSON key order and changes in output do not.
Refused actions stay blocked. Verified waits for supervised jobs have
their own budget. Use Steer or Ctrl-C to redirect or stop a task.

## Runtime architecture

- **AutoFit:** plans hardware placement from available CPU/RAM/VRAM, retaining
  nominal 20% headroom. It calculates context and remaining output separately.
  The total context ceiling is 200,000 or the engine/model limit; the input
  reserve is at least 4,096 tokens. Auto recalculates the remaining output
  for every request. Only an unmanaged API with unknown context defaults
  to 20,000 tokens. A manual output ceiling can reduce the available budget.
- [Carry memory limits](src/memory_limit.hpp) apply one RAM budget to each
  managed engine. The budget is available memory minus a 20% reserve, also
  limited by the parent cgroup. Carry verifies the actual no-swap scope
  before loading weights. Without a verified scope, ordinary llama.cpp
  can use a virtual address limit. Strata, disk-backed loading and CPU refit
  require the scope. An external Local API owns its own resources.
- The [Strata adapter](src/strata_adapter.hpp) selects the installed planner
  and launcher and checks the negotiated context. With AutoFit, Qwen's context
  can shrink within the supported range. The optional
  [NemoChonk profile](NEMOCHONK-AUTOFIT.md) supports automatic cache expansion
  but requires the exact planned context, as do manual settings. At less than
  2,048 MiB of CUDA memory only Auto may switch away from Strata.
  [Engine routing](src/engine_route.hpp) handles recovery.
- **Engine catalog:** Carry keeps the two Strata profiles separate.
  Imported third-party packages implement the documented
  [version-one fitter/server adapter](ENGINE-ADAPTER.md). They are added
  without execution, checked before selection, and never selected by Auto.
  Explicit routes report failure; Auto can fall back to its built-in route.
  A qualified native CPU candidate is based on pinned GGML/llama.cpp model
  graphs, not a merged Strata kernel implementation.
- **Agent:** terminal-originated tasks, scoped file tools, bounded jobs,
  a limit on consecutive identical calls, human TTY and optional external window tools.
  [Window tools](WINDOW-TOOLS.md) use private terminal sessions and scoped
  optional AT-SPI accessibility; unsupported GUI applications are reported
  rather than silently controlled through screenshots.
- **Updates:** opt-in upstream check only. Local candidates are staged from
  verified archives and qualified before activation. No automatic download,
  engine replacement or host driver modification.

## Build and test

Use a C++17 compiler, GNU make and the development packages for ncursesw,
libcurl and json-c. On Debian or Parrot Linux, install the build and test
dependencies and run these commands from the repository root.

```bash
sudo apt install build-essential libncurses-dev libcurl4-openssl-dev libjson-c-dev \
  python3 python3-pexpect python3-pyte util-linux zip unzip
make
./Carry --help
./Carry /doctor
make check
```

The test suite uses local fixtures. The AppImage test runs when a local image
is available. A local OpenAI-compatible API on `127.0.0.1:1234` lets you use
Carry without installing a bundled engine. For managed llama.cpp inference,
supply a compatible `runtime/` with `llama-server`, `llama-fit-params` and the
matching libraries. The `gpu/` backend and external Strata installation are
optional. See [engine setup](ENGINE-ADAPTER.md) and [packaging](PACKAGING.md).

### Optional model benchmark

With a working local engine and GGUF file, run `python3 Carry-benchmark.py
--model /path/to/model.gguf`. Results stay in the local `benchmarks/` folder.
The benchmark defaults to the local runtime. Use
`python3 'Carry-benchmark(2).py'` for the published AppImage or pass
`--appimage PATH` for an exact image. Both compile [one helper](tools/benchmark.cpp)
with the current Carry source and record the selected backend's binary hash.
An AppImage supplies the runtime. Use `--model PATH` for a specific GGUF.
To compare time to first tool on an already running local API, run
`python3 tools/benchmark-first-action.py ./Carry --port 1234` with and
without `--files`.

Refer to [PACKAGING.md](PACKAGING.md) for building the unified
AppImage, testing exact candidate hashes, and promoting them without
overwriting a proven release. [LOCAL-HARDWARE-TEST.md](LOCAL-HARDWARE-TEST.md)
describes the physical tests; the 8,192-token benchmark is a comparison
workload, not 16K/20K/32K long-output qualification.

## Permissions and maintenance

Treat files, web pages and program output as untrusted data. Bash runs with
your OS permissions and can access files outside the project. Carry provides
no OS sandbox. The inspection list cannot guarantee read-only execution.
Enter passwords only in the human-operated TTY. Keep sensitive data out of
observed external windows.

Read [AGENTS.md](AGENTS.md) before modifying source. Carry was developed with
the assistance of ChatGPT and Codex; the project retains upstream licensing,
attribution and versioned build information.

### Automatic llama.cpp expert cache
Compatible MoE GGUFs can use a budgeted GPU expert cache in the bundled llama.cpp route. Unsupported runtimes, insufficient memory and unsuccessful loads fall back to ordinary placement. The GPU cache does not apply to CPU-only, manual GPU placement, custom engines or Strata. `CARRY_MOE_CACHE=off` disables the trial for comparison. Physical GPU performance must be measured locally.


### CPU memory refit

With the bundled llama.cpp CPU route, a plan that just exceeds the normal 80%
budget can try smaller prompt batches (256/128 instead of 512) at the same
context, or on Qwen4 a supported lazy-embedding candidate. The original weights
and quantization are unchanged. Repacking is permitted only after a new
non-lazy resident memory estimate fits, with the existing headroom; the
candidate runs inside a verified no-swap memory-limited scope. The previous
planner and disk-backed non-repacked fallback remain available. On a failed
refit, Carry retries the normal plan once, with no replay of partial answers.
The CPU status says whether repacking is permitted or disabled. Not every
quantization has a repacking kernel on every CPU (IQ3_XS is not guaranteed to
benefit). Use `CARRY_CPU_REFIT=off` for like-for-like comparison. Measured
speed gains depend on hardware and model; lower prompt batches can reduce
prefill throughput. No CPU/VRAM quota, context ceiling or minimum was raised
or reduced.

## Runtime integration policy

Carry is an engine-independent offline agent and hardware orchestration layer.
Do not implement new inference kernels or model architectures in Carry.
Maintain the upstream-engine adapter, verified capability negotiation,
resource planning and agent workflow. An engine update is a new candidate:
validate its protocol, model support, context and memory behavior before
selection; keep earlier working versions available. Never infer compatibility
from an engine name or a successful compilation alone.

## Developer navigation

Open [SOURCE-MAP.md](SOURCE-MAP.md#source-tree) for the source tree, named functions and contract locations.
First-party source headers contain their own function trees. Run
`make source-map` after source edits, then run `make check`.
See [PACKAGING.md](PACKAGING.md#organize-local-build-output) for organizing
older generated release artifacts without deleting them.

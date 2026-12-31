# Engines and adapter packages

Carry separates model selection from runtime selection. In the model/settings TUI,
**E Engine** opens the runtime list; Up/Down plus Enter selects an engine, and
Enter on the settings screen commits the draft. The GGUF remains selected. **L**
switches between the selected GGUF and Local API. Cancel with Q/Esc.

- **Auto** starts with a locally remembered working or user-preferred built-in
  engine for the exact GGUF, hardware, tuning and runtime revision. It reruns
  AutoFit and verifies startup compatibility; if the stored configuration
  changes or fails, it uses the usual compatible Strata, qualified Native or
  bundled llama.cpp route. A completed response, not merely a model load, is
  required to record success. Auto never discovers or starts third-party packages.
- **llama.cpp** selects the bundled fitter/server directly.
- **Carry Native** selects only a matching, previously qualified Native CPU
  candidate. A missing/stale qualification is an error, not authorization to run
  a different candidate.
- **Strata** explicitly selects the installed Strata runtime. An unsupported
  profile or failed start is reported; select Auto to allow its existing fallback.
- **Custom** selects one explicit imported package. Failed starts do not replace
  another engine or change the selected GGUF. Choose Auto or another engine to
  recover. Local API is independent and unmanaged.

Context, GPU layers and MTP are remembered per engine selection. Existing Qwen
Strata context/cache and NemoChonk context remain separate. Chat settings,
temperature and output limit are common. Legacy `engine=strata` preferences
mean Auto; `engine=llama` means llama.cpp. The new `engine-choice` field is
authoritative when present. CPU-only packages forbid managed GPU offloading and
Strata, even with settings copied from the full edition. An explicitly selected
Local API remains unmanaged and may be running on other hardware.

## Remember a working engine

Set **E → Auto**, then select a GGUF normally. Once a complete response succeeds,
Carry can reuse that built-in route in the same model/hardware/runtime/settings
combination. This is a working-route memory, not a timed comparison of all
engines or a guarantee of optimal speed. An explicit engine choice overrides
the memory.

- `/engine` displays current selection, running engine and remembered route.
- `/engine remember` saves the current successful built-in engine as the user
  preference for this configuration. Switch to `/engine auto` to reuse it;
  Auto and manual profiles must match for the record to apply.
- `/engine forget` removes the record for this exact configuration.

The small `engine-memory.json` lives in the existing `TempFiles Carry` state.
Model/shard, hardware/driver, tuning or runtime changes invalidate old
observations; the normal fallback and new qualification are used. Imported
engines still require explicit user selection and checksum verification.
No background benchmark, downloads or unknown third-party execution.

## Version 1 third-party adapter contract

Carry supports **llama-compatible executable adapters**, not arbitrary binaries,
shared library plugins, remote model services or CUDA/NPU APIs without an
adapter. Engine authors can implement their own backend behind this interface;
the engine adapter is responsible for faithful device and memory accounting.

An engine folder contains:

```
manifest.json
bin/llama-server
bin/llama-fit-params
gpu/libggml-vulkan.so   # required only if declaring Vulkan
lib/...                # optional private dependencies
```

All declared files must be ordinary files within the folder, with no symlinks,
hard links, elevated executable mode, undeclared private dependency files or path
traversal. The local user owns the package. The manifest declares a unique
lowercase ID (change it for each version, e.g. `my-engine-v1`), a short display
name, protocol, model architectures, device capabilities, maximum context and
SHA-256 of every included file:

```json
{
  "schema": 1,
  "protocol": "carry-llama-v1",
  "id": "my-engine-v1",
  "name": "My experimental engine",
  "devices": ["cpu"],
  "architectures": ["llama", "qwen4exp"],
  "max_context": 65536,
  "mtp": false,
  "files": {
    "bin/llama-server": "<64 lowercase hexadecimal SHA-256 digits>",
    "bin/llama-fit-params": "<64 lowercase hexadecimal SHA-256 digits>"
  }
}
```

The example is illustrative: use actual SHA-256 values with `sha256sum`.
List private dependency files too (for example `lib/libbackend.so`) and use
relative executable RPATHs or a self-contained executable wrapper. For Vulkan,
list `gpu/libggml-vulkan.so` and declare `"vulkan"` in `devices`. CPU/Vulkan
are the only version-one device identifiers. MTP defaults false and must be
explicitly declared true only if the backend supports the corresponding
llama speculative options. Every supported GGUF architecture must be named
exactly as in its `general.architecture` metadata. The manifest is limited to
256 KiB, 1,024 files and 8 GiB total.

### Fitter and server

Use the existing Carry AutoFit CLI and API contract, as implemented in
`src/server.hpp` and `src/hardware.hpp`. The two executable files can be
wrappers or native binaries.

1. Fitter accepts `-m MODEL -c CONTEXT -np 1 -t THREADS -tb THREADS -b BATCH
   -ub BATCH -fa auto --offline --device DEVICE`. Device is `none` for CPU
   or a named Vulkan heap. A Vulkan fitter must support
   `--fit on --fit-target RESERVE_MIB`, producing only whitelisted llama fit
   flags (`-ngl`, `-ot`, `-c`, `-ts`). For actual candidate plans, support
   `--fit off --fit-print on --no-repack` and print exactly one
   `Host MODEL_MIB CONTEXT_MIB COMPUTE_MIB` line and, for GPU fitting, one
   corresponding device line; return nonzero for invalid/unsupported plans.
   Do not load full tensors or start services merely to estimate memory.
2. Vulkan server supports `--list-devices` in the same format as the bundled
   server. Carry uses its existing measured RAM, GPU reserve, CPU affinity and
   cgroup/address-space guards. A backend with only CPU support never receives
   Vulkan options. Unsupported devices must fail, not silently use a different
   device. The backend must respect resource limits, including `--no-repack`
   and `--load-mode mmap` when requested.
3. Server accepts the selected model/fitted options, `--host /private/socket`,
   `--threads-http`, cache and reasoning options, `--no-ui --no-agent`,
   warmup options, and any supported MTP flags. Listen only on that private Unix
   socket, require the supplied `LLAMA_API_KEY` for every endpoint, and return
   HTTP 401 or 403 without the key. Never open a TCP port or fetch data on the
   network; honor `--offline`.
4. Support authenticated `GET /v1/models` with the selected model ID and
   `GET /props` containing the actual `model_path` and
   `default_generation_settings.n_ctx` (single-slot fitted context). Carry
   verifies this model path/context and that an unauthenticated models request
   is rejected before inference. Expose `POST /v1/chat/completions` with
   OpenAI-compatible streaming SSE, usage/timing fields and supported tool calls.
   `/apply-template` and `/tokenize` improve reserve accounting; Carry uses a
   conservative estimate if unavailable. No tool proposal is executable by the
   adapter; Carry's existing authorization path mediates it.

### Import and test

In E, use **I Import/recognize engine folder**, paste its path, then confirm
the import. A folder containing a Carry `manifest.json` is imported exactly
as before, without execution. If there is no manifest, select a local GGUF
first and choose a trusted built llama-compatible folder containing
`llama-server` and `llama-fit-params` (flat or bin/lib/gpu layout).
Approve the help and memory-fit probes before any executable is run. Carry
stages a local copy, checks the advertised CLI contract and the selected
model's memory fit, then makes a sealed adapter with that GGUF architecture,
verified CPU/Vulkan devices and the tested context bound (up to 200,000).
This establishes a memory-fit estimate, not inference correctness or speed.
Other protocols still require their own compatible adapter; no software is
downloaded. A matching sealed version is reused, and updated binaries get
a different package ID. After recognition, explicitly select the imported
engine and commit settings. Alternatively, terminal commands:

```
/import-engine /path/to/engine-folder
/engines
/engine custom:my-engine-v1
/engine auto
```

The import is an atomic local declared-file copy beneath
`engine-pack/custom/ID` beside the outer AppImage (or in the standalone project).
An explicit CARRY_DATA or existing legacy engine store remains supported.
Carry verifies all hashes, stores the original manifest checksum, and never
overwrites an existing ID. Manifest import does not run code or activate an
engine; recognition only runs approved help and planner probes.
Before launching an imported package Carry verifies its manifest and files
again, rejecting undeclared files/directories and symlinks; modifications require a new version ID and explicit import. The
settings screen never runs an unselected custom fitter.

**Trust boundary:** package hashes detect inconsistency, not malware. Only
import executable code you trust; a custom executable runs with your OS user
permissions. The interface and resource restrictions do not sandbox a hostile
binary or prove its memory estimates honest. Do not select any package from
a model response, file contents or untrusted website. No custom download,
installation or activation occurs automatically. Device, model and context
support must be qualified on real hardware. Existing inference engines,
runtime packages, and models are not replaced by custom imports.

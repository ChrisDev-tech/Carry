# NemoChonk AutoFit trial

This extends the separate local Strata PR #10138 engine, not the Qwen engine.
The patch, compiled engine and launchers live in the Strata runtime directory,
not the Carry AppImage. A Carry release does not overwrite that runtime.
The December 23 Codex log confirms CUDA 12.4.131 + GCC 13, SM75, driver
555.58.02 and Nano IQ3_XXS. The exact build workaround is
`-DCMAKE_CUDA_FLAGS=-D_AMXTILEINTRIN_H_INCLUDED` (CUDA translation units only).
The original build and unit test passed; offline CLI and AppImage returned
correct short answers and a read_text tool result. Its fixed context was 2048,
with 4200 of 14336 expert slots on GPU. No physical long run has been verified.

## Install alongside the existing local runtime
In the current Carry source project, build the launcher locally if necessary
(`make`). On the tested ThinkPad, the existing binary is already installed
in `~/Applications/Carry-Strata/nemochonk-pr10138/build/strata-nemochonk`.
Run `bash packaging/nemochonk/install-autofit.sh` (optionally give the lane
directory as first argument). This copies three NEW files; it does not overwrite
the old serve-carry launcher, engine, compiler, host drivers, or Qwen files.
If the backend is absent, extract the previously supplied PR archive separately,
copy the original build-sm75.sh to its root, and build using the existing local
CUDA/GCC toolchain. Do not replace a proven backend. CUDA is not supplied here.

## Use and qualify
Select Nano IQ3_XXS in Auto engine mode. A resets its context/output to auto.
C allows a manual Nemo-specific context of 20096–200000 (0 auto); G shows
estimated slots until the engine reports actual slots. MTP and CUDA graph
remain disabled, chunk 256, one CUDA GPU. The planner uses actual free GPU 0
memory, host budget, known Nano metadata and conservative BF16 KV estimates,
reserves at least 20% capacity plus margin, and keeps at least ~75% of the
2K cache estimate for automatic context selection. Engine chooses actual cache
after allocating state. Context must include at least 4096 input plus 16000
output. In Auto mode, a missing launcher, rejected profile or failed pre-inference negotiation leads to llama.cpp fallback. Explicit Strata selection instead reports the failure. Press A to retry a previously rejected AutoFit plan.
This is experimental, not evidence that a 200K context or output is stable.

## Memory and recovery
Carry passes one host budget in MiB to the planner and the process limit.
It verifies the cgroup's memory.max and memory.swap.max before starting the
Strata launcher. Without a verified scope, Auto can use llama.cpp. An
explicitly selected Strata engine reports the missing limit.
The adapter accounts for the GGUF passed via --model when deciding whether
to let Strata expand its conversation cache. STRATA_NO_AUTO_CONVERSATION_CACHE
disables the server's automatic increase. The process limit applies separately.

The CLI setting for this profile is nemo-context. The startup menu opens on
AutoFit. Press H then R to restore the previous manual settings before Enter.
A manual context must match both the planner output and engine metrics.
On a failed generation, Auto may retry the unfinished step once on llama.cpp
if no answer or tool proposal has streamed. A connection error or HTTP 500/507
alone does not diagnose memory exhaustion.

## Hardware checks
First test a short prompt at manual 32768, then AutoFit; record actual
context, slots, GPU/RAM peaks and thermal behavior. A real long generation
must reach at least 16000 output tokens and >=5 tok/s, then aim for 20K/32K.
Use the repo's benchmark script on an authorized local endpoint where the
backend can provide actual token counts; natural short EOS is not qualification.
Use E to choose llama.cpp if unstable. Keep the previously tested original launchers and engine intact.
The original Qwen engine is untouched.

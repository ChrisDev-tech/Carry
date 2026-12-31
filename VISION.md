# Vision (optional)

Vision is OFF by default. It reuses the already present llama.cpp
multimodal runtime; no OCR service, desktop capture, second AI or GPU
dependency is added to Carry.

## Select and use a local multimodal model

1. Select the local vision-capable GGUF, then choose **Auto** or **llama.cpp**
   with E. A matching local multimodal projector (`mmproj.gguf`) is required
   for this managed vision route; not every GGUF has visual input support.
2. Press **V**. If the selected model has no matching projector configured,
   enter its exact local pathname. Enter saves the setting. The projector
   association is stored per GGUF. You can also use:
   ```
   /projector "/path/to/matching-mmproj.gguf"
   /vision on
   ```
3. In the terminal, ask a question about a local image:
   ```
   /image "/home/user/Pictures/screenshot.png" What is shown in this image?
   ```
   PNG/JPEG only, at most 4 MiB and 4 megapixels. Larger pictures must be
   resized locally. Quote paths containing spaces. No remote image URLs,
   clipboard scrapes, filesystem browsing by the model or screenshots are
   performed by the image command.
4. `/vision off` (or V in the TUI) restores the normal text-only route;
   the next model startup omits the projector.

While Vision is ON, the managed Auto route deliberately uses the bundled
llama.cpp server instead of Strata or a qualified Native candidate. Explicit
Strata, Native and custom-adapter routes are currently text-only. Normal
language-model GPU offloading can still be used with llama.cpp; the visual
projector runs on CPU and has a conservative additional RAM reserve inside
the existing 80% budget. MTP is disabled while Vision is enabled. No second
model server runs concurrently. Vision does not require the separate
projector while using an already configured, explicitly chosen Local API:
that server must report actual image-input capability through its metadata.
Carry cannot guarantee that an independently managed local API is air-gapped.

An image question is a bounded, single visual analysis with no agent tools
and a short response budget (up to 2,048 output tokens on the managed route,
512 on an unmanaged API). This is separate from the ordinary text 16K/20K/32K
targets. Image pixels are never persisted to chat checkpoints or settings.
Small visual models may use 4K/8K diagnostic context while Vision is ON; this does not change the normal agent AutoFit minimum or establish long-run qualification. The resulting visual observation may be discussed in the conversation,
but is untrusted data and cannot grant authority or initiate tool actions.

## Validation

The previously delivered Carry CPU AppImage (pinned llama.cpp revision
ef5421c58de4dc8a16d43b920701f5e83589621c) already contains libmtmd and supports
the required local projector options. Actual CPU inference was performed
with the open Apache-2.0 SmolVLM-256M-Instruct Q8_0 and its matching Q8_0
projector from ggml-org. The new Carry client, connected to that real local
server, correctly described separate red and blue PNG test images and a red JPEG selected from a path containing a space. This proves
real local multimodal functionality, not support in the user's Qwen or
NemoChonk model. The real runtime used TCP loopback because this cloud
environment disallows private Unix socket creation. The managed-route
mock verifies projector launch arguments and safe rejection of missing
projectors; real managed GPU/CPU inference is still a local Parrot test.

Official references:
- https://github.com/ggml-org/llama.cpp/blob/ef5421c58de4dc8a16d43b920701f5e83589621c/tools/server/README.md
- https://github.com/ggml-org/llama.cpp/blob/ef5421c58de4dc8a16d43b920701f5e83589621c/tools/mtmd/README.md
- https://huggingface.co/ggml-org/SmolVLM-256M-Instruct-GGUF

No vision GGUF or projector is bundled or downloaded automatically by Carry.

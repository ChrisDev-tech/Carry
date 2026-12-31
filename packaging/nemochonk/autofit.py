"""Conservative AutoFit for the locally tested Nano IQ3_XXS, not a GPU qualification."""
import subprocess
import sys
from pathlib import Path

MIB = 1024**2
# P15 smoke run: dense 2.26 GiB, KV/scratch 0.13 GiB at 2048 tokens,
# 4200 experts / 9.42 GiB. Keep additional fixed and per-token headroom.
# nc_engine.cu: 8 DSA layers * (2 * 256 * 2 + 128 * 2) + index scratch.
FIXED = 3072
PER_TOKEN = 16 * 1024
EXPERT_BYTES = 2500000
EXPERTS = 28 * 512
WINDOWS = (200000, 131072, 98304, 65536, 49152, 32768, 24096, 20480, 20096)

def choose(total, free, ram_budget, model_mib, trained, requested=0):
    """Fit context and estimated cache slots within 80% hardware budgets; never below 16K output."""
    if not 30*1024 <= model_mib <= 45*1024 or not 0 < free <= total or trained < 20096:
        raise ValueError("Unsupported Nano memory profile")
    reserve = max(3584, (total + 4)//5 + 192)
    available = (free - reserve - FIXED)*MIB
    def slots(ctx):
        return min(EXPERTS, max(0, (available - ctx*PER_TOKEN)//EXPERT_BYTES)//28*28)
    floor = max(28, slots(2048)*3//4)
    if requested and not 20096 <= requested <= min(trained, 200000):
        raise ValueError("NemoChonk context must be 20096..200000 and within GGUF limit")
    top = min(trained, 200000)
    for ctx in (requested,) if requested else tuple(dict.fromkeys([top]+[n for n in WINDOWS if n < top])):
        possible = slots(ctx)
        if possible >= (28 if requested else floor) and model_mib + 3072 + (ctx*PER_TOKEN+MIB-1)//MIB <= ram_budget:
            return ctx, possible, reserve
    raise ValueError("No NemoChonk plan fits the RAM/VRAM budget and minimum output")

def plan(model, requested, budget):
    """Validate metadata for tested Nano profile; query CUDA GPU 0 without loading weights."""
    runtime = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(runtime/'src/terminal/tools'))
    from gguf_reader import GGUFFile
    model = Path(model).resolve(strict=True)
    metadata = GGUFFile(str(model)).metadata
    if (metadata.get('general.architecture') != 'nemochonk' or
        metadata.get('nemochonk.expert_count') != 512 or
        metadata.get('general.file_type') != 23 or metadata.get('split.count', 1) != 1 or
        int(metadata.get('nemochonk.block_count', 0)) - int(metadata.get('nemochonk.nextn_predict_layers', 0)) != 40 or
        metadata.get('nemochonk.embedding_length') != 3072 or
        metadata.get('nemochonk.attention.key_length', 256) != 256 or
        metadata.get('nemochonk.attention.indexer.key_length', 128) != 128 or
        sum(1 for n in metadata.get('nemochonk.attention.head_count_kv', [])[:40] if n > 0) != 8 or
        sum(1 for n in metadata.get('nemochonk.expert_feed_forward_length', [])[:40] if n > 0) != 28):
        raise ValueError("Unverified NemoChonk shape/quantization; use llama.cpp")
    info = subprocess.check_output(['/usr/bin/nvidia-smi','-i','0','--query-gpu=memory.total,memory.free,compute_cap',
                                    '--format=csv,noheader,nounits'], text=True, timeout=7)
    total, free, capability = info.strip().split(',')
    if float(capability) < 7.5:
        raise ValueError("NemoChonk CUDA profile requires SM75 or newer")
    return choose(int(total), int(free), budget, (model.stat().st_size+MIB-1)//MIB,
                  int(metadata.get('nemochonk.context_length', 0)), requested)

if __name__ == '__main__':
    try:
        model, window, budget = sys.argv[1:]
        print(*plan(model, int(window), int(budget)))
    except (ValueError, TypeError, KeyError, ImportError, OSError, subprocess.SubprocessError) as error:
        print('-1 0 0', str(error))

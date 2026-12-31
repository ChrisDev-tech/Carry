"""Start the local PR backend through Strata's authenticated OpenAI endpoint."""
import json
import os
from pathlib import Path
import sys
import tempfile

lane = Path(__file__).resolve().parent
runtime = lane.parent
tools = runtime / 'src/terminal/tools'
sys.path.insert(0, str(tools))

from gguf_reader import GGUFFile
from nemochonk_tokenizer import _write_dir, bundled_template

ready, model, base, name = sys.argv[1:]
model = Path(model).resolve(strict=True)
base = Path(base)
m = GGUFFile(str(model)).metadata
if (m.get('general.architecture') != 'nemochonk' or
        m.get('nemochonk.expert_count') != 512 or m.get('split.count', 1) != 1):
    raise SystemExit('Deze NemoChonk-proef vereist één GGUF met 512 experts.')
if m.get('tokenizer.ggml.pre') != 'tekken-num3':
    raise SystemExit('Verwacht een ingebouwde Tekken v15-tokenizer.')
window = int(os.environ['CONTEXT'])
reserve = int(os.environ['CARRY_STRATA_RESERVE'])
threads = int(os.environ['CARRY_NEMO_THREADS'])
if not 20096 <= window <= min(200000, int(m['nemochonk.context_length'])) or reserve < 3584 or threads < 1:
    raise SystemExit('Invalid AutoFit profile')
tokens = m['tokenizer.ggml.tokens']
merges = m['tokenizer.ggml.merges']
types = m['tokenizer.ggml.token_type']
if len(tokens) != len(types) or len(tokens) != len(set(tokens)):
    raise SystemExit('De vocabulaire in deze GGUF is ongeldig.')
# Serve adds Mistral's message and tool tags using the included template.
with tempfile.TemporaryDirectory(prefix='.nemochonk-', dir=base) as work:
    private = Path(work)
    tokenizer = private / 'tokenizer'
    _write_dir(tokenizer, tokens, merges, types, bundled_template(), model.name,
               m['tokenizer.ggml.bos_token_id'], m['tokenizer.ggml.eos_token_id'],
               m.get('tokenizer.ggml.padding_token_id'))
    cfg = dict(exe=str(lane / 'build/strata-nemochonk'),
               args=['--model', str(model), '--ctx', str(window), '--chunk', '256',
                     '--vram-reserve-gb', str(reserve/1024), '--cpu-threads', str(threads),
                     '--gpu-ids', '0', '--gpus', '1', '--mtp', '0', '--cuda-graph', '0'],
               gpu=[0], backend='cuda', arch='nemochonk', tokenizer=str(tokenizer),
               mtp=False, model_name=name, log=str(base / 'nemochonk-engine.log'))
    config = private / 'config.json'
    config.write_text(json.dumps(cfg), encoding='utf-8')
    server = runtime / 'src/terminal/serve/server.py'
    sys.argv = [str(server), '--engine', 'strata', '--config', str(config), '--host',
                '127.0.0.1', '--port', '0', '--parallel', '1', '--offline',
                '--ready-file', ready]
    import runpy
    sys.path.insert(0, str(server.parent))
    runpy.run_path(str(server), run_name='__main__')

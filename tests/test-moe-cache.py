"""Exercise the real Carry entry point with isolated GPU, fitter and server fixtures (no GPU required)."""
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
FITTER=r'''#!/usr/bin/python3
import os,sys
mode=os.environ['CACHE_TEST_MODE']
args=sys.argv[1:]
assert '--offline' in args
if mode=='tiny':
    assert args[args.index('--device')+1]=='none' and args[args.index('-ngl')+1]=='0'
    assert '--fit-print' in args
if '--fit-print' not in args:
    print('-ngl 8 -ot blk.0.ffn_gate_exps.weight=CPU');sys.exit(0)
print('Host 400 20 30')
if args[args.index('--device')+1]!='none':
    print('Vulkan0', 100000 if mode=='low' and '--cpu-moe' in args else 300, 10, 10)
'''
SERVER=r'''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
from socketserver import UnixStreamServer
from http.server import BaseHTTPRequestHandler
mode=os.environ['CACHE_TEST_MODE'];args=sys.argv[1:]
if '--list-devices' in args:
    total={'tiny':2047,'threshold':2048}.get(mode,4096)
    print(f'Vulkan0: Fixture GPU ({total} MiB, {total} MiB free)');sys.exit(0)
if '--help' in args:
    print('--cpu-moe --moe-cache-fit --moe-cache-mib' if mode!='missing' else '--cpu-moe');sys.exit(0)
with open('launches.jsonl','a') as f:f.write(json.dumps(args)+'\n')
cache='--moe-cache-fit' in args
if cache:
    assert '--cpu-moe' in args and '--offline' in args and '--fit' in args
    size=int(args[args.index('--moe-cache-mib')+1]);assert 1024<=size<4096
    assert args[args.index('-c')+1]=='32768'
    assert args[args.index('--load-mode')+1]=='mmap'
    assert '--fit-target' in args and args[args.index('-ot')+1]=='per_layer_token_embd=CPU'
if mode=='fail' and cache or os.getenv('CACHE_TEST_NO_UNIX')=='1':sys.exit(7)
if cache and mode!='silent':print('init: Vulkan0 MoE cache size = 1024.00 MiB for 3000 MiB of host experts',file=sys.stderr,flush=True)
path=args[args.index('--host')+1]
class Handler(BaseHTTPRequestHandler):
    def address_string(self):return 'local'
    def log_message(self,*a):pass
    def reply(self,data):
        assert self.headers['Authorization']=='Bearer '+os.environ['LLAMA_API_KEY']
        self.send_response(200);self.end_headers();self.wfile.write(data)
    def do_GET(self):self.reply(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        if self.path=='/apply-template':return self.reply(b'{"prompt":"test"}')
        if self.path=='/tokenize':return self.reply(b'{"tokens":[1,2,3]}')
        self.reply(b'data: {"choices":[{"delta":{"content":"CACHE_OK"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
UnixStreamServer(path,Handler).serve_forever()
'''

def gguf(path, moe):
    """Write GGUF metadata only; no real inference tensors are needed by fixtures."""
    def st(b):return struct.pack('<Q',len(b))+b
    fields=[st(b'general.architecture')+struct.pack('<I',8)+st(b'qwen4exp'),
            st(b'qwen4exp.context_length')+struct.pack('<II',4,65536)]
    if moe:fields.append(st(b'qwen4exp.expert_count')+struct.pack('<II',4,256))
    path.write_bytes(struct.pack('<4sIQQ',b'GGUF',3,0,len(fields))+b''.join(fields))

with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp);data=work/'data';runtime=work/'runtime';gpu=work/'gpu'
    data.mkdir();runtime.mkdir();gpu.mkdir();(gpu/'libggml-vulkan.so').touch()
    exe=work/'Carry';shutil.copy2(ROOT/'Carry',exe)
    env=dict(os.environ,HOME=tmp,CARRY_DATA=str(data),CACHE_TEST_MODE='supported')
    env.pop('CARRY_MOE_CACHE',None)
    for name,value in [('llama-fit-params',FITTER),('llama-server',SERVER)]:
        f=runtime/name;f.write_text(value);f.chmod(0o700)
    try:
        with socket.socket(socket.AF_UNIX) as s:s.bind(str(work/'probe.sock'))
        (work/'probe.sock').unlink();has_unix=True
    except OSError:
        has_unix=False;env['CACHE_TEST_NO_UNIX']='1'
    def run(mode,moe=True,cpu=False,off=False):
        """Start Carry in a fresh session and return the actual child argument history."""
        gguf(data/'test.gguf',moe)
        (data/'carry.settings').write_text('"test.gguf"\nengine-choice=llama\ncontext=32768\nlayers='+('0' if cpu else '-1')+'\n')
        log=work/'launches.jsonl';log.unlink(missing_ok=True)
        current=dict(env,CACHE_TEST_MODE=mode)
        if off:current['CARRY_MOE_CACHE']='off'
        r=subprocess.run([exe,'hello'],cwd=work,env=current,capture_output=True,text=True,timeout=30)
        assert r.returncode==(0 if has_unix else 1),(r.stdout,r.stderr)
        assert log.exists(),r.stderr
        args=[json.loads(x) for x in log.read_text().splitlines()]
        if has_unix:assert 'CACHE_OK' in r.stdout
        return args,r
    def cached(args):return '--moe-cache-fit' in args
    args,r=run('tiny')
    assert not cached(args[0]) and args[0][args[0].index('--device')+1]=='none' and 'below 2048 MiB' in r.stderr
    args,r=run('threshold',moe=False)
    assert args[0][args[0].index('--device')+1]=='Vulkan0'
    args,r=run('supported');assert cached(args[0]),(args,r.stderr)
    if has_unix:assert 'MoE expert cache ON' in r.stderr
    args,r=run('fail');assert cached(args[0]) and not cached(args[1]),(args,r.stderr)
    assert args[1][args[1].index('--device')+1]=='Vulkan0'
    assert 'MoE expert cache OFF' in r.stderr
    if has_unix:
        args,r=run('silent');assert cached(args[0]) and not cached(args[1]),(args,r.stderr)
        assert 'MoE expert cache OFF' in r.stderr and 'MoE expert cache ON' not in r.stderr
    for mode,moe,cpu,off in [('low',True,False,False),('missing',True,False,False),('supported',False,False,False),('supported',True,True,False),('supported',True,False,True)]:
        args,r=run(mode,moe,cpu,off);assert not any(map(cached,args)),(args,r.stderr)
        if not cpu:assert args[0][args[0].index('--device')+1]=='Vulkan0'
    print('PASS: expert cache capability, fixed VRAM budget, low-VRAM/unsupported/CPU/dense OFF, and same-GPU fallback.'+(' Authenticated response verified.' if has_unix else ' AF_UNIX blocked here; launch and fallback verified.'))

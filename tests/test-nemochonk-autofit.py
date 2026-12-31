"""NemoChonk budget checks and actual Carry-to-launcher protocol without CUDA."""
from pathlib import Path
import tempfile, os, sys, struct, subprocess, json, importlib.util, shutil
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nemo_fit',root/'packaging/nemochonk/autofit.py')
fit=importlib.util.module_from_spec(spec);spec.loader.exec_module(fit)
p15=fit.choose(16384,15934,48000,37000,1048576)
assert 20096<=p15[0]<=200000 and p15[1]>0 and p15[2]>=3584,p15
assert fit.choose(24576,24000,100000,37000,1048576)[0]==200000
assert fit.choose(16384,15934,48000,37000,1048576,32768)[0]==32768
for args in [(16384,15934,16000,37000,1048576),(16384,6500,48000,37000,1048576),
             (16384,15934,48000,37000,16384),(16384,15934,48000,37000,1048576,2048)]:
    try: fit.choose(*args)
    except ValueError: pass
    else: raise AssertionError(args)
print('PASS: NemoChonk 80% budget, min output, manual context and 200K ceiling; P15 estimate', p15)
def st(s):return struct.pack('<Q',len(s))+s
with tempfile.TemporaryDirectory() as d:
    home=Path(d);data=home/'data';data.mkdir()
    # Runtime lookup is relative to /proc/self/exe, not HOME or cwd.
    exe=home/'Carry';shutil.copy2(root/'Carry',exe)
    runtime=home/'runtime';runtime.mkdir()
    model=data/'nano.gguf'
    model.write_bytes(struct.pack('<4sIQQ',b'GGUF',3,0,3)+st(b'general.architecture')+struct.pack('<I',8)+st(b'nemochonk')+st(b'nemochonk.expert_count')+struct.pack('<II',4,512)+st(b'nemochonk.context_length')+struct.pack('<II',4,1048576))
    rt=home/'Applications/Carry-Strata';lane=rt/'nemochonk-pr10138'
    for f in ('serve.sh','build/strata','env/bin/python','autofit.py','strata_profile.py','logs/.keep','nemochonk-pr10138/build/strata-nemochonk','nemochonk-pr10138/serve-autofit.py'):
        p=rt/f;p.parent.mkdir(parents=True,exist_ok=True)
        if f=='env/bin/python':p.symlink_to(sys.executable)
        else:p.write_text('#!/bin/sh\nexit 1\n');p.chmod(0o700)
    # Never invoke the real Qwen planner for a NemoChonk file.
    (lane/'autofit.py').write_text("import sys\nassert sys.argv[1].endswith('nano.gguf')\nprint(int(sys.argv[2]) or 65536, 4200, 3584)\n")
    (lane/'serve-autofit.sh').write_text("""#!/usr/bin/python3
import os,json,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
_,_,ready,model,base,name=sys.argv
window=int(os.environ['CONTEXT'])
failure=os.environ.get('FIXTURE_FAILURE')
assert os.environ['CARRY_STRATA_RESERVE']=='3584'
assert int(os.environ['CARRY_NEMO_THREADS'])>=1
assert os.environ['STRATA_API_KEY']
assert os.environ['EXPERT_CACHE']=='auto'
group=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().split('0::/',1)[1].splitlines()[0]
assert (group/'memory.swap.max').read_text().strip()=='0'
Path('nemo-cap').write_text((group/'memory.max').read_text())
class H(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path=='/metrics':Path('nemo-metrics').touch()
  self.send_response(200);self.end_headers()
  self.wfile.write(json.dumps({'engine':{'max_context':window,'expert_slots':4200}} if self.path=='/metrics' else {'data':[{'id':name}]}).encode())
 def do_POST(self):
  Path('nemo-inference').touch()
  body=json.loads(self.rfile.read(int(self.headers['content-length'])))
  assert 20000<body['max_tokens']<=window-4096
  self.send_response(500 if failure else 200);self.end_headers()
  if failure=='empty':return
  self.wfile.write(b'data: {"choices":[{"delta":{"content":"NEMO_OK"}}]}\\n\\ndata: [DONE]\\n\\n')
server=HTTPServer(('127.0.0.1',0),H)
Path(ready).write_text(json.dumps({'pid':os.getpid(),'bound_port':server.server_port}))
server.serve_forever()
""");(lane/'serve-autofit.sh').chmod(0o700)
    settings=data/'carry.settings'
    env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM='xterm')
    for requested in (0,32768):
        for marker in ('nemo-metrics','nemo-inference'):(home/marker).unlink(missing_ok=True)
        settings.write_text(f'"{model}"\nengine=strata\nstrata-context=20480\nstrata-cache=2600\nnemo-context={requested}\n')
        p=subprocess.run([exe,'test'],cwd=d,env=env,text=True,capture_output=True,timeout=15)
        assert p.returncode==0 and 'NEMO_OK' in p.stdout and f'context {requested or 65536}' in p.stderr,(p.stdout,p.stderr)
        cap=int((home/'nemo-cap').read_text())
        assert cap>0 and f'RAM cap {cap//2**20} MiB (80%, no swap)' in p.stderr,p.stderr
        assert 'Strata NemoChonk' in p.stderr and 'context 20480' not in p.stderr
        assert (home/'nemo-metrics').exists() and (home/'nemo-inference').exists()
    # A launcher cannot quietly turn a manual 32K request back into AutoFit.
    planner=lane/'autofit.py'
    source=planner.read_text()
    planner.write_text('print(131072, 4200, 3584)\n')
    (home/'nemo-inference').unlink()
    mismatch=subprocess.run([exe,'test'],cwd=d,env=env,text=True,capture_output=True,timeout=15)
    assert 'planner changed the requested context' in mismatch.stderr,mismatch.stderr
    assert not (home/'nemo-inference').exists()
    planner.write_text(source)
    # TUI: independent manual context and reset while preserving the Qwen profile.
    import pexpect
    c=pexpect.spawn(str(exe),['--config'],cwd=d,env=env,encoding='utf8',timeout=12,dimensions=(26,120))
    try:
        c.expect_exact('Strata NemoChonk')
        c.send('a\n');c.expect_exact('Carry > ')
        assert 'nemo-context=' not in settings.read_text()
        assert 'strata-context=20480' in settings.read_text() and 'strata-cache=2600' in settings.read_text()
        c.sendline('/model');c.expect_exact('Strata NemoChonk')
        c.send('c49152\n\n');c.expect_exact('Carry > ')
        assert 'nemo-context=49152' in settings.read_text()
        c.sendline('/exit');c.expect(pexpect.EOF)
    finally:c.close(force=True)
    # A fresh startup returns only the active Nemo route to AutoFit; its last manual
    # context remains restorable and the inactive Qwen profile is unchanged.
    for restore in (False,True):
        c=pexpect.spawn(str(exe),['--config'],cwd=d,env=env,encoding='utf8',timeout=12,dimensions=(26,120))
        try:
            c.expect_exact("H Settings [Show]")
            if restore:c.send('hr')
            c.send('\n');c.expect_exact('Carry > ')
            saved=settings.read_text()
            assert ('nemo-context=49152' in saved)==restore,saved
            assert 'last-fit=strata:nemo 49152 0 25 0' in saved,saved
            assert 'strata-context=20480' in saved and 'strata-cache=2600' in saved,saved
            c.sendline('/exit');c.expect(pexpect.EOF)
        finally:c.close(force=True)
    # A launcher reporting the old 2K context must not receive inference.
    # Isolate llama.cpp alongside the copy of Carry: never load real model tensors.
    fitter=runtime/'llama-fit-params'
    fitter.write_text("""#!/usr/bin/python3
import sys
from pathlib import Path
assert '--offline' in sys.argv and '--no-repack' in sys.argv
assert sys.argv[sys.argv.index('--device')+1]=='none'
assert sys.argv[sys.argv.index('-c')+1]=='32768'
assert Path(sys.argv[sys.argv.index('-m')+1]).resolve()==Path('data/nano.gguf').resolve()
with open('llama-fit','a') as f:f.write('X')
print('Host 400 20 30')
""")
    fallback=runtime/'llama-server'
    fallback.write_text("""#!/usr/bin/python3
import json, os, sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer

assert '--offline' in sys.argv and '--port' not in sys.argv
if os.environ.get('FIXTURE_NO_SCOPE'):
    import resource
    soft,hard=resource.getrlimit(resource.RLIMIT_AS)
    assert 0<soft==hard
else:
    group=Path('/sys/fs/cgroup')/Path('/proc/self/cgroup').read_text().split('0::/',1)[1].splitlines()[0]
    assert int((group/'memory.max').read_text())>0 and (group/'memory.swap.max').read_text().strip()=='0'
assert sys.argv[sys.argv.index('-c')+1]=='32768'
assert sys.argv[sys.argv.index('--device')+1]=='none'
assert Path(sys.argv[sys.argv.index('-m')+1]).resolve()==Path('data/nano.gguf').resolve()
path=Path(sys.argv[sys.argv.index('--host')+1])
assert path.suffix=='.sock' and path.parent.stat().st_mode & 0o077==0
Path('llama-endpoint').write_text(str(path))
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def authenticated(self):
        assert self.headers['Authorization']=='Bearer '+os.environ['LLAMA_API_KEY']
    def reply(self, body):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        self.authenticated()
        assert self.path=='/v1/models'
        Path('llama-model').touch()
        self.reply(b'{"data":[{"id":"local"}]}')
    def do_POST(self):
        self.authenticated()
        req=json.loads(self.rfile.read(int(self.headers['content-length'])))
        if self.path=='/apply-template':
            self.reply(b'{"prompt":"test"}')
        elif self.path=='/tokenize':
            self.reply(b'{"tokens":[1,2,3]}')
        else:
            assert self.path=='/v1/chat/completions'
            assert req['model']=='local'
            assert 'strata_min_completion_tokens' not in req
            assert req['max_tokens']==32768-4096
            with open('llama-inference','a') as f:f.write('X')
            self.reply(b'data: {"choices":[{"delta":{"content":"LLAMA_FALLBACK_OK"}}]}\\n\\ndata: [DONE]\\n\\n')
UnixStreamServer(str(path),Handler).serve_forever()
""")
    for f in (fitter,fallback):f.chmod(0o700)
    # Force CPU-only mock fitting; retain the independently configured Nemo/Qwen profiles.
    settings.write_text('\n'.join(line for line in settings.read_text().splitlines()
                                  if not line.startswith(('context=','layers=','engine-profile=auto ')))+'\ncontext=32768\nlayers=0\nengine-profile=auto 32768 0 0\n')
    for marker in ('nemo-metrics','nemo-inference'):(home/marker).unlink(missing_ok=True)
    launcher=lane/'serve-autofit.sh'
    launcher_source=launcher.read_text()
    launcher.write_text(launcher_source.replace("'max_context':window","'max_context':2048").replace("body=json.loads", "raise AssertionError('must not generate on mismatch')\n  body=json.loads"))
    bad=subprocess.run([exe,'test'],cwd=d,env=env,text=True,capture_output=True,timeout=20)
    assert 'Falling back to llama.cpp' in bad.stderr and 'NEMO_OK' not in bad.stdout,(bad.stdout,bad.stderr)
    assert (home/'nemo-metrics').exists(),(bad.stdout,bad.stderr)
    assert not (home/'nemo-inference').exists(),(bad.stdout,bad.stderr)
    assert bad.returncode==0 and 'LLAMA_FALLBACK_OK' in bad.stdout,(bad.stdout,bad.stderr)
    assert (home/'llama-fit').read_text()=='X'
    assert (home/'llama-model').exists()
    assert (home/'llama-inference').read_text()=='X'
    assert not Path((home/'llama-endpoint').read_text()).parent.exists()

    # Even on HTTP 500, once a response fragment is visible we must not replay it.
    launcher.write_text(launcher_source)
    (home/'llama-inference').unlink()
    partial=subprocess.run([exe,'test'],cwd=d,env=dict(env,FIXTURE_FAILURE='partial'),text=True,capture_output=True,timeout=15)
    assert partial.returncode!=0 and 'HTTP 500' in partial.stderr and 'NEMO_OK' in partial.stdout,partial.stderr
    assert not (home/'llama-inference').exists()

    # Verify a second question after failover uses the new ID and a clean request schema.
    env['FIXTURE_FAILURE']='empty'
    stopped=subprocess.run([exe],input='test\nfollow up\n/exit\n',cwd=d,env=env,text=True,capture_output=True,timeout=30)
    assert stopped.returncode==0 and stopped.stdout.count('LLAMA_FALLBACK_OK')==2,(stopped.stdout,stopped.stderr)
    assert 'HTTP 500' in stopped.stderr and 'continuing this uncommitted step on llama.cpp' in stopped.stderr,stopped.stderr
    assert (home/'nemo-inference').exists() and (home/'llama-inference').read_text()=='XX'
    assert not Path((home/'llama-endpoint').read_text()).parent.exists()

    # Pinning Strata must prevent a silent switch, even when Auto remembers a working fallback.
    saved=settings.read_text()
    settings.write_text(saved+'engine-choice=strata\n')
    pinned=subprocess.run([exe,'test'],cwd=d,env=env,text=True,capture_output=True,timeout=15)
    assert pinned.returncode!=0 and 'HTTP 500' in pinned.stderr and 'Select Auto' in pinned.stderr,pinned.stderr
    assert (home/'llama-inference').read_text()=='XX'
    # Simulate an unavailable systemd user bus without modifying the host.
    plain=dict(env,FIXTURE_NO_SCOPE='1',DBUS_SESSION_BUS_ADDRESS='unix:path='+d+'/missing-bus',XDG_RUNTIME_DIR=d+'/missing-run')
    (home/'nemo-metrics').unlink()
    pinned=subprocess.run([exe,'test'],cwd=d,env=plain,text=True,capture_output=True,timeout=15)
    assert pinned.returncode!=0 and 'verified no-swap' in pinned.stderr,pinned.stderr
    assert not (home/'nemo-metrics').exists()
    settings.write_text(saved)
    (data/'engine-memory.json').unlink(missing_ok=True)
    automatic=subprocess.run([exe,'test'],cwd=d,env=plain,text=True,capture_output=True,timeout=15)
    assert 'verified no-swap' in automatic.stderr and 'LLAMA_FALLBACK_OK' in automatic.stdout,automatic.stderr
    assert (home/'llama-inference').read_text()=='XXX' and not (home/'nemo-metrics').exists()

print('PASS: NemoChonk cap, manual and AutoFit context, derived output and separate Qwen settings.')
print('PASS: fallback across turns, explicit Strata errors and missing scope before model loading.')

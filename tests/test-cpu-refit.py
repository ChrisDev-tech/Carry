"""Real launcher regression: an unsuccessful CPU refit returns to standard AutoFit."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
FITTER=r'''#!/usr/bin/python3
import json,sys
args=sys.argv[1:]
assert '--no-repack' in args and '--offline' in args
assert args[args.index('--device')+1]=='none'
with open('fit-log','a') as f:f.write(json.dumps(args)+'\n')
ctx=int(args[args.index('-c')+1]);batch=int(args[args.index('-b')+1])
print('Host 100 10 '+('10000000' if ctx==65536 and batch==512 else '10'))
'''
SERVER=r'''#!/usr/bin/python3
import json,sys
with open('launch-log','a') as f:f.write(json.dumps(sys.argv[1:])+'\n')
sys.exit(7)
'''
with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp);data=work/'data';runtime=work/'runtime'
    data.mkdir();runtime.mkdir()
    exe=work/'Carry';shutil.copy2(ROOT/'Carry',exe)
    def st(b):return struct.pack('<Q',len(b))+b
    fields=[st(b'general.architecture')+struct.pack('<I',8)+st(b'llama'),
            st(b'llama.context_length')+struct.pack('<II',4,65536)]
    (data/'test.gguf').write_bytes(struct.pack('<4sIQQ',b'GGUF',3,0,len(fields))+b''.join(fields))
    (data/'carry.settings').write_text('"test.gguf"\nengine-choice=llama\ncontext=0\nlayers=0\n')
    for name,value in [('llama-fit-params',FITTER),('llama-server',SERVER)]:
        path=runtime/name;path.write_text(value);path.chmod(0o700)
    env=dict(os.environ,HOME=tmp,CARRY_DATA=str(data))
    env.pop('CARRY_CPU_REFIT',None)
    def run(off):
        for log in ('fit-log','launch-log'):(work/log).unlink(missing_ok=True)
        args=dict(env)
        if off:args['CARRY_CPU_REFIT']='off'
        r=subprocess.run([exe,'hello'],cwd=work,env=args,capture_output=True,text=True,timeout=30)
        assert r.returncode==1,r.stderr
        fits=[json.loads(line) for line in (work/'fit-log').read_text().splitlines()]
        launches=[json.loads(line) for line in (work/'launch-log').read_text().splitlines()] if (work/'launch-log').exists() else []
        def values(args):return (int(args[args.index('-c')+1]),int(args[args.index('-b')+1]))
        if off:
            assert (65536,256) not in list(map(values,fits)),r.stderr
            assert 'CPU refit failed' not in r.stderr
        else:
            assert (65536,256) in list(map(values,fits)),(fits,r.stderr)
            # If no systemd user scope exists the candidate is rejected before launch.
            assert 'CPU refit failed. Retrying standard memory placement.' in r.stderr,r.stderr
        assert (49152,512) in list(map(values,fits)),(fits,r.stderr)
        if launches:
            assert values(launches[-1])==(49152,512),launches
            assert '--repack' not in launches[-1]
        return r
    run(False);run(True)
print('PASS: CPU refit at identical context, unsuccessful launch falls back, baseline override intact.')

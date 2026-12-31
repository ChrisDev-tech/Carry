"""Private llama.cpp connection, independent of the selected local API."""
import os
from pathlib import Path
import shutil
import stat
import pexpect
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    work=Path(tmp)
    data=work/'data'
    runtime=work/'runtime'
    data.mkdir()
    runtime.mkdir()
    exe=work/'Carry'
    shutil.copy(root/'Carry',exe)
    (work/'test.gguf').write_bytes(b'GGUF')
    settings=data/'carry.settings'
    settings.write_text('"" 12233\nengine=llama\ncontext=32768\nlayers=0\n')
    fit=runtime/'llama-fit-params'
    fit.write_text("""#!/bin/sh
case " $* " in
  *" --offline "*" --no-repack "*) echo "Host 400 20 30" ;;
  *) exit 1 ;;
esac
""")
    server=runtime/'llama-server'
    server.write_text("""#!/usr/bin/python3
import json, os, sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler
from socketserver import UnixStreamServer
assert '--offline' in sys.argv and '--port' not in sys.argv
path=Path(sys.argv[sys.argv.index('--host')+1])
assert path.suffix=='.sock' and path.parent.stat().st_mode & 0o077==0
Path('endpoint').write_text(str(path))
Path('threads').write_text(' '.join([sys.argv[sys.argv.index(x)+1] for x in ('-t','-tb')]+[os.environ['OMP_NUM_THREADS'],str(len(os.sched_getaffinity(0)))]))
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def begin(self):
        assert self.headers['Authorization']=='Bearer '+os.environ['LLAMA_API_KEY']
        self.send_response(200)
        self.end_headers()
    def do_GET(self):
        assert self.path=='/v1/models'
        with open('queries','a') as f:f.write('M')
        self.begin()
        self.wfile.write(b'{"data":[{"id":"local"}]}')
    def do_POST(self):
        assert self.path=='/v1/chat/completions'
        req=json.loads(self.rfile.read(int(self.headers['content-length'])))
        assert req['model']=='local'
        self.begin()
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"LOCAL_OK"}}]}\\n\\ndata: [DONE]\\n\\n')
UnixStreamServer(str(path),Handler).serve_forever()
""")
    for f in (fit,server):
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    result=subprocess.run([exe,'--model','test.gguf','vraag'],cwd=tmp,
        env=dict(os.environ,CARRY_DATA=str(data),HOME=tmp),text=True,capture_output=True,timeout=20)
    assert result.returncode==0 and 'LOCAL_OK' in result.stdout, result.stderr
    assert (work/'queries').read_text()=='M'
    assert not Path((work/'endpoint').read_text()).parent.exists()
    assert settings.read_text().splitlines()[0].endswith('" 12233')
    automatic=(work/'threads').read_text()
    settings.write_text('"test.gguf"\nengine-choice=llama\n')
    c=pexpect.spawn(str(exe),['--config'],cwd=tmp,env=dict(os.environ,CARRY_DATA=str(data),HOME=tmp,TERM='xterm'),
                    encoding='utf8',timeout=15,dimensions=(24,120))
    try:
        for value,expected in [('1','1 1 1 1'),('a',automatic)]:
            c.expect_exact('H Settings [Show]')
            c.send('n');c.expect_exact('CPU Threads: 1-')
            c.send(value+('\n' if value!='a' else '')+'g0\n\n')
            c.expect_exact('Carry > ')
            c.sendline('vraag');c.expect_exact('LOCAL_OK');c.expect_exact('Carry > ')
            assert (work/'threads').read_text()==expected, (work/'threads').read_text()
            if value=='1':c.sendline('/model')
        c.sendline('/exit');c.expect(pexpect.EOF)
    finally:c.close(force=True)
    print('PASS: manual threads and automatic restart, generation/prompt/OMP/affinity:',automatic)

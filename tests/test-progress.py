"""Block only excess consecutive calls and preserve refusal handling."""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
actions = []
requests = []
hits = []

class Model(http.server.BaseHTTPRequestHandler):
    """Emit exact tool proposals; never run model-supplied code here."""
    def log_message(self, *args):
        pass
    def do_GET(self):
        """Count real loopback requests even when each response changes."""
        if self.path in ('/a','/b'):
            hits.append(self.path)
            self.send_response(200);self.end_headers()
            self.wfile.write(str(len(hits)).encode())
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(req)
        self.send_response(200)
        self.end_headers()
        if actions:
            tool, args = actions.pop(0)
            delta = {"tool_calls":[{"index":0,"id":"call","type":"function",
                         "function":{"name":tool,"arguments":args}}]}
        else:
            delta = {"content":"DONE"}
        self.wfile.write(("data: "+json.dumps({"choices":[{"delta":delta}]})+"\n\ndata: [DONE]\n\n").encode())

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    exe = root/"Carry"
    shutil.copy(os.environ.get("CARRY_TEST_EXE",ROOT/"Carry"),exe)
    data = root/"data"
    data.mkdir()
    (root/"a.txt").write_text("unchanged")
    (root/"b.txt").write_text("unchanged")
    with http.server.HTTPServer(("127.0.0.1",0), Model) as server:
        (data/"carry.settings").write_text(f'"" {server.server_port}\ndecisions=0\n')
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        env = dict(os.environ,CARRY_DATA=str(data),HOME=tmp)
        env.pop("DISPLAY",None)
        env.pop("WAYLAND_DISPLAY",None)
        try:
            # Interleaved actions reset the count, including calls with a different path.
            a=('read_text',json.dumps({'path':'a.txt'}))
            b=('read_text',json.dumps({'path':'b.txt'}))
            actions[:] = [a]*64+[b]+[a]*66+[b,a]
            r = subprocess.run([exe,'/read inspect'],cwd=root,env=env,stdin=subprocess.DEVNULL,
                               text=True,capture_output=True,timeout=30)
            assert r.returncode==0 and 'DONE' in r.stdout and not actions, r.stderr
            results=[json.loads(req['messages'][-1]['content'])['data'] for req in requests[1:]]
            assert len(results)==133 and results[:129]==['unchanged']*129
            assert all(data.startswith('Loop guard: skipped after 64') for data in results[129:131])
            assert results[131:]==['unchanged','unchanged']
            # Three ignored proposals produce one final request, even with a noncompliant model.
            for final in ([], [('write_text',json.dumps({'path':'never.txt','content':'no'}))]):
                requests.clear()
                actions[:] = [a]*4+final
                r=subprocess.run([exe],cwd=root,env=env,input='/steps 1\n/work inspect\n/exit\n',
                                 text=True,capture_output=True,timeout=20)
                assert len(requests)==5 and not actions,(len(requests),r.stderr)
                assert not (root/'never.txt').exists()
                assert all('tools' in req for req in requests[:-1])
                assert 'tools' not in requests[-1] and 'parallel_tool_calls' not in requests[-1]
                assert 'Give a direct text answer' in requests[-1]['messages'][0]['content']
                assert ('DONE' in r.stdout)==(not final)
            # Check side effects, a smaller session limit, and reset on another URL.
            requests.clear()
            actions[:] = [('fetch_url',json.dumps({'url':f'http://127.0.0.1:{server.server_port}/{path}'}))
                          for path in 'aaaba']
            r = subprocess.run([exe],cwd=root,env=env,input='/steps 2\n/online read public pages\n/exit\n',
                               text=True,capture_output=True,timeout=15)
            assert hits==['/a','/a','/b','/a'] and not actions, (hits,r.stderr)
            assert r.stderr.count('Loop guard: skipped after 2')==1 and 'DONE' in r.stdout
            # Reordered keys should not bypass a denied action guard.
            actions[:] = [('write_text','{"path":"blocked.txt","content":"x"}'),
                          ('read_text','{"path":"a.txt"}'),
                          ('write_text','{"content":"x","path":"blocked.txt"}')]
            r = subprocess.run([exe,'/read inspect'],cwd=root,env=env,stdin=subprocess.DEVNULL,
                               text=True,capture_output=True,timeout=20)
            assert 'Loop guard: this action was refused' in r.stderr,(r.stdout,r.stderr)
            assert not (root/'blocked.txt').exists()
        finally:
            server.shutdown()
            worker.join()
print("PASS: consecutive limit blocks only repeats and resets on other calls; reordered denied proposals cannot retry.")

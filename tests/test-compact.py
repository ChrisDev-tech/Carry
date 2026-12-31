import http.server, json, os, subprocess, tempfile, threading
from pathlib import Path

requests = []
class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"test"}]}')
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['content-length'])))
        requests.append(body['messages'])
        if len(requests) in (2,5):
            self.send_response(400)
            self.end_headers()
            detail = dict(type="exceed_context_size_error") if len(requests)==2 else dict(message="request exceeds the context window: prompt too long")
            self.wfile.write(json.dumps(dict(error=detail)).encode())
            return
        self.send_response(200)
        self.end_headers()
        if len(requests)==4 and 'tools' in body:
            fn = dict(name='shell',arguments=json.dumps(dict(command='printf X >> count')))
            event = dict(choices=[dict(delta=dict(tool_calls=[dict(id='once',function=fn)]))])
            self.wfile.write(('data: '+json.dumps(event)+'\n\ndata: [DONE]\n\n').encode())
            return
        self.wfile.write(b'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n')

with tempfile.TemporaryDirectory() as d:
    srv = http.server.HTTPServer(('127.0.0.1',0),Mock)
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    Path(d,'carry.settings').write_text(f'"" {srv.server_port}\n')
    exe = Path(__file__).resolve().parents[1]/'Carry'
    proc = subprocess.run([exe],env=dict(os.environ,CARRY_DATA=d),text=True,
        cwd=d,input='eerste\ntweede\nderde\ny\n/stop\n',capture_output=True,timeout=10,check=True)
    assert [len(r) for r in requests] == [2,4,2,4,6,4]
    assert Path(d,"count").read_text()=="X"
    assert requests[5][1:]==requests[4][-3:]
    assert requests[2] == [requests[0][0],requests[1][-1]]
    assert 'Compaction' in proc.stderr
    requests.clear()
    proc=subprocess.run([exe],env=dict(os.environ,CARRY_DATA=d),text=True,cwd=d,
        input='/chat on\neerste\ntweede\nderde\n/exit\n',capture_output=True,timeout=10,check=True)
    assert 'Compaction' in proc.stderr
    assert [[m['content'] for m in messages if m['role']=='user'] for messages in requests]==[
        ['eerste'],['eerste','tweede'],['tweede'],['tweede','derde']]
    srv.shutdown()
print('OK')

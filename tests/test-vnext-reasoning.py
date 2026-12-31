import http.server, threading,json,os,tempfile,subprocess,shutil
from pathlib import Path
seen=[]
class Mock(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"test"}]}')
 def do_POST(self):
  req=json.loads(self.rfile.read(int(self.headers['content-length'])));on=req['chat_template_kwargs']['enable_thinking'];seen.append(on)
  self.send_response(200);self.end_headers();delta={'reasoning_content':'I repeat an unproductive thought with no fresh evidence or next action. This exact block exceeds the 96-byte minimum. '*8} if on else {'content':'DIRECT_OK'}
  self.wfile.write(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\ndata: [DONE]\n\n').encode())
s=http.server.HTTPServer(('127.0.0.1',0),Mock);threading.Thread(target=s.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as d:
 p=Path(d);exe=p/'Carry';shutil.copy(Path(__file__).resolve().parents[1]/'Carry',exe);(p/'Carry-data').mkdir();(p/'Carry-data/carry.settings').write_text(f'"" {s.server_port}\nthinking=on\nshow-thinking=off\n')
 r=subprocess.run([exe,'test'],env=dict(os.environ,CARRY_DATA=str(p/'Carry-data')),text=True,capture_output=True,timeout=20);assert r.returncode==0,(r.stdout,r.stderr);assert seen==[True,False] and 'DIRECT_OK' in r.stdout and 'Loop guard' in r.stderr,(seen,r.stdout,r.stderr)
 print('PASS: repeated reasoning interrupted, exactly one direct retry.')

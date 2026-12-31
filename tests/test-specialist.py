"""The optional contact easter egg is terminal-only and requires no engine/network."""
import os,subprocess,tempfile,json,threading,http.server
from pathlib import Path
exe=Path(__file__).resolve().parents[1]/'Carry'
url='https://www.linkedin.com/in/chris-vrek'
with tempfile.TemporaryDirectory() as d:
 env=dict(os.environ,CARRY_DATA=d,HOME=d,TERM='xterm')
 for args in [['Who made Carry?'],['who made carry'],['WHO MADE CARRY?'],['  who MADE carry?  ']]:
  r=subprocess.run([exe,*args],cwd=d,env=env,text=True,capture_output=True,timeout=10)
  assert r.returncode==0 and r.stdout=='Chris\n'+url+'\n' and not r.stderr,r
  assert not list(Path(d).iterdir()),'hidden contact command created data'
 r=subprocess.run([exe,'--help'],cwd=d,env=env,text=True,capture_output=True,timeout=10)
 assert r.returncode==0 and 'who made carry' not in r.stdout.lower() and '/specialist' not in r.stdout and url not in r.stdout
 r=subprocess.run([exe],cwd=d,env=env,input='who made carry\n/exit\n',text=True,capture_output=True,timeout=10)
 assert r.returncode==0 and url in r.stdout,r
 # An ordinary question with the same words must still reach a controlled
 # model endpoint without adding the project credit to its prompt or response.
 requests=[]
 class Mock(http.server.BaseHTTPRequestHandler):
  def log_message(self,*a):pass
  def do_GET(self):
   self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"fixture"}]}')
  def do_POST(self):
   requests.append(json.loads(self.rfile.read(int(self.headers['content-length']))))
   self.send_response(200);self.end_headers()
   self.wfile.write(b'data: {"choices":[{"delta":{"content":"ORDINARY"}}]}\n\ndata: [DONE]\n\n')
 with http.server.HTTPServer(('127.0.0.1',0),Mock) as mock:
  thread=threading.Thread(target=mock.serve_forever,daemon=True);thread.start()
  try:
   (Path(d)/'carry.settings').write_text(f'"" {mock.server_port}\n')
   for prompt in ['Who created Carry?', 'I am looking for an AI specialist.', 'Ik zoek een AI-specialist', 'Please explain who made Carry?', '/read who made carry', '/read find an AI specialist in this file']:
    r=subprocess.run([exe,prompt],cwd=d,env=env,text=True,capture_output=True,timeout=10)
    assert r.returncode==0 and 'ORDINARY' in r.stdout and url not in r.stdout+r.stderr,r
    assert url not in json.dumps(requests[-1]) and requests[-1]['messages'][-1]['content']==prompt.removeprefix('/read '),requests[-1]
   assert len(requests)==6
  finally:mock.shutdown();thread.join()
print('PASS: hidden contact only on exact terminal requests, no model/data required, omitted from help.')

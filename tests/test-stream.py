import os,tempfile,shutil,subprocess,http.server,json,threading,time
from pathlib import Path
os.environ['TERM']='xterm'
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'Carry'
 shutil.copy(Path(__file__).resolve().parents[1]/'Carry',p)
 data=Path(d)/'Carry-data'
 (data/'models').mkdir(parents=True)
 cfg=data/'carry.settings'
 def run(args='',input=''):
  return subprocess.check_output(['script','-qec',str(p)+' '+args,'/dev/null'],env=dict(os.environ,CARRY_DATA=str(data)),text=True,input=input,timeout=20)
 assert 'Carry | Model & runtime' in run('--config',input='q')
 gate=threading.Event()
 seen=[]
 class Mock(http.server.BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_GET(self):
   self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"test"}]}')
  def do_POST(self):
   req=json.loads(self.rfile.read(int(self.headers['content-length'])))
   assert req['stream'] and 'DEMO' not in str(req['messages'])
   assert req['messages'][0]['role']=='system'
   assert 'tools' in req
   seen.append((req['chat_template_kwargs']['enable_thinking'],len(req['messages'])))
   self.send_response(200);self.end_headers()
   for k,v in [('reasoning_content','DEMO'),('content','eerste'),('content',' laatste')]:
    b=('data: '+json.dumps({'choices':[{'delta':{k:v}}]})+'\r\n\r\n').encode()
    self.wfile.write(b[:9]);self.wfile.flush();time.sleep(.02);self.wfile.write(b[9:]);self.wfile.flush()
    if v=='eerste':assert gate.wait(5)
   self.wfile.write(b'data: [DONE]\n\n')
 srv=http.server.HTTPServer(('127.0.0.1',0),Mock)
 threading.Thread(target=srv.serve_forever,daemon=True).start()
 cfg.write_text('"" %d'%srv.server_port)
 proc=subprocess.Popen(['script','-qec',str(p)+' test','/dev/null'],env=dict(os.environ,CARRY_DATA=str(data)),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE)
 s=b''
 while not s.endswith(b'eerste'):
  c=proc.stdout.read(1);assert c;s+=c
 gate.set();s+=proc.communicate(timeout=6)[0];assert b'DEMO' not in s and b' laatste' in s
 cfg.write_text('"" %d'%srv.server_port)
 a=run(input='\ntest\n/thinking on\nvervolg\n/thinking off\nlaatste\n/stop\n')
 assert a.count('DEMO')==1 and a.index('DEMO')<a.index('[Response]',a.index('DEMO')) and a.count('eerste laatste')==3
 assert seen==[(False,2),(False,2),(True,4),(False,6)]
 assert 'Thinking on' in a and 'Thinking off' in a
 print('OK')

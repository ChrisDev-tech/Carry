import os,json,threading,pexpect,shutil,tempfile,http.server
from pathlib import Path
actions=[]
class Mock(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):
  self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"test"}]}')
 def do_POST(self):
  import sys as _sys, traceback
  req=json.loads(self.rfile.read(int(self.headers['content-length'])))
  try:
   names={t['function']['name'] for t in req['tools']}
   if 'download_file' in names:assert names=={'fetch_url','download_file'}
   else:assert names>={'read_text','write_text','find_files','shell','tty','decision','search_text','inspect_file','apply_patch'}
   if 'Task scope: ask.' in req['messages'][0]['content']:assert 'fetch_url' in names
   last=req['messages'][-1]
   assert 'BUITEN' not in str(req['messages'])
   self.send_response(200);self.end_headers()
  except AssertionError as e:
   print('ASSERT-FAIL', e, file=_sys.stderr)
   self.send_response(500);self.end_headers();return
  def event(delta):
   self.wfile.write(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\n').encode())
  try:
   if last['role']=='tool':
    event({'content':'Resultaat '+last['content']})
   else:
    n,args=actions.pop(0)
    arg=json.dumps(args)
    for i,chunk in enumerate([arg[:5],arg[5:]]):
     fn={'arguments':chunk}
     if not i:fn['name']=n
     event({'tool_calls':[{'index':0,'id':'id1','function':fn}]})
  except Exception:
   traceback.print_exc(file=_sys.stderr)
  self.wfile.write(b'data: [DONE]\n\n')
srv=http.server.HTTPServer(('127.0.0.1',0),Mock)
threading.Thread(target=srv.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as d:
 p=Path(d); w=p/'project met spaties';w.mkdir()
 (p/'secret').write_text('BUITEN')
 (w/'link').symlink_to(p/'secret');(w/'dir').symlink_to(p)
 (w/'ok.txt').write_text('binnen')
 (p/'Carry-data').mkdir()
 (p/'Carry-data/carry.settings').write_text(f'"" {srv.server_port}')
 shutil.copy(Path(__file__).resolve().parents[1]/'Carry',p/'Carry')
 os.environ.pop('DISPLAY',None);os.environ.pop('WAYLAND_DISPLAY',None)
 c=pexpect.spawn(str(p/'Carry'),cwd=str(w),env=dict(os.environ,CARRY_DATA=str(p/'Carry-data')),encoding='utf8',timeout=15,dimensions=(26,120))
 c.expect_exact('H Settings [Show]')
 c.sendline('')
 c.expect_exact('Carry > ')
 def send(s,expect='Carry > '):
  c.sendline(s);c.expect_exact(expect);return c.before
 assert str(w) in send('!pwd')
 assert 'Exit code 7' in send('!exit 7')
 assert 'truncated' in send('!seq 1 8000')
 c.sendline('!sleep 20')
 c.expect_exact('sleep 20')
 import time
 time.sleep(.2)
 c.sendcontrol('c')
 c.expect_exact('Interrupted')
 c.expect_exact('Carry > ')
 actions.append(('shell',{'command':'printf shell_ok | tee proof.txt'}))
 c.sendline('test');c.expect_exact('Proceed [y/N]: ');c.sendline('y');c.expect_exact('Carry > ');reply=c.before
 assert 'tee proof.txt' in reply and 'Exit code 0' in reply
 assert (w/'proof.txt').read_text()=='shell_ok'
 actions.append(('tty',{'command':'read -p "Naam? " n && echo "hallo $n"'}))
 c.sendline('test')
 c.expect_exact('Proceed [y/N]: ');c.sendline('y')
 c.expect_exact('Naam? ')
 c.sendline('wereld')
 c.expect_exact('Carry > ')
 assert 'hallo wereld' in c.before
 secret=os.environ.get('CARRY_TEST_PASSWORD')
 if secret:
  actions.append(('tty',{'command':'sudo -k && sudo -p "Wachtwoord: " id -un'}))
  c.sendline('test')
  c.expect_exact('Proceed [y/N]: ');c.sendline('y');c.expect_exact('Wachtwoord: ')
  c.sendline(secret)
  c.expect_exact('Carry > ')
  assert 'root' in c.before and secret not in c.before
 actions.append(('fetch_url',{'url':f'http://127.0.0.1:{srv.server_port}/v1/models'}))
 c.sendline('what is the weather in Amsterdam right now?');c.expect_exact('Carry > ');assert 'HTTP 200' in c.before
 actions.append(('fetch_url',{'url':'file:///etc/passwd'}))
 c.sendline('/online test');c.expect_exact('Carry > ');assert 'Error:' in c.before
 for f in ['../secret','dir/secret','link','/etc/passwd','.env']:
  actions.append(('read_text',{'path':f}))
  assert 'Error:' in send('test')
 send('/map '+str(w))
 actions.append(('find_files',{'term':'ok'}));assert 'ok.txt' in send('test')
 actions.append(('read_text',{'path':'ok.txt'}));assert 'binnen' in send('test')
 actions.append(('write_text',{'path':'ok.txt','content':'nieuw'}))
 send('/work test')
 assert (w/'ok.txt').read_text()=='nieuw'
 assert (p/'secret').read_text()=='BUITEN'
 c.sendline('/stop');c.expect(pexpect.EOF)
 print('OK')

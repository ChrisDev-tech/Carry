"""Exercise the real terminal with a non-privileged sudo fixture and mock model."""
import os, tempfile, pexpect, json, threading, http.server, shutil, subprocess
from pathlib import Path
exe=Path(__file__).resolve().parents[1]/'Carry'
actions=[];received=[]
class Mock(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"fixture"}]}')
 def do_POST(self):
  req=json.loads(self.rfile.read(int(self.headers['content-length'])));received.append(req)
  self.send_response(200);self.end_headers()
  if actions:
   name,args=actions.pop(0);delta={'tool_calls':[{'index':0,'id':'id1','type':'function','function':{'name':name,'arguments':json.dumps(args)}}]}
  else:delta={'content':'DONE'}
  self.wfile.write(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\ndata: [DONE]\n\n').encode())
s=http.server.HTTPServer(('127.0.0.1',0),Mock);threading.Thread(target=s.serve_forever,daemon=True).start()
with tempfile.TemporaryDirectory() as d:
 p=Path(d);shutil.copy(exe,p/'Carry');(p/'Carry-data').mkdir();(p/'Carry-data/carry.settings').write_text(f'"" {s.server_port}\ndecisions=0\n')
 fixture_dir=p/'fixture-bin';fixture_dir.mkdir();fixture=fixture_dir/'sudo'
 fixture.write_text('#!/usr/bin/env python3\nimport getpass, os, sys\nassert os.isatty(0) and os.isatty(2)\ntry:\n    v=getpass.getpass("[sudo fixture] Password: ")\nexcept KeyboardInterrupt:\n    sys.exit(130)\nif v == "test-only-not-a-real-password":\n    print("SUDO_FIXTURE_SUCCESS_OUTPUT")\n    sys.exit(0)\nprint("SUDO_FIXTURE_WRONG_PASSWORD",file=sys.stderr)\nsys.exit(1)\n')
 fixture.chmod(0o700)
 env=dict(os.environ,CARRY_DATA=str(p/'Carry-data'),TERM='xterm',PATH=str(fixture_dir)+os.pathsep+os.environ.get('PATH',''))
 env.pop('DISPLAY',None);env.pop('WAYLAND_DISPLAY',None)
 c=pexpect.spawn(str(p/'Carry'),cwd=d,env=env,encoding='utf8',timeout=15,dimensions=(26,120))
 try:
  c.expect_exact(f'Local API at 127.0.0.1:{s.server_port}');c.sendline('');c.expect_exact('Carry > ')
  cmd='sudo -k /usr/bin/id -un'
  def propose(tool='tty'):
   actions.append((tool,{'command':cmd}));c.sendline('/work test interactive sudo');c.expect_exact('Proceed [y/N]: ')
   assert cmd in c.before and 'Interactive terminal approval' in c.before
  def observation():return json.loads(received[-1]['messages'][-1]['content'])
  def result():return observation()['data']
  propose();c.sendline('n');c.expect_exact('Carry > ');assert observation()['status']=='user_declined' and 'Declined' in result() and 'Password:' not in c.before
  print('PASS: decline, Decision OFF does not bypass permission')
  c.sendline('/decision on');c.expect_exact('Carry > ')
  propose('shell');c.sendline('y');c.expect_exact('[sudo fixture] Password: ');assert not c.getecho()
  assert 'Use tty for sudo' in received[-1]['messages'][0]['content']
  c.sendline('test-only-not-a-real-password');c.expect_exact('SUDO_FIXTURE_SUCCESS_OUTPUT');assert 'test-only-not-a-real-password' not in c.before
  c.expect_exact('Carry > ');assert 'Exit code 0' in result() and 'SUDO_FIXTURE_SUCCESS_OUTPUT' not in result()
  print('PASS: shell direct sudo routed to real PTY, secret echo off, output omitted from model')
  propose();c.sendline('y');c.expect_exact('[sudo fixture] Password: ');c.sendline('wrong-test-input');c.expect_exact('SUDO_FIXTURE_WRONG_PASSWORD');assert 'wrong-test-input' not in c.before
  c.expect_exact('Carry > ');assert 'Exit code 1' in result() and observation()['status']=='error' and observation()['exit_code']==1
  print('PASS: failed authentication fixture, exit 1 forwarded')
  propose();c.sendline('y');c.expect_exact('[sudo fixture] Password: ');c.sendcontrol('c');c.expect_exact('Carry > ');assert received[-1]['messages'][-1]['role']=='user',received[-1]['messages'][-1]; print('Abort terminal:',repr(c.before))
  print('PASS: Ctrl-C abort, entire task interrupted')
  c.sendline('/tty '+cmd);c.expect_exact('[sudo fixture] Password: ');c.sendline('test-only-not-a-real-password');c.expect_exact('SUDO_FIXTURE_SUCCESS_OUTPUT');c.expect_exact('Carry > ')
  assert 'Exit code 0' in c.before
  print('PASS: manual /tty, returns to Carry')
  actions.append(('job_start',{'command':cmd}));c.sendline('/work sudo test');c.expect_exact('Carry > ');assert 'Use tty for sudo' in result()
  print('PASS: background sudo request redirected to tty')
  actions.append(('tty',{'command':cmd}));c.sendline('/read test interactive sudo');c.expect_exact('Carry > ');assert 'Denied: terminal user authorized read-only access' in result()
  print('PASS: read-only scope blocks tty')
  c.sendline('/exit');c.expect(pexpect.EOF)
  # capture_output only redirects stdout/stderr. Explicitly detach stdin so this
  # non-TTY case is identical when make check is started from a real terminal.
  actions.append(('tty',{'command':cmd}))
  r=subprocess.run([str(p/'Carry'),'/work test sudo'],cwd=p,env=env,
                   stdin=subprocess.DEVNULL,text=True,capture_output=True,timeout=10)
  assert r.returncode==0 and 'Denied: sudo and interactive commands require' in result() and 'Password:' not in r.stdout
  assert observation()['status']=='terminal_unavailable'
  assert 'Proceed [y/N]:' not in r.stdout
  print('PASS: non-TTY execution refused')
  # A visible stdin alone cannot authorize an invisible captured confirmation prompt.
  import pty
  master,slave=pty.openpty()
  try:
   actions.append(('tty',{'command':cmd}))
   mixed=subprocess.run([str(p/'Carry'),'/work test sudo'],cwd=p,env=env,
                        stdin=slave,text=True,capture_output=True,timeout=10)
   assert mixed.returncode==0 and 'Denied: sudo and interactive commands require' in result()
   assert 'Proceed [y/N]:' not in mixed.stdout and 'Password:' not in mixed.stdout
   direct=subprocess.run([str(p/'Carry'),'/tty '+cmd],cwd=p,env=env,
                         stdin=slave,text=True,capture_output=True,timeout=10)
   assert direct.returncode!=0 and 'human-operated terminal' in direct.stderr
   assert 'Password:' not in direct.stdout
  finally:os.close(master);os.close(slave)
  print('PASS: input TTY with redirected output refused')
  for token in ['test-only-not-a-real-password','wrong-test-input','SUDO_FIXTURE_SUCCESS_OUTPUT','SUDO_FIXTURE_WRONG_PASSWORD']:
   assert token not in json.dumps(received)
  for f in (p/'Carry-data').glob('*'):
   if f.is_file():assert 'test-only-not-a-real-password' not in f.read_text(errors='replace')
  print('PASS: fixture passwords/output not in model requests or Carry data')
 finally:c.close(force=True)
s.shutdown()
print('PASS: sudo fixture only; no real privilege escalation attempted.')

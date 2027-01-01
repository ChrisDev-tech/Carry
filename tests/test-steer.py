"""Steer through a real human PTY with delayed, stale, and already-running actions."""
import http.server
import json
import os
from pathlib import Path
import pexpect
import tempfile
import threading
import time

exe = os.getenv('CARRY_TEST_EXE',str(Path(__file__).resolve().parents[1]/'Carry'))
requests = []
entered = threading.Event()
release = threading.Event()

class Mock(http.server.BaseHTTPRequestHandler):
    """Offer a stale write, a live shell and a read-only task with more than 128 independent steps."""
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"test"}]}')
    def do_POST(self):
        req=json.loads(self.rfile.read(int(self.headers['content-length'])))
        requests.append(req)
        n=len(requests)
        self.send_response(200);self.end_headers()
        def action(name,**args):
            return {'tool_calls':[{'index':0,'id':f'id{n}','function':{'name':name,'arguments':json.dumps(args)}}]}
        if n in (1,10):
            entered.set();release.wait(6)
            delta=action('write_text',path='stale',content='NO') if n==1 else {'content':'STALE'}
        elif n==3:delta=action('shell',command="printf running > marker; sleep 1; printf completed >> marker")
        elif n==5:delta=action('read_text',path='marker')
        elif n==6:delta=action('write_text',path='forbidden',content='NO')
        elif n==8:delta=action('read_text',path='marker')
        elif 13<=n<=141:delta=action('find_files',term=f'fixture-{n}')
        else:delta={'content':f'DONE-{n}'}
        try:self.wfile.write(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\ndata: [DONE]\n\n').encode())
        except (BrokenPipeError,ConnectionResetError):pass

with tempfile.TemporaryDirectory() as d,http.server.ThreadingHTTPServer(('127.0.0.1',0),Mock) as srv:
    root=Path(d);data=root/'data';data.mkdir()
    (data/'carry.settings').write_text(f'"" {srv.server_port}\ndecisions=0\n')
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    child=pexpect.spawn(exe,['--config'],cwd=d,env=dict(os.environ,CARRY_DATA=str(data),HOME=d,TERM='xterm'),
                        dimensions=(26,120),encoding='utf8',timeout=10)
    def prompt():child.expect_exact('Carry > ')
    def send(text):child.sendline(text)
    try:
        child.expect_exact('H Settings [Show]');send('');prompt()
        send('/work first');assert entered.wait(4)
        send('Read only please');child.expect_exact('[Steer] Read only please',timeout=4)
        release.set();child.expect_exact('DONE-2');prompt()
        assert 'Read only please' in requests[1]['messages'][-1]['content']
        assert not (root/'stale').exists()
        send('/work second')
        assert child.expect_exact(['[Carry] shell in ','Proceed [y/N]: '])==0,'unexpected shell approval with decisions off'
        for _ in range(100):
            if (root/'marker').exists():break
            time.sleep(.02)
        assert (root/'marker').exists()
        send('Use the output');send('and check it');child.expect_exact('DONE-4');prompt()
        assert (root/'marker').read_text()=='runningcompleted'
        tail=requests[3]['messages'][-2:]
        assert [x['role'] for x in tail]==['tool','user'] and tail[0]['tool_call_id']=='id3'
        assert 'Use the output' in tail[1]['content'] and 'and check it' in tail[1]['content']
        send('/steps 65');child.expect_exact('Use /steps 1..64');prompt()
        send('/steps 1');child.expect_exact('Consecutive identical call limit: 1');prompt()
        send('/read safety')
        child.expect_exact('DONE-7');prompt()
        assert 'tools' in requests[5] and 'tools' in requests[6]
        assert 'Denied' in requests[6]['messages'][-1]['content'] and not (root/'forbidden').exists()
        send('/read more')
        child.expect_exact('DONE-9',timeout=9);prompt()
        entered.clear();release.clear()
        send('/chat on');child.expect_exact('Carry [Chat] > ')
        send('chat question');assert entered.wait(4);send('in Dutch');child.expect_exact('[Steer] in Dutch');release.set();child.expect_exact('DONE-11');child.expect_exact('Carry [Chat] > ')
        send('follow-up');child.expect_exact('DONE-12');child.expect_exact('Carry [Chat] > ')
        assert 'in Dutch' in requests[11]['messages'][-3]['content'] and 'tools' not in requests[11]
        send('/chat off');prompt()
        send('/new');prompt()
        send('/steps 64');child.expect_exact('Consecutive identical call limit: 64');prompt()
        send('/read finish a long task')
        child.expect_exact('DONE-142',timeout=25)
        assert 'Continuing the task' not in child.before and 'Loop guard:' not in child.before
        prompt()
        assert len(requests)==142 and 'tools' in requests[-1]
        assert [m['tool_call_id'] for m in requests[-1]['messages'] if m['role']=='tool']==[
            f'id{i}' for i in range(13,142)]
        send('/exit');child.expect(pexpect.EOF)
    finally:
        release.set();child.close(force=True);srv.shutdown()
print('PASS: automatic Steer, no stale write, ordered mid-tool messages, unlimited distinct actions, scope and tool-free chat.')

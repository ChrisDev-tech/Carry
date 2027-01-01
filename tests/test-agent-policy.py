"""Capture request schemas for each scope and exercise the tool timing result."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

requests = []
choices = []


class Model(BaseHTTPRequestHandler):
    """Offer one read followed by a response for the test fixture."""
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"fixture"}]}')

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers['content-length'])))
        requests.append(req)
        msg = req['messages'][-1]
        if choices:
            options = choices.pop(0)
            args = dict(summary='Report', options=options, recommendation=options[0],
                        consequences='The selected report is used.')
            delta = {'tool_calls':[{'index':0,'id':str(len(requests)),'function':
                     {'name':'decision','arguments':json.dumps(args)}}]}
        elif msg['role']=='user' and msg['content']=='read fixture':
            delta = {'tool_calls':[{'index':0,'id':'fixture','function':
                     {'name':'read_text','arguments':'{"path":"fixture.txt"}'}}]}
        else:
            delta = {'content':'FINAL'}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\ndata: [DONE]\n\n').encode())


root = Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1', 0), Model) as server, tempfile.TemporaryDirectory() as directory:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    work = Path(directory)
    (work/'fixture.txt').write_text('Denied: merely file contents')
    env = dict(os.environ, CARRY_DATA=directory, CARRY_FIRST_ACTION_TIMING='1')
    schemas = (root/'src/agent.hpp').read_text().split('R"json(')[1].split(')json"')[0]
    all_tools = {item['function']['name'] for item in json.loads(schemas)}
    read_tools = set('plan_task plan_status plan_step job_status window_list window_status window_capture find_files read_text search_text inspect_file decision find_program read_lines list_functions read_function'.split())
    exe=Path(os.environ.get('CARRY_TEST_EXE',root/'Carry'))
    env.pop('DISPLAY',None)
    env.pop('WAYLAND_DISPLAY',None)
    cases = {'/read --files ':set('find_files search_text inspect_file read_text'.split()),
             '/read ':read_tools, '/work ':all_tools-{'fetch_url','download_file'},
             '/build ':all_tools-{'fetch_url','download_file'}, '/online ':{'fetch_url','download_file'},
             '':all_tools-{'download_file'}}
    for enabled in (0, 1):
        (work/'carry.settings').write_text(f'"" {server.server_port}\ndecisions={enabled}\n')
        for prefix, expected in cases.items():
            n = len(requests)
            result = subprocess.run([exe, prefix+'inspection'], cwd=work, env=env,
                                    capture_output=True, text=True, timeout=15, check=True)
            assert 'FINAL' in result.stdout
            req = requests[n]
            assert {item['function']['name'] for item in req['tools']} == (
                expected if enabled else expected-{'decision'}), (enabled, prefix)
            assert all(set(item)=={"type","function"} for item in req["tools"])
            policy = req['messages'][0]['content']
            if prefix!='/online ':
                assert 'When the next useful step is clear' in policy
                assert ('Use tty for sudo' in policy)==(not prefix.startswith('/read '))
    for question, count in [("/read lees fixture.txt",5),("lees fixture.txt",5),
                            ("/read --files toon functies in project.cpp",7),("/read lees regel 3 van fixture.txt",8)]:
        subprocess.run([exe, question],cwd=work,env=env,capture_output=True,timeout=15,check=True)
        assert len(requests[-1]["tools"])==count,question
    for settings, enabled in [('yolo=1',False), ('yolo=0',True),
                              ('decisions=1\nyolo=1',True), ('yolo=0\ndecisions=0',False)]:
        path=work/'carry.settings'
        path.write_text(f'"" {server.server_port}\n{settings}\n')
        original=path.read_bytes()
        count=len(requests)
        r=subprocess.run([exe,'/yolo on'],cwd=work,env=env,text=True,capture_output=True,timeout=15)
        assert r.returncode==2 and '/decision on' in r.stderr and path.read_bytes()==original
        assert len(requests)==count
        subprocess.run([exe,'/read test'],cwd=work,env=env,text=True,capture_output=True,check=True,timeout=15)
        assert ('decision' in {item['function']['name'] for item in requests[-1]['tools']})==enabled
    result = subprocess.run([exe, '/read --files read fixture'], cwd=work, env=env,
                            capture_output=True, text=True, timeout=15, check=True)
    observed = json.loads(requests[-1]['messages'][-1]['content'])
    assert observed['status']=='returned' and observed['data'].startswith('Denied:')
    assert '[Carry timing] tool read_text returned' in result.stderr
    assert '[Carry timing] answer' in result.stderr and 'merely file contents' not in result.stderr
    # Legacy consultation takes priority over decisions in either order, then disappears on save.
    for legacy, expected in [('consult=0',False), ('consult=1',True),
                             ('consult=0\ndecisions=1',False), ('decisions=0\nconsult=1',True),
                             ('consult=1\nyolo=1',True), ('yolo=0\nconsult=0',False)]:
        path.write_text(f'"" {server.server_port}\n{legacy}\n')
        subprocess.run([exe,'/verify off'],cwd=work,env=env,capture_output=True,check=True)
        values=path.read_text().splitlines()
        assert f'decisions={int(expected)}' in values and not any(v.startswith('consult=') for v in values)
    for command,enabled in [('/consult on',True),('/decision off',False),
                            ('/decision on',True),('/consult off',False)]:
        switch=subprocess.run([exe,command],cwd=work,env=env,text=True,capture_output=True,check=True)
        assert ('Decision Mode '+('ON' if enabled else 'OFF')) in switch.stdout
        assert f'decisions={int(enabled)}' in path.read_text().splitlines()
        for distinct in (False,True):
            # Also simulate a model incorrectly suggesting a redundant or unavailable choice.
            choices.append(['Keep','Copy' if distinct else ' Keep '])
            if enabled and distinct: choices.append(['Copy','Keep'])
            start=len(requests)
            r=subprocess.run([exe,'/work report'],input='2\n',cwd=work,env=env,text=True,
                             capture_output=True,check=True,timeout=10)
            assert not choices and r.stdout.count('[Decision]')==int(enabled and distinct),r.stdout
            assert '[Approval]' not in r.stdout
            policy=requests[start]['messages'][0]['content']
            assert ('Use decision once' in policy)==enabled
            if enabled and distinct:
                answer=json.loads(requests[start+1]['messages'][-1]['content'])
                assert 'selected: 2' in answer['data']
            result=json.loads(requests[-1]['messages'][-1]['content'])
            assert result['status']==('repeat_skipped' if enabled else 'scope_denied'),result
    server.shutdown()
print('PASS: decision matrix, aliases, migration, scope-specific schemas and content-free timings.')

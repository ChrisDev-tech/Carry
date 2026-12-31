#!/usr/bin/python3
"""Exercise Carry's actual child restart and stream handling without CUDA."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import os
import sys

_, _, ready, _, base, model = sys.argv
assert os.environ['STRATA_PREFILL_LAYER_MAJOR']=='0'
starts = Path(base)/'starts'
with starts.open('a') as f:
    f.write('X')
attempt = starts.stat().st_size

class Handler(BaseHTTPRequestHandler):
    def begin(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        self.begin()
        data = (dict(engine=dict(max_context=65536,expert_slots=3324))
                if self.path=='/metrics' else dict(data=[dict(id=model)]))
        self.wfile.write(json.dumps(data).encode())

    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers['content-length'])))
        assert 20000<body['max_tokens']<=65536-4096 and body['strata_min_completion_tokens']==2048
        self.begin()
        def event(**fields):
            self.wfile.write(('data: '+json.dumps(fields)+'\n\n').encode())
        def delta(**fields):
            event(choices=[dict(delta=fields)])
        last=body['messages'][-1]
        if last['content']=='recover':
            fn=dict(name='shell',arguments=json.dumps(dict(command='printf X >> count')))
            delta(tool_calls=[dict(id='once',function=fn)])
        elif last['role']=='tool' and attempt==2:
            delta(content='RECOVERED')
        else:
            if last['content']=='partial':
                delta(content='FIRST')
            elif last['content']=='partialtool':
                delta(tool_calls=[dict(id='unfinished')])
            event(error=dict(type='server_error',message='prefill: an illegal memory access was encountered'))
        self.wfile.write(b'data: [DONE]\n\n')

server=HTTPServer(('127.0.0.1',0),Handler)
Path(ready).write_text(json.dumps(dict(pid=os.getpid(),bound_port=server.server_port)))
server.serve_forever()

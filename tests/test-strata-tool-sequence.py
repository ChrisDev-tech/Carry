"""Managed Strata regression: a multi-action report must complete without concatenated calls."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
LAUNCHER=r'''#!/usr/bin/python3
import json,os,sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
_,_,ready,model,base,name=sys.argv
class H(BaseHTTPRequestHandler):
 def begin(self):
  assert self.headers["Authorization"]=="Bearer "+os.environ["STRATA_API_KEY"]
  self.send_response(200);self.end_headers()
 def do_GET(self):
  self.begin()
  self.wfile.write(json.dumps({"engine":{"max_context":98304,"expert_slots":3303}} if self.path=="/metrics" else {"data":[{"id":name}]}).encode())
 def do_POST(self):
  req=json.loads(self.rfile.read(int(self.headers["content-length"])))
  self.begin()
  last=req["messages"][-1]
  assert 20000<req["max_tokens"]<=98304-4096
  assert req["parallel_tool_calls"] is False
  def emit(delta,finish=None):
   self.wfile.write(("data: "+json.dumps({"choices":[{"delta":delta,"finish_reason":finish}]})+"\n\n").encode())
  def call(name,args,index=0):
   return {"index":index,"id":"call-"+str(index),"function":{"name":name,"arguments":json.dumps(args)}}
  if last["role"]=="user":
   emit({"reasoning_content":"First read the device inventory fixture."})
   emit({"tool_calls":[call("read_text",{"path":"inventory.txt"}),call("write_text",{"path":"unexpected.txt","content":"not executed"},1)]},"tool_calls")
  else:
   observation=json.loads(last["content"])
   if observation["tool"]=="read_text":
    assert observation["parallel_proposals_discarded"] and observation["data"]=="fixture device A"
    emit({"tool_calls":[call("write_text",{"path":"report.txt","content":observation["data"]})]},"tool_calls")
   else:
    assert observation["tool"]=="write_text"
    emit({"content":"REPORT_OK"},"stop")
  self.wfile.write(b"data: [DONE]\n\n")
server=HTTPServer(("127.0.0.1",0),H)
Path(ready).write_text(json.dumps({"pid":os.getpid(),"bound_port":server.server_port}))
server.serve_forever()
'''
def gguf():
    """Create metadata-only Qwen MoE model for launcher routing."""
    def st(v):return struct.pack("<Q",len(v))+v
    return (struct.pack("<4sIQQ",b"GGUF",3,0,2)+st(b"general.architecture")+struct.pack("<I",8)+
            st(b"qwen4exp")+st(b"qwen4exp.expert_count")+struct.pack("<II",4,256))

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);data=root/"data";data.mkdir()
    model=data/"fixture-Q6.gguf";model.write_bytes(gguf())
    (root/"inventory.txt").write_text("fixture device A")
    runtime=root/"Applications/Carry-Strata"
    for name in ("serve.sh","build/strata","autofit.py","strata_profile.py"):
        f=runtime/name;f.parent.mkdir(parents=True,exist_ok=True)
        f.write_text("#!/bin/sh\nexit 1\n");f.chmod(0o700)
    (runtime/"logs").mkdir();(runtime/"env/bin").mkdir(parents=True)
    (runtime/"env/bin/python").symlink_to(sys.executable)
    (runtime/"strata_profile.py").write_text("print(98304, 3303, 3584)\n")
    (runtime/"serve.sh").write_text(LAUNCHER)
    (data/"carry.settings").write_text(f'"{model}"\nengine=strata\nthinking=on\n')
    exe=root/"Carry";shutil.copy(ROOT/"Carry",exe)
    env=dict(os.environ,HOME=tmp,CARRY_DATA=str(data),TERM="xterm")
    r=subprocess.run([exe,"/work make a report from the local inventory fixture"],cwd=root,env=env,
                     stdin=subprocess.DEVNULL,text=True,capture_output=True,timeout=20)
    assert r.returncode==0,(r.stdout,r.stderr)
    assert "Strata active  |  context 98304  |  3303 cache slots" in r.stderr
    assert "REPORT_OK" in r.stdout and "Parallel proposals received" in r.stderr
    assert (root/"report.txt").read_text()=="fixture device A" and not (root/"unexpected.txt").exists()
    assert not list(data.glob("ready-*.json"))
    for reported,requested in (('"98304"',0),(150000,0),(98305,0),(20095,0),(65536,98304),(65536,0)):
        (data/"carry.settings").write_text(f'"{model}"\nengine-choice=strata\nstrata-context={requested}\n')
        (runtime/"serve.sh").write_text(LAUNCHER.replace('"max_context":98304',f'"max_context":{reported}'))
        (root/"report.txt").unlink(missing_ok=True)
        r=subprocess.run([exe,"/work make a report"],cwd=root,env=env,stdin=subprocess.DEVNULL,
                         text=True,capture_output=True,timeout=20)
        if reported==65536 and not requested:
            assert r.returncode==0 and "REPORT_OK" in r.stdout,r.stderr
        else:
            message="Strata reported an invalid context" if isinstance(reported,str) else "Strata reported a different context"
            assert r.returncode and message in r.stderr,r.stderr
            assert not (root/"report.txt").exists()
        assert not list(data.glob("ready-*.json"))
print("PASS: actual managed Strata launcher, 98K context, streamed reasoning and parallel proposal, read/write report and cleanup.")

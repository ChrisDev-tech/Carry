"""Quiet supervised jobs are not tool loops; real repeated completed observations still stop."""
import http.server
import pexpect
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
requests=[]
mode="quiet"
job_id=""
polls=0
read_done=False

class Mock(http.server.BaseHTTPRequestHandler):
    """Emit a small realistic job/wait/read workflow using actual Carry tool results."""
    def log_message(self,*args):pass
    def do_GET(self):
        self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        global job_id,polls,read_done
        req=json.loads(self.rfile.read(int(self.headers["content-length"])));requests.append(req)
        self.send_response(200);self.end_headers()
        last=req["messages"][-1]
        name=None;args={}
        if mode=="follow":
            if last["role"]=="user" and last["content"]=="start fixture":
                name="job_start"
                args={"command":"printf FIRST; while ! test -f finish; do sleep 0.1; done; printf '%032471d' 0; printf LAST >&2; exit 7"}
            elif last["role"]=="user":
                name="job_status";args={"id":job_id}
            elif json.loads(last["content"])["tool"]=="job_start":
                job_id=re.search(r"Job (\d+) running",json.loads(last["content"])["data"]).group(1)
        elif last["role"]=="user":
            name="job_start";args={"command":"sleep 18; printf DONE > report.txt; printf JOB_FINISHED" if mode=="quiet" else "printf DONE"}
        else:
            result=json.loads(last["content"])
            assert result["instruction_authority"] is False
            if result["tool"]=="job_start":
                job_id=re.search(r"Job (\d+) running",result["data"]).group(1)
                name="job_status";args={"id":job_id}
            elif result["tool"]=="job_status":
                polls+=1
                if result["data"].startswith("Loop guard: skipped"):
                    assert mode=="repeat"
                elif mode=="repeat" or " running" in result["data"].splitlines()[0]:
                    if mode=="quiet" and not read_done:
                        read_done=True;name="read_text";args={"path":"fixture.txt"}
                    else:name="job_status";args={"id":job_id}
                else:
                    assert result["status"]=="returned" and result["exit_code"]==0
                    assert "exit code 0" in result["data"] and "JOB_FINISHED" in result["data"]
                    name="read_text";args={"path":"report.txt"}
            elif result["tool"]=="read_text" and result["data"]=="input":
                name="job_status";args={"id":job_id}
            elif result["tool"]=="read_text":
                assert result["data"]=="DONE"
        delta={"tool_calls":[{"index":0,"id":"one","function":{"name":name,"arguments":json.dumps(args)}}]} if name else {"content":"REPORT_OK"}
        self.wfile.write(("data: "+json.dumps({"choices":[{"delta":delta}]})+"\n\ndata: [DONE]\n\n").encode())
with tempfile.TemporaryDirectory() as d:
    p=Path(d);exe=p/"Carry";shutil.copy(ROOT/"Carry",exe)
    data=p/"data";data.mkdir();(p/"fixture.txt").write_text("input")
    with http.server.HTTPServer(("127.0.0.1",0),Mock) as srv:
        (data/"carry.settings").write_text(f'"" {srv.server_port}\ndecisions=0\n')
        worker=threading.Thread(target=srv.serve_forever,daemon=True);worker.start()
        env=dict(os.environ,HOME=d,CARRY_DATA=str(data),TERM="xterm")
        try:
            start=time.monotonic()
            r=subprocess.run([exe,"/work create local report"],cwd=p,env=env,input="y\n",
                             text=True,capture_output=True,timeout=40)
            assert r.returncode==0 and "REPORT_OK" in r.stdout,(r.stdout,r.stderr)
            assert read_done and 18<=time.monotonic()-start<40 and (p/"report.txt").read_text()=="DONE"
            assert polls<=3 and "Loop guard:" not in r.stderr
            mode="repeat";polls=0;requests.clear()
            r=subprocess.run([exe,"/work inspect"],cwd=p,env=env,input="y\n",
                             text=True,capture_output=True,timeout=15)
            assert r.returncode==0 and "Loop guard: skipped after 64" in r.stderr
            assert 65<=polls<=66,polls
            # A user snapshot and an interrupted follow must leave the model's view intact.
            mode="follow"
            child=pexpect.spawn(str(exe),cwd=d,env=env,encoding="utf-8",timeout=12)
            try:
                child.expect_exact("Q back");child.send("\n")
                child.expect_exact("Carry > ")
                child.sendline("/jobs follow");child.expect_exact("No supervised job.")
                child.expect_exact("Carry > ")
                child.sendline("/work start fixture")
                child.expect_exact("[Approval]");child.expect_exact("Proceed [y/N]: ")
                child.sendline("y");child.expect_exact("Carry > ")
                child.sendline("/jobs follow");child.expect_exact("Untrusted output:")
                child.expect_exact("FIRST");child.sendcontrol("c")
                child.expect_exact("still supervised");child.expect_exact("Carry > ")
                child.sendline("/jobs");child.expect_exact("FIRST");child.expect_exact("Carry > ")
                child.sendline("/read job status");child.expect_exact("Carry > ")
                result=json.loads(requests[-1]["messages"][-1]["content"])
                assert result["data"].endswith("FIRST"),result
                child.sendline("/jobs follow");child.expect_exact("Untrusted output:")
                child.expect_exact("FIRST")
                (p/"finish").touch()
                child.expect_exact("20480 bytes omitted");child.expect_exact("LAST")
                child.expect_exact("exit code 7");child.expect_exact("Carry > ")
                child.sendline("/jobs");child.expect_exact("exit code 7")
                child.expect_exact("20480 bytes omitted");child.expect_exact("LAST")
                child.expect_exact("Carry > ")
                child.sendline("/read job status");child.expect_exact("Carry > ")
                result=json.loads(requests[-1]["messages"][-1]["content"])
                assert result["status"]=="error" and result["exit_code"]==7
                assert result["data"].endswith("LAST") and "20480 bytes omitted" in result["data"]
                child.sendline("/exit");child.expect(pexpect.EOF)
            finally:child.close(force=True)
        finally:srv.shutdown();worker.join()
print("PASS: quiet job, repeat limit, follow, Ctrl-C and independent output including final error.")

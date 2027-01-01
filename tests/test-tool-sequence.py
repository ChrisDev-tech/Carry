"""Regression: serialize parallel streamed proposals and repair incomplete responses once."""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
responses=[]
requests=[]

def call(name,args,index=0,identifier="first"):
    """Build a single indexed OpenAI-style tool delta."""
    return {"index":index,"id":identifier,"type":"function",
            "function":{"name":name,"arguments":args}}

def event(calls=None,reasoning=None,content=None,finish=None):
    """Build one streaming event, optionally with a final reason."""
    delta={}
    if calls is not None:delta["tool_calls"]=calls
    if reasoning is not None:delta["reasoning_content"]=reasoning
    if content is not None:delta["content"]=content
    return {"choices":[{"delta":delta,"finish_reason":finish}]}

class Mock(http.server.BaseHTTPRequestHandler):
    """Return queued model events and track the actual follow-up history."""
    def log_message(self,*args):pass
    def do_GET(self):
        """Serve the model ID and a local HTTP failure with misleading response text."""
        if self.path=="/missing":
            self.send_response(404);self.end_headers();self.wfile.write(b"HTTP 200");return
        self.send_response(200);self.end_headers();self.wfile.write(b'{"data":[{"id":"fixture"}]}')
    def do_POST(self):
        """Stream raw UTF-8 across transport boundaries, including malformed test frames."""
        requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.send_response(200);self.end_headers()
        if not responses:
            self.wfile.write(b'data: {"error":"unexpected request"}\n\n');return
        for item in responses.pop(0):
            payload=item if isinstance(item,bytes) else json.dumps(item,ensure_ascii=False).encode()
            line=b"data: "+payload+b"\n\n"
            split=next((i+1 for i,c in enumerate(line) if c>=128),7)
            self.wfile.write(line[:split]);self.wfile.flush();self.wfile.write(line[split:])
        self.wfile.write(b"data: [DONE]\n\n");self.wfile.flush()

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);data=root/"data";data.mkdir()
    exe=root/"Carry";shutil.copy(os.getenv("CARRY_TEST_EXE",ROOT/"Carry"),exe)
    (root/"sample.txt").write_text("one useful observation")
    with http.server.HTTPServer(("127.0.0.1",0),Mock) as srv:
        (data/"carry.settings").write_text(f'"" {srv.server_port}\nthinking=on\ndecisions=0\n')
        worker=threading.Thread(target=srv.serve_forever,daemon=True);worker.start()
        env=dict(os.environ,HOME=tmp,CARRY_DATA=str(data),TERM="xterm")
        def run(question,events,expected=0,inputs=None):
            """Invoke Carry's real CLI against a fresh mock stream sequence."""
            responses[:]=events;requests.clear()
            kw={"input":inputs} if inputs is not None else {"stdin":subprocess.DEVNULL}
            r=subprocess.run([exe,question],cwd=root,env=env,text=True,capture_output=True,timeout=20,**kw)
            assert r.returncode==expected,(r.stdout,r.stderr)
            assert not responses,responses
            return r
        try:
            # A greeting can contain non-ASCII text in the first or any subsequent delta.
            r=run("hallo",[[event(content="Hallo"),event(content=" 👋 Hoe gaat ’t?",finish="stop")]])
            assert "Hallo 👋 Hoe gaat ’t?" in r.stdout and len(requests)==1
            # Reproduce the reasoning cutoff after a tool, including raw Unicode inside arguments.
            (root/"café.txt").write_text("plaats")
            r=run("/read lees café.txt",[
                [event([call("read_text",'{"path":"café.txt"}')],finish="tool_calls")],
                [event(reasoning="Vandaag 7"),event(reasoning="°C"),event(content="Één bui ☔",finish="stop"),
                 {"choices":[],"usage":{"total_tokens":25}}]])
            assert len(requests)==2 and json.loads(requests[1]["messages"][-1]["content"])["data"]=="plaats"
            assert "Één bui ☔" in r.stdout and "Retrying" not in r.stderr
            # One frame contains two proposals. Only the valid first one is dispatched.
            r=run("/read inspect sample",[
                [event(reasoning="First inspect the input."),
                 event([call("read_text",'{"path":"sample.txt"}'),call("write_text",'{"path":"never.txt","content":"bad"}',1,"discard")],finish="tool_calls")],
                [event(content="DONE",finish="stop")],
            ])
            assert "Parallel proposals received" in r.stderr and "DONE" in r.stdout
            assert not (root/"never.txt").exists()
            obs=json.loads(requests[1]["messages"][-1]["content"])
            assert obs["parallel_proposals_discarded"] and obs["data"]=="one useful observation"
            assert len(requests[1]["messages"][-2]["tool_calls"])==1
            assert requests[1]["messages"][-1]["tool_call_id"]=="first"
            # Indexed fragments interleave. Secondary data cannot contaminate the primary arguments.
            r=run("/read inspect",[
                [event([call("read_text",'{"path":')]),
                 event([call("write_text",'{"path":"never.txt","content":"bad"}',1,"other")]),
                 event([{"index":0,"function":{"arguments":'"sample.txt"}'}}],finish="tool_calls")],
                [event(content="FRAGMENTS_OK",finish="stop")],
            ])
            assert "FRAGMENTS_OK" in r.stdout and not (root/"never.txt").exists()
            assert json.loads(requests[1]["messages"][-1]["content"])["data"]=="one useful observation"
            # Explicit indexes determine order even when the first array item is secondary.
            run("/read inspect",[
                [event([call("write_text",'{"path":"never.txt","content":"bad"}',1,"other"),
                        call("read_text",'{"path":"sample.txt"}')],finish="tool_calls"),
                 {"choices":[],"usage":{"total_tokens":66}}],
                [event(content="OK",finish="stop")],
            ])
            assert json.loads(requests[1]["messages"][-1]["content"])["data"]=="one useful observation"
            # Cancellation, filtering and new actions after a final frame are terminal failures.
            proposed=call("write_text",'{"path":"never.txt","content":"bad"}')
            for frames in ([event([proposed],finish="cancelled"),event(finish="stop")],
                           [event([proposed],finish="content_filter"),event(finish="stop")],
                           [event(finish="stop"),event([proposed],finish="tool_calls")]):
                run("/work inspect",[frames],expected=1)
                assert len(requests)==1 and not (root/"never.txt").exists()
            # Bad UTF-8 must still invalidate the whole proposal before any dispatch.
            r=run("/work inspect",[[event([proposed]),b'{"choices":[{"delta":{"content":"\xff"}}]}',
                                    event(finish="tool_calls")]],expected=1)
            assert not (root/"never.txt").exists() and len(requests)==1 and "JSON" in r.stderr
            # A printed success message must not override a real nonzero exit or HTTP failure.
            for code in (0,7):
                args=json.dumps({"command":f"printf 'Exit code 0'; exit {code}"})
                run("/work check",[[event([call("shell",args)],finish="tool_calls")],
                    [event(content="CHECKED",finish="stop")]],inputs="y\n")
                obs=json.loads(requests[1]["messages"][-1]["content"])
                assert obs["exit_code"]==code and obs["status"]==("error" if code else "returned")
            args=json.dumps({"url":f"http://127.0.0.1:{srv.server_port}/missing"})
            run("/online check",[[event([call("fetch_url",args)],finish="tool_calls")],
                [event(content="CHECKED",finish="stop")]])
            obs=json.loads(requests[1]["messages"][-1]["content"])
            assert obs["http_status"]==404 and obs["status"]=="error" and "HTTP 200" in obs["data"]
            # Plan plus another action, then a later explicit write within /work scope.
            r=run("/work list sample contents",[
                [event([call("plan_task",'{"steps":["read","write"]}'),call("write_text",'{"path":"never.txt","content":"bad"}',1,"discard")],finish="tool_calls")],
                [event([call("read_text",'{"path":"sample.txt"}')],finish="tool_calls")],
                [event([call("write_text",'{"path":"report.txt","content":"one useful observation"}')],finish="tool_calls")],
                [event(content="REPORT_OK",finish="stop")],
            ])
            assert (root/"report.txt").read_text()=="one useful observation" and not (root/"never.txt").exists()
            assert "REPORT_OK" in r.stdout
            assert "verification" not in json.loads(requests[-1]["messages"][-1]["content"])
            assert "Verification ON" not in requests[0]["messages"][0]["content"]
            # Oversized reads lead to a bounded alternative. No shell is exposed in file mode.
            (root/"large.cpp").write_text("//"+"x"*16000+"\nint answer(){return 42;}\n")
            large=call("read_text",'{"path":"large.cpp"}')
            run("/read --files lees large.cpp",[
                [event([large])],[event([large])],
                [event([call("read_function",'{"path":"large.cpp","name":"answer"}')])],
                [event(content="OK")]])
            observations=[json.loads(req["messages"][-1]["content"]) for req in requests[1:]]
            assert [obs["status"] for obs in observations]==["error","repeat_skipped","returned"]
            assert "read_lines" in observations[0]["data"] and "return 42" in observations[-1]["data"]
            assert len(requests[0]["tools"])==4 and len(requests[1]["tools"])==7
            assert all(t["function"]["name"] not in {"shell","find_program"} for t in requests[1]["tools"])
            # Discover an installed executable without ever launching it.
            program=root/"carry-fixture-bin"
            program.write_text("#!/bin/sh\ntouch accidentally-executed\n")
            program.chmod(0o700)
            env["PATH"]=str(root)+":"+env["PATH"]
            run("/read which carry-fixture-bin",[
                [event([call("find_program",'{"term":"carry-fixture-bin"}')])],[event(content="OK")]])
            assert [t["function"]["name"] for t in requests[0]["tools"]]==["find_program"]
            assert str(program)==json.loads(requests[1]["messages"][-1]["content"])["data"]
            assert not (root/"accidentally-executed").exists()
            # Opt-in verification is persistent and does not add model round trips or bypass approvals.
            with (data/"carry.settings").open("a") as settings:settings.write("verify=1\n")
            r=run("/work revise",[
                [event([call("apply_patch",'{"path":"report.txt","old":"one","new":"two"}')])],
                [event(content="OK")]])
            assert "Verified saved bytes" in r.stdout and len(requests)==2
            assert json.loads(requests[1]["messages"][-1]["content"])["verification"]=="saved bytes"
            assert "Verification ON" in requests[0]["messages"][0]["content"]
            assert (root/"report.txt").read_text()=="two useful observation"
            # Edit one bounded fragment in a full-size source file. Do not echo the file.
            source=root/"large.cpp"
            head="PRIVATE_CONTEXT".ljust(1024*1024-12000,".")
            old="x"*12000
            new="é"*6000
            source.write_text(head+old)
            source.chmod(0o750)
            def edit_result(name="apply_patch",**args):
                """Run one proposal and check that surrounding file contents stay local."""
                payload=json.dumps(dict(path=source.name,**args),ensure_ascii=False)
                result=run("/work revise",[[event([call(name,payload)])],[event(content="OK")]])
                assert len(requests)==2 and "PRIVATE_CONTEXT" not in result.stdout+result.stderr+str(requests)
                return json.loads(requests[1]["messages"][-1]["content"])
            saved=edit_result(old=old,new=new)
            assert saved.get("verification")=="saved bytes",saved
            assert source.read_text()==head+new and source.stat().st_mode&0o777==0o750
            for match,replacement,reason in [
                    (new,new+"!","12000"),("."+new,"y","12000"),("","y","Empty patch"),
                    ("..","y","unique"),("missing","y","unique"),("PRIVATE","PRIVATE!","1 MiB")]:
                error=edit_result(old=match,new=replacement)
                assert error["status"]=="error" and reason in error["data"],error
            assert edit_result("read_text")["status"]=="error"
            assert edit_result("write_text",content="short")["status"]=="error"
            assert source.read_text()==head+new
            assert edit_result(old=new,new="")["verification"]=="saved bytes"
            assert source.read_text()==head
            source.write_text("!"*(1024*1024)+"?")
            assert edit_result(old="?",new="")["status"]=="error"
            assert source.stat().st_size==1024*1024+1
            source.unlink()
            assert edit_result("write_text",content="a"*12001)["status"]=="error"
            assert not source.exists()
            # Invalid/truncated/trailing argument payloads, and reasoning-only output, recover once.
            for bad in ([event([call("write_text",'{"path":"never.txt","content":"bad"} junk')],finish="tool_calls")],
                        [event([call("write_text",'{"path":"never.txt","content":"bad"}')],finish="length")],
                        [event([proposed],finish="length"),event(finish="stop")],
                        [event([dict(proposed,type="unknown")],finish="tool_calls")],
                        [event([call("read_text",'{"path":')],finish="tool_calls")],
                        [event(reasoning="I should inspect the project.",finish="stop")]):
                r=run("/work inspect",[
                    bad,[event([call("read_text",'{"path":"sample.txt"}')],finish="tool_calls")],
                    [event(content="RECOVERED",finish="stop")],
                ])
                assert "Retrying once" in r.stderr and "RECOVERED" in r.stdout
                assert len(requests)==3 and requests[1]["chat_template_kwargs"]["enable_thinking"] is False
                assert "Previous proposal was incomplete" in requests[1]["messages"][0]["content"]
                assert "Previous proposal was incomplete" not in requests[2]["messages"][0]["content"]
                assert requests[2]["chat_template_kwargs"]["enable_thinking"] is True
                assert not (root/"never.txt").exists()
            # Repeated invalid proposals stop without a third request or unauthorized effects.
            bad=[event([call("write_text",'{"path":"never.txt","content":"bad"} junk')],finish="tool_calls")]
            r=run("/work inspect",[bad,bad],expected=1)
            assert r.stderr.count("Retrying once")==1 and "No complete answer available" in r.stderr
            assert len(requests)==2 and not (root/"never.txt").exists()
            # No implicit execution of a secondary or declined shell action.
            r=run("/read inspect",[
                [event([call("shell",'{"command":"printf bad > never.txt"}'),call("read_text",'{"path":"sample.txt"}',1,"other")],finish="tool_calls")],
                [event(content="DENIED_OK",finish="stop")],
            ])
            assert json.loads(requests[1]["messages"][-1]["content"])["data"].startswith("Denied")
            assert not (root/"never.txt").exists()
            # Keep tools available beyond 128 independent calls to the same tool.
            steps=[[event([call("find_files",json.dumps({"term":str(i)}),identifier=f"step{i}")],
                          finish="tool_calls")] for i in range(140)]
            r=run("/read count",steps+[[event(content="BOUNDARY_OK",finish="stop")]])
            assert len(requests)==141 and "BOUNDARY_OK" in r.stdout
            assert all("tools" in req for req in requests)
            assert [m["tool_call_id"] for m in requests[-1]["messages"] if m["role"]=="tool"]==[f"step{i}" for i in range(140)]
        finally:
            srv.shutdown();worker.join()
print("PASS: serial tool proposals, interleaved fragments, plan/read/write, strict JSON, bounded recovery, scope preserved.")

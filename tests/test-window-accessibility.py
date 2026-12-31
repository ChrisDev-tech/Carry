"""Contract-test the optional AT-SPI bridge without a real desktop, using injected GI fixtures."""
import contextlib
import io
import json
from pathlib import Path
import sys
import types

source=Path(__file__).resolve().parents[1]/"src/windows.hpp"
bridge=source.read_text().split('static const char* guiBridge(){return R"py(',1)[1].split(')py"',1)[0]
events=[]

class Node:
    def __init__(self,pid,role,name,children=(),actions=(),identity=""):
        self.pid,self.role,self.name=pid,role,name
        self.children,self.actions,self.identity=list(children),list(actions),identity
    def get_process_id(self):return self.pid
    def get_role_name(self):
        events.append(("role",self.pid))
        return self.role
    def get_name(self):
        events.append(("name",self.pid))
        return self.name
    def get_accessible_id(self):return self.identity
    def get_child_count(self):return len(self.children)
    def get_child_at_index(self,i):return self.children[i]
    def get_action_iface(self):return self if self.actions else None
    def get_n_actions(self):return len(self.actions)
    def get_action_name(self,i):return self.actions[i]
    def do_action(self,i):
        events.append(("action",self.pid,self.name,self.actions[i]))
        return True

owned=Node(321,"application","Owned application",[
    Node(321,"push button","Run",actions=["click"],identity="run-control"),
    Node(321,"password text","do-not-expose-this-password",actions=["click"]),
    Node(321,"entry","do-not-expose-private-entry",actions=["activate"]),
    Node(999,"push button","foreign embedded button",actions=["click"]),
    Node(321,"push button","Submit",actions=["unsupported"])
])
foreign=Node(999,"application","Private other application")
desktop=Node(0,"desktop","desktop",[foreign,owned])
atspi=types.SimpleNamespace(init=lambda:0,get_desktop=lambda n:desktop)
gi=types.ModuleType("gi");gi.require_version=lambda *a:None
repo=types.ModuleType("gi.repository");repo.Atspi=atspi;gi.repository=repo
previous={k:sys.modules.get(k) for k in ("gi","gi.repository")}
sys.modules["gi"]=gi;sys.modules["gi.repository"]=repo

def run(*args):
    original=sys.argv
    buffer=io.StringIO()
    try:
        sys.argv=["fixture",*args]
        with contextlib.redirect_stdout(buffer):
            try:exec(compile(bridge,"<embedded-atspi>","exec"),{})
            except SystemExit as exc:return exc.code,buffer.getvalue()
        return 0,buffer.getvalue()
    finally:sys.argv=original

try:
    code,out=run("321","inspect")
    assert code==0
    nodes=json.loads(out)
    assert nodes==[{"path":"/0","role":"push button","label":"Run","identity":"run-control","actions":["click"]}]
    assert not any(e[0] in ("role","name") and e[1]==999 for e in events)
    assert "private-entry" not in out and "password" not in out
    code,out=run("321","action",json.dumps(nodes[0]),"click")
    assert code==0 and events[-1]==("action",321,"Run","click")
    # Changed identity, unsupported action and foreign embedded node cannot be activated.
    owned.children[0].identity="replaced-control"
    count=len([e for e in events if e[0]=="action"])
    assert run("321","action",json.dumps(nodes[0]),"click")[0]!=0
    owned.children[0].identity="run-control"
    assert run("321","action",json.dumps(nodes[0]),"unsupported")[0]!=0
    assert run("321","action",json.dumps(dict(nodes[0],path="/3")),"click")[0]!=0
    assert len([e for e in events if e[0]=="action"])==count
    assert run("444","inspect")[0]!=0
    print("PASS: optional accessibility adapter uses exact PID, no foreign inspection, no credential/text values, verified control identity, supported single action and stale-control rejection.")
finally:
    for key,value in previous.items():
        if value is None:sys.modules.pop(key,None)
        else:sys.modules[key]=value

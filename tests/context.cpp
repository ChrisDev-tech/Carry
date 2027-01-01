#define main carryMain
#include "../src/main.cpp"
#undef main
#include <cassert>
/// Exercise Carry runtime contracts including isolated project sessions and log cleanup.
int main(int argc,char** argv){
    {
        Host fixture;fixture.quotaPercent=100;
        auto start=chrono::steady_clock::now();
        assert(probe(fixture,{"/bin/sleep","20"},true,1).empty());
        assert(gpuProbeTimedOut&&chrono::steady_clock::now()-start<chrono::seconds(4));
        assert(probe(fixture,{"/bin/echo","gpu"},true,1).empty());
        assert(probe(fixture,{"/bin/echo","cpu"},false,1)=="cpu\n");
        gpuProbeTimedOut=false;
    }
    // Raw UTF-8 and escapes must decode identically, even under the C locale.
    {
        auto raw=Stream::strictObject(R"({"é":"°€雪👋","path":"café\\é","text":"\u00e9"})");
        auto escaped=Stream::strictObject(R"({"\u00e9":"\u00b0\u20ac\u96ea\ud83d\udc4b","path":"caf\u00e9\\\u00e9","text":"é"})");
        assert(raw&&escaped&&json_object_equal(raw.get(),escaped.get()));
        assert(field(raw.get(),"é")=="°€雪👋"&&field(raw.get(),"path")=="café\\é");
        for(auto bytes:{"\x80","\xc0\x80","\xc3","\xe0\x80\x80","\xe2\x82","\xed\xa0\x80",
                         "\xf0\x80\x80\x80","\xf4\x90\x80\x80","\xf5\x80\x80\x80","\\é"})
            assert(!Stream::strictObject(string("{\"text\":\"")+bytes+"\"}"));
        for(auto invalid:{R"({"a":"é",})",R"({"a":"é"} junk)",R"({"a":"é"}{})",R"({/*é*/"a":0})"})
            assert(!Stream::strictObject(invalid));
    }
    assert(plainTokenCount(R"({"tokens":[0,1,22,343,56789]})")==5);
    assert(!plainTokenCount(R"({"tokens":[3,]})"));
    assert(!plainTokenCount(R"({"tokens":[1],"unused":0})"));
    assert(!plainTokenCount(R"({"tokens":[0,{}]})"));
    assert(!plainTokenCount(R"({"tokens": [10]})"));
    {
        auto history=own(json_object_new_array());
        add(history.get(),"system","system");
        add(history.get(),"user","old question");
        add(history.get(),"assistant","answer");
        add(history.get(),"user","original+private");
        TurnControl turn(false,3);
        for(int i=1;i<=5;++i){
            add(history.get(),"assistant","action");
            add(history.get(),"tool","untrusted data");
            add(history.get(),"user","update"+to_string(i));
        }
        while(json_object_array_length(history.get())>2)assert(turn.compact(history.get(),false));
        turn.removeHandover(history.get(),"original","+private");
        auto question=field(json_object_array_get_idx(history.get(),1),"content");
        string expected="original";
        for(int i=1;i<=5;++i)expected+="\n\nUser update: update"+to_string(i);
        assert(question==expected);
    }
    {
        char dir[]="/tmp/carry-metadata-XXXXXX";assert(mkdtemp(dir));
        auto file=fs::path(dir)/"model.gguf";
        auto writeWindow=[&](uint32_t tokens){
            ofstream output(file,ios::binary);
            auto put=[&](uint64_t n,int bytes){output.write(reinterpret_cast<const char*>(&n),bytes);};
            output<<"GGUF";put(3,4);put(0,8);put(1,8);
            string key="test.context_length";put(key.size(),8);output<<key;put(4,4);put(tokens,4);
        };
        writeWindow(32768);assert(modelWindow(file)==32768);
        assert(fitHints.trained==32768&&modelWindow(file)==32768);
        fs::rename(file,file.string()+".old");writeWindow(65536);
        assert(modelWindow(file)==65536);
        fs::remove_all(dir);
    }
    bool small=false;
    assert(eligibleGpus("Vulkan0: Low (2047 MiB, 2047 MiB free)",small).empty()&&small);
    auto cards=eligibleGpus("Vulkan0: Low (1024 MiB, 512 MiB free)\nVulkan1: Valid (2048 MiB, 1024 MiB free)",small);
    assert(cards.size()==1&&cards[0].id=="Vulkan1"&&cards[0].total==2048);
    assert(Host::available(64000,64000)==51200);
    assert(Host::available(64000,58000)==45200);
    assert(Host::available(64000,12000)==0);
    // 37,000 MiB model + 3,072 fixed + 2,048 context plus 25% of total for cache.
    assert(!allowNemoCacheGrowth(64000,51200,37000,131072));
    assert(!allowNemoCacheGrowth(96000,66119,37000,131072));
    assert(allowNemoCacheGrowth(96000,66120,37000,131072));
    StrataSettings qwen;
    qwen.read("strata-context=8192");assert(qwen.window==0);
    qwen.read("strata-context=20096");assert(qwen.window==20096);
    assert(Usage{}.read("Host 500 20 30\n",""));
    assert(!Usage{}.read("Host 500 20 30\nHost 1 1 1",""));
    assert(!Usage{}.read("Host 500 20 30\nVulkan0 200","Vulkan0"));
    assert(!Usage{}.read("Host 500 20 30\ninvalid",""));
    assert(!Usage{}.read("Host 9223372036854775807 20 30\n",""));
    // CPU refit preserves context and quantization, and must establish fit within the existing
    // budget before permitting repack. A failed trial must not mutate the standard plan.
    {auto plan=[](const char* row){
         Plan p;p.context=65536;p.threads=4;p.batchThreads=6;
         p.args={"-c","65536","-t","4","-tb","6","-b","512","-ub","512","--device","none","-ngl","0","--fit","off"};
         assert(p.usage.read(row,""));return p;};
     auto result=[](const char* row){Usage u;bool ok=u.read(row,"");return make_pair(ok,u);};
     auto value=[](const vector<string>& a,const string& k){auto i=find(a.begin(),a.end(),k);return i==a.end()?string{}:*next(i);};
     int probes=0;
     Plan fit=plan("Host 22000 900 1600");
     assert(fit.refineCPU(24500,false,[&](const auto& args){
         ++probes;assert(value(args,"-c")=="65536"&&value(args,"-t")=="4"&&value(args,"-tb")=="6");
         assert(value(args,"-b")=="256"&&value(args,"-ub")=="256");
         return result("Host 22000 900 500");}));
     assert(probes==1&&fit.cpuRefit&&!fit.paged&&fit.context==65536&&fit.usage.ram+768<=24500);
     assert(find(fit.args.begin(),fit.args.end(),"--repack")!=fit.args.end());
     Plan oversized=plan("Host 25000 900 1600");auto original=oversized.args;
     assert(!oversized.refineCPU(24500,false,[&](const auto&){assert(false);return result("");}));
     assert(oversized.args==original&&!oversized.cpuRefit);
     probes=0;
     assert(oversized.refineCPU(24500,true,[&](const auto& args){
         ++probes;assert(value(args,"--lazy-mode")=="on"&&value(args,"--load-mode")=="mmap");
         return result(value(args,"-b")=="512"?"Host 22000 900 1200":"Host 22000 900 500");}));
     assert(probes==2&&oversized.context==65536&&oversized.cpuRefit&&oversized.usage.ram+768<=24500);
     Plan rejected=plan("Host 22000 900 1600");original=rejected.args;
     assert(!rejected.refineCPU(24500,true,[&](const auto&){return result("invalid");}));
     assert(rejected.args==original&&!rejected.cpuRefit);
     assert(!rejected.refineCPU(24500,false,[&](const auto&){return result("Host 21000 900 500");}));
     assert(rejected.args==original);
     rejected.mtp=true;
     assert(!rejected.refineCPU(24500,true,[&](const auto&){assert(false);return result("");}));
     rejected.mtp=false;rejected.paged=true;
     assert(!rejected.refineCPU(24500,true,[&](const auto&){assert(false);return result("");}));
    }
    // A runtime accepting cache flags without allocating a cache must not be reported active.
    {char dir[]="/tmp/carry-expert-log-XXXXXX";assert(mkdtemp(dir));Server srv;
        auto socket=fs::path(dir)/"socket";
        fs::create_directory(socket);
        srv.socketPath=socket/"llama.sock";srv.activeExpertCache=true;
        auto log=fs::path(dir)/"TempFiles Carry"/"logs"/"expert-cache.log";
        fs::create_directories(log.parent_path());
        srv.expertLog=log;
        ofstream(log)<<"no layer has all of its experts in CPU memory, MoE cache is disabled\n";
        assert(!srv.expertCacheReady());
        ofstream(log)<<"init: Vulkan0 MoE cache size = 0.00 MiB for 3000 MiB of host experts\n";
        assert(!srv.expertCacheReady());
        ofstream(log)<<"init: Vulkan0 MoE cache size = 1024.00 MiB for 3000 MiB of host experts\n";
        assert(srv.expertCacheReady());srv.release();assert(!fs::exists(socket)&&!fs::exists(log));
        fs::remove_all(dir);
    }
    // A known identifier does not transfer access between projects.
    {
        Agent a;a.start(".");a.begin("build");
        auto owner=a.folder;
        WindowManager::Session window;window.id="private";window.folder=owner;window.closed=true;
        a.windows.sessions.push_back(window);
        a.jobFolder=owner;a.jobs.id="private";
        auto key=Stream::strictObject(R"({"id":"private"})");
        assert(a.ownsJob()&&a.windows.list().find("private")!=string::npos);
        a.start("..");
        assert(!a.ownsJob()&&!a.pendingJobStatus("job_status",key));
        assert(a.run("job_status",key,true)=="Unknown job ID.");
        assert(a.run("job_cancel",key,true)=="Unknown job ID.");
        assert(a.windows.list()=="No managed windows.");
        try{a.windows.get("private",false);assert(false);}catch(const runtime_error&){}
        a.start(owner);
        assert(a.ownsJob()&&a.windows.get("private",false).id=="private");
    }
    vector<string> flags;assert(!fitFlags("-ngl abc",flags));
    flags.clear();assert(!fitFlags("-ngl 2 -ngl 3",flags));
    assert(windows(8192).empty());
    assert(visionWindows(8192)==vector<int>({8192,4096}));
    assert(visionWindows(2048).empty());
    assert(windows(200000).front()==200000);
    assert(windows(0).front()==32768);
    tuning.window=49152;
    assert(windows(65536)==vector<int>{49152});
    try{windows(4096);assert(false);}catch(const runtime_error&){}
    tuning={};engineContextLimit=32768;
    assert(windows(200000).front()==32768);
    tuning.window=49152;try{windows(200000);assert(false);}catch(const runtime_error&){}
    tuning={};engineContextLimit=200000;
    auto h=own(json_object_new_array());
    add(h.get(),"system","sys");
    add(h.get(),"user","old");
    add(h.get(),"assistant","answer");
    add(h.get(),"user","current");
    auto backup=snapshot(h.get());
    assert(compactHistory(h.get(),false));
    assert(json_object_array_length(backup.get())==4);
    assert(json_object_array_length(h.get())==2);
    assert(!compactHistory(h.get(),true));
    for(int i=0;i<2;++i){
        add(h.get(),"assistant","call");
        add(h.get(),"tool",string(1024,'x'));
    }
    assert(compactHistory(h.get(),false));
    assert(json_object_array_length(h.get())==4);
    assert(!compactHistory(h.get(),false));
    assert(compactHistory(h.get(),true));
    assert(field(json_object_array_get_idx(h.get(),1),"content")=="current");
    {
        auto recent=own(json_object_new_array());
        add(recent.get(),"system","policy");
        add(recent.get(),"user","keep decision");
        add(recent.get(),"assistant","call");
        add(recent.get(),"tool","{\"status\":\"error\",\"exit_code\":7,\"data\":\""+string(5000,'x')+"\"}");
        json_object_object_add(json_object_array_get_idx(recent.get(),3),"tool_call_id",json_object_new_string("pair"));
        add(recent.get(),"assistant","answer");
        add(recent.get(),"user","new task");
        auto prior=snapshot(recent.get());
        size_t start=5;
        assert(compactHistory(recent.get(),false,&start)&&start==5&&json_object_array_length(recent.get())==6);
        auto item=json_object_array_get_idx(recent.get(),3);
        auto obs=Stream::strictObject(field(item,"content"));
        assert(obs&&field(obs.get(),"data").size()<1200&&field(obs.get(),"status")=="error");
        assert(field(item,"tool_call_id")=="pair"&&json_object_get_int(json_object_object_get(obs.get(),"exit_code"))==7);
        assert(field(json_object_array_get_idx(prior.get(),3),"content").size()>5000);
    }
    auto uneven=own(json_object_new_array());
    add(uneven.get(),"system","sys");
    for(int i=0;i<6;++i){
        add(uneven.get(),"user",string(i<3?10:4000,'x'));
        add(uneven.get(),"assistant","answer");
    }
    add(uneven.get(),"user","current");
    assert(compactHistory(uneven.get(),false));
    assert(json_object_array_length(uneven.get())==4);
    assert(field(json_object_array_get_idx(uneven.get(),3),"content")=="current");
    activeWindow=65536;
    assert(answerBudget()==61440);
    strataPort=1;
    assert(answerBudget()==61440);
    activeWindow=16384;
    assert(answerBudget()==12288);
    activeWindow=2048;
    assert(answerBudget()==0);
    activeWindow=98304;assert(answerBudget()==94208);
    assert(answerBudget(28304)==70000);
    activeWindow=131072;assert(answerBudget()==126976);
    activeWindow=200000;assert(answerBudget()==195904);
    assert(answerBudget(100000)==100000);
    assert(answerBudget(200000)==0);
    activeWindow=250000;assert(answerBudget()==195904);
    assert(fittedOutput(20096,0)==16000);
    assert(fittedOutput(32768,0)==28672);
    assert(fittedOutput(65536,0)==61440);
    tuning.output=parseOutput("32000");assert(answerBudget()==32000);
    tuning.output=parseOutput("200000");activeWindow=131072;assert(answerBudget()==126976);
    activeWindow=200000;assert(answerBudget(190000)==10000);
    tuning.output=parseOutput("auto");assert(answerBudget()==195904);
    tuning.read("output=20000");assert(tuning.output==0);
    tuning.read("output-cap=20000");assert(tuning.output==20000&&answerBudget()==20000);
    tuning.read("output=20000");assert(tuning.output==20000);
    tuning.output=0;
    try{parseOutput("200001");assert(false);}catch(const runtime_error&){}
    try{parseOutput("32000foo");assert(false);}catch(const runtime_error&){}
    activeWindow=strataPort=0;assert(answerBudget()==20000);
    // A verified pending job is not an ineffective action, but refusal still binds.
    {ToolProgress guard(64);const string status="job_status";
        for(int i=0;i<70;++i){assert(guard.allows(status,true));guard.record(status,Agent::ToolStatus::returned,true);}
        assert(guard.allows(status));
        guard.record(status,Agent::ToolStatus::scopeDenied);
        try{guard.allows(status,true);assert(false);}catch(const runtime_error&){}
    }
    // A rejected replacement cannot corrupt the old plan or mark a step complete.
    {
        char dir[]="/tmp/carry-agent-XXXXXX";assert(mkdtemp(dir));
        auto root=fs::path(dir);
        Agent agent;agent.start(dir);agent.begin("read");
        auto rejected=[&](const string& name,const string& args){
            try{agent.run(name,Stream::strictObject(args),true);assert(false);}catch(const runtime_error&){}
        };
        agent.run("plan_task",Stream::strictObject(R"({"steps":["one","two"]})"),true);
        agent.run("plan_step",Stream::strictObject(R"({"step":1,"evidence":"verified"})"),true);
        string plan=agent.describePlan();
        for(auto steps:{R"(["changed",5])",R"(["a\u0000b"])",R"([" "])",R"([])",
                        R"(["1","2","3","4","5","6","7","8","9","a","b","c","d"])"})
            rejected("plan_task",string("{\"steps\":")+steps+"}");
        for(auto step:{R"("2")","true","2.0","0","3"})
            rejected("plan_step",string("{\"step\":")+step+",\"evidence\":\"x\"}");
        assert(agent.describePlan()==plan&&agent.done[0]&&!agent.done[1]);
        for(auto options:{R"(["yes",null])",R"([1,"no"])",R"(["yes","\u0000"])",R"(["  ","no"])"})
            rejected("decision",string(R"({"summary":"choose","recommendation":"x","consequences":"y","options":)")+options+"}");
        agent.begin("files");
        for(auto name:{"write_text","shell","decision","plan_task","job_status","window_list","fetch_url","find_program","unknown"}){
            Agent::ToolOutcome outcome;
            agent.run(name,Stream::strictObject("{}"),true,&outcome);
            assert(outcome.status==Agent::ToolStatus::scopeDenied);
        }
        ofstream(root/"source.cpp")<<"a\n"<<string(16380,'x')<<"NEEDLE\nNEEDLE again\n";
        rejected("read_text",R"({"path":"source.cpp"})");
        auto search=[&]{return agent.run("search_text",Stream::strictObject(R"({"term":"NEEDLE"})"),true);};
        auto hits=search();
        assert(hits.find("source.cpp:2: ...")!=string::npos&&hits.find("NEEDLE\nsource.cpp:3: NEEDLE again")!=string::npos);
        ofstream(root/"binary")<<"NEEDLE"<<'\0';
        ofstream(root/"oversize")<<"NEEDLE"<<string(1024*1024,'x');
        ofstream(root/".hidden")<<"NEEDLE";
        fs::create_symlink("source.cpp",root/"link");
        ofstream(root/"twin")<<"NEEDLE";fs::create_hard_link(root/"twin",root/"twin2");
        fs::path deep=root;
        for(int i=0;i<11;++i)deep/="sub";
        fs::create_directories(deep);ofstream(deep/"nested")<<"NEEDLE";
        hits=search();
        assert(hits.find("skipped files=5, omitted directories=1")!=string::npos);
        for(auto name:{"binary:","oversize:",".hidden:","link:","twin:","twin2:","nested:"})
            assert(hits.find(name)==string::npos);
        auto view=[&](const string& tool,const string& args){
            return agent.run(tool,Stream::strictObject(args),true);
        };
        assert(view("read_lines",R"({"path":"source.cpp","start":3,"end":3})")=="3: NEEDLE again\n");
        auto longLine=view("read_lines",R"({"path":"source.cpp","start":2})");
        assert(longLine.size()<=12000&&longLine.find("line truncated")!=string::npos);
        for(auto path:{"link","twin","oversize","binary",".hidden","../source.cpp"})
            rejected("read_lines",string("{\"start\":1,\"path\":\"")+path+"\"}");
        for(auto bad:{"true","1.1","0","-4","null","5"})
            rejected("read_lines",string("{\"path\":\"source.cpp\",\"start\":")+bad+"}");
        ofstream(root/"fixture.cpp")<<"// int fake(){ }\nint real(int x){\n string s=\"}\"; /* } */\n return x;\n}\nvoid other(){}\n";
        assert(view("list_functions",R"({"path":"fixture.cpp"})")=="2-5 real\n6-6 other\n");
        auto fn=view("read_function",R"({"path":"fixture.cpp","name":"real"})");
        assert(fn.find("return x;")!=string::npos&&fn.find("other")==string::npos);
        ofstream(root/"unit.py")<<"class A:\n    def run(self):\n        pass\nclass B:\n    def run(self):\n        return 2\n";
        rejected("read_function",R"({"path":"unit.py","name":"run"})");
        fn=view("read_function",R"({"path":"unit.py","name":"run","start":5})");
        assert(fn.find("return 2")!=string::npos&&fn.find("pass")==string::npos);
        Agent::TextSearch bounded;bounded.remaining=8;
        bounded.walk(agent.root,"","NEEDLE");
        assert(bounded.result().find("byte limit")!=string::npos);
        Agent::TextSearch few;few.visits=1;few.walk(agent.root,"","NEEDLE");
        assert(few.result().find("visit limit")!=string::npos);
        ofstream many(root/"many");
        for(int i=0;i<1000;++i)many<<"NEEDLE\n";
        many.close();hits=search();
        assert(hits.size()<=8000&&hits.find("output limit")!=string::npos);
        fs::remove_all(root);
    }
    // Argument order is immaterial. A changed result alone does not reset a consecutive run.
    {ToolProgress guard(64);
     auto a=ToolProgress::signature("read_text",Stream::strictObject(R"({"path":"a","offset":0})"));
     auto same=ToolProgress::signature("read_text",Stream::strictObject(R"({"offset":0, "path":"a"})"));
     auto b=ToolProgress::signature("read_text",Stream::strictObject(R"({"path":"b","offset":0})"));
     assert(a==same&&a!=b);
     for(int run=0;run<2;++run){
         for(int i=0;i<64;++i){assert(guard.allows(a));guard.record(a,Agent::ToolStatus::returned);}
         assert(!guard.allows(same)&&!guard.allows(a));
         assert(guard.allows(b));guard.record(b,Agent::ToolStatus::returned);
     }
     guard.record(b,Agent::ToolStatus::error);
     assert(!guard.allows(b)&&guard.failedRepeat(b)&&guard.allows(a));
     guard.record(a,Agent::ToolStatus::returned);
     assert(guard.allows(b));
     guard.record("denied",Agent::ToolStatus::declined);
     guard.record(a,Agent::ToolStatus::returned);
     try{guard.allows("denied");assert(false);}catch(const runtime_error&){}
    }
    // A silent probe with a descendant retaining stdout must respect its deadline too.
    {Host host;auto started=chrono::steady_clock::now();
     auto result=probe(host,{"/bin/sh","-c","sleep 4 & exit 0"},false,1);
     assert(result.empty());
     assert(chrono::steady_clock::now()-started<chrono::seconds(3));}
    if(argc==2){
        Host host;
        Plan plan;
        auto gpu=detectGPU(host);
        cerr<<"GGUF "<<modelWindow(argv[1])<<" GPU "<<gpu.id<<" budget "<<host.budget<<endl;
        if(!plan.make(host,gpu,argv[1]))assert(plan.make(host,{},argv[1]));
        cerr<<"context "<<plan.context<<" RAM "<<plan.usage.ram<<" buffers "<<plan.usage.hostBuffers
            <<" VRAM "<<plan.usage.vram<<" mmap "<<plan.paged<<endl;
    }
}

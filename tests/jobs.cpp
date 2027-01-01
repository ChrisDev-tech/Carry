#define main carryMain
#include "../src/main.cpp"
#undef main
#include <cassert>

/// Check byte boundaries, a lagging viewer, and independent terminal/model status delivery.
int main(){
    setlocale(LC_ALL,"C.UTF-8");
    JobOutput sample;
    string prefix(1999,'a');
    prefix+="ë";
    sample.append(prefix.data(),prefix.size());
    assert(sample.since(0)==prefix);
    string rest(12000-prefix.size(),'t');
    sample.append(rest.data(),rest.size());
    assert(sample.since(0)==prefix+rest);
    sample.append("Z",1);
    assert(sample.since(0).find("12001 bytes received | 1 bytes omitted")!=string::npos);
    assert(sample.since(12000)=="Z");
    string burst(45000,'z');
    sample.append(burst.data(),burst.size());
    assert(sample.head.size()==2000&&sample.tail==string(10000,'z'));
    assert(sample.since(12001).find("35000 bytes omitted")!=string::npos);
    assert(sample.since(sample.total).empty());

    JobManager job;
    int fd=open(".",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    assert(fd>=0);
    job.start(fd,"printf JOB_OK");
    for(int i=0;i<100&&job.active();++i)this_thread::sleep_for(chrono::milliseconds(10));
    auto result=job.check(job.id);
    assert(result.find("JOB_OK")!=string::npos&&result.find("exit code 0")!=string::npos);
    assert(job.pending(job.id)&&job.reportedBytes==0);
    assert(job.waitStatus(job.id,chrono::steady_clock::now())==result);
    assert(!job.pending(job.id));

    job.start(fd,"printf FIRST; printf '%032471d' 0; printf LAST >&2; exit 7");
    for(int i=0;i<200&&job.active();++i)this_thread::sleep_for(chrono::milliseconds(10));
    result=job.check(job.id);
    assert(result.find("FIRST")!=string::npos&&result.find("LAST")!=string::npos);
    assert(result.find("32480 bytes received | 20480 bytes omitted")!=string::npos);
    assert(job.pending(job.id)&&job.waitStatus(job.id,chrono::steady_clock::now())==result);
    assert(job.status==7&&!job.pending(job.id));

    job.start(fd,"sleep 10");
    result=job.cancel(job.id);
    assert(result.find("exit code 137")!=string::npos&&!job.pending(job.id));
    close(fd);
}

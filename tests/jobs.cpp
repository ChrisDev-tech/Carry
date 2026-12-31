#define main carryMain
#include "../src/main.cpp"
#undef main
#include <cassert>
int main(){JobManager j;int fd=open(".",O_DIRECTORY|O_RDONLY|O_CLOEXEC);assert(fd>=0);j.start(fd,"printf JOB_OK");for(int i=0;i<100&&j.active();++i)this_thread::sleep_for(chrono::milliseconds(10));auto result=j.check(j.id);assert(result.find("JOB_OK")!=string::npos&&result.find("exit code 0")!=string::npos);j.start(fd,"sleep 10");result=j.cancel(j.id);assert(result.find("exit code 137")!=string::npos);close(fd);}

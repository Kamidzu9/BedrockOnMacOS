/* A real Rosetta/Wine wait whose event is signaled normally after 6.5 seconds. */
#include <windows.h>
#include <stdio.h>
#include <string.h>
static HANDLE event_handle, sem, worker_gate;
static int lifecycle;
static DWORD WINAPI idle_thread(void *unused) {(void)unused;WaitForSingleObject(worker_gate,15000);return 0;}
static DWORD WINAPI signal_thread(void *unused) {
    HANDLE signal=event_handle;
    (void)unused;
    if(lifecycle) {
        HANDLE noise=CreateEventW(NULL,TRUE,FALSE,NULL);
        Sleep(250);
        if(!DuplicateHandle(GetCurrentProcess(),event_handle,GetCurrentProcess(),&signal,0,FALSE,DUPLICATE_SAME_ACCESS))return 9;
        for(unsigned i=0;i<60000;i++){SetEvent(noise);ResetEvent(noise);}
        CloseHandle(noise);
        printf("SYNC_LIFECYCLE alias=%p signal_thread=%lu\n",signal,GetCurrentThreadId());fflush(stdout);
    }
    Sleep(6500); SetEvent(signal);
    if(lifecycle)CloseHandle(signal);
    ReleaseSemaphore(sem,1,NULL);if(worker_gate)SetEvent(worker_gate);return 0;
}
int main(int argc,char **argv) {
    DWORD result; HANDLE worker; LARGE_INTEGER start,end,freq;
    HANDLE churn[128];unsigned count=0;
    lifecycle=argc>1 && !strcmp(argv[1],"--lifecycle");
    if(lifecycle) {
        HRESULT (WINAPI *set_name)(HANDLE,PCWSTR)=(void*)GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"SetThreadDescription");
        if(set_name)set_name(GetCurrentThread(),L"MINECRAFT MAIN THREAD");
    }
    event_handle=CreateEventW(NULL,TRUE,FALSE,NULL);sem=CreateSemaphoreW(NULL,0,2,NULL);
    if(!event_handle || !sem)return 2;
    if(argc>1 && !strcmp(argv[1],"--churn")) {
        HRESULT (WINAPI *set_name)(HANDLE,PCWSTR)=(void*)GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"SetThreadDescription");
        if(set_name)set_name(GetCurrentThread(),L"MINECRAFT MAIN THREAD");
        WaitForSingleObject(event_handle,0); /* Leave the original TLS slot inactive. */
        worker_gate=CreateEventW(NULL,TRUE,FALSE,NULL);
        if(!worker_gate)return 5;
        for(;count<128;count++)if(!(churn[count]=CreateThread(NULL,0,idle_thread,NULL,0,NULL)))return 6;
    }
    if(lifecycle)ResetEvent(event_handle);
    worker=CreateThread(NULL,0,signal_thread,NULL,0,NULL);
    QueryPerformanceCounter(&start);QueryPerformanceFrequency(&freq);
    printf("SYNC_PROBE_BEGIN event=%p\n",event_handle);fflush(stdout);
    printf("SYNC_PROBE_THREAD wine_id=%lu churn=%u\n",GetCurrentThreadId(),count);fflush(stdout);
    result=WaitForSingleObject(event_handle,lifecycle?60000:15000);QueryPerformanceCounter(&end);
    printf("SYNC_PROBE event=%p status=%lu elapsed_ms=%.0f\n",event_handle,result,(end.QuadPart-start.QuadPart)*1000.0/freq.QuadPart);
    if(result!=WAIT_OBJECT_0)return 3;
    if(WaitForSingleObject(sem,3000)!=WAIT_OBJECT_0)return 4;
    WaitForSingleObject(worker,3000);CloseHandle(worker);ResetEvent(event_handle);
    for(unsigned i=0;i<count;i++){WaitForSingleObject(churn[i],3000);CloseHandle(churn[i]);}
    if(worker_gate)CloseHandle(worker_gate);
    Sleep(6000); /* Let the background snapshot observe wait completion. */
    CloseHandle(event_handle);CloseHandle(sem);
    if(lifecycle)Sleep(1500);
    puts("SYNC_PROBE PASS");return 0;
}

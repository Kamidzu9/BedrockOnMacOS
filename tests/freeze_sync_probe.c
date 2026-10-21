/* A real Rosetta/Wine wait whose event is signaled normally after 6.5 seconds. */
#include <windows.h>
#include <stdio.h>
static HANDLE event_handle, sem;
static DWORD WINAPI signal_thread(void *unused) {
    (void)unused; Sleep(6500); SetEvent(event_handle); ReleaseSemaphore(sem,1,NULL);return 0;
}
int main(void) {
    DWORD result; HANDLE worker; LARGE_INTEGER start,end,freq;
    event_handle=CreateEventW(NULL,TRUE,FALSE,NULL);sem=CreateSemaphoreW(NULL,0,2,NULL);
    if(!event_handle || !sem)return 2;
    worker=CreateThread(NULL,0,signal_thread,NULL,0,NULL);
    QueryPerformanceCounter(&start);QueryPerformanceFrequency(&freq);
    printf("SYNC_PROBE_BEGIN event=%p\n",event_handle);fflush(stdout);
    result=WaitForSingleObject(event_handle,15000);QueryPerformanceCounter(&end);
    printf("SYNC_PROBE event=%p status=%lu elapsed_ms=%.0f\n",event_handle,result,(end.QuadPart-start.QuadPart)*1000.0/freq.QuadPart);
    if(result!=WAIT_OBJECT_0)return 3;
    if(WaitForSingleObject(sem,3000)!=WAIT_OBJECT_0)return 4;
    WaitForSingleObject(worker,3000);CloseHandle(worker);ResetEvent(event_handle);
    Sleep(6000); /* Let the background snapshot observe wait completion. */
    CloseHandle(event_handle);CloseHandle(sem);
    puts("SYNC_PROBE PASS");return 0;
}

/* Deterministic regression: live Wine TIDs 36 and 548 must never share TLS slots. */
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <pthread.h>
typedef void *HANDLE;
typedef unsigned NTSTATUS;
typedef uint16_t WCHAR;
typedef struct {long long QuadPart;} LARGE_INTEGER;
typedef struct list {struct list *Flink,*Blink;} LIST_ENTRY;
typedef struct {unsigned short Length;WCHAR *Buffer;} TEST_STRING;
typedef struct {LIST_ENTRY InLoadOrderModuleList;} PEB_LDR_DATA;
typedef struct {LIST_ENTRY InLoadOrderLinks;void *DllBase;unsigned SizeOfImage;TEST_STRING BaseDllName;} LDR_DATA_TABLE_ENTRY;
typedef struct {PEB_LDR_DATA *LdrData;void *ImageBaseAddress;} TEST_PEB;
typedef struct {struct {HANDLE UniqueThread;} ClientId;TEST_PEB *Peb;} TEST_TEB;
static __thread TEST_TEB test_teb;
static __thread TEST_PEB test_peb;
#define NtCurrentProcess() ((HANDLE)(intptr_t)-1)
#define NtCurrentTeb() (&test_teb)
#define HandleToULong(x) ((unsigned)(uintptr_t)(x))
#ifdef BOM_SYNC_LEGACY
void bom_sync_context(uint64_t *rip,uint64_t *rsp,uint64_t *rbp) {*rip=*rsp=*rbp=0;}
#else
void bom_sync_context(uint64_t *rip,uint64_t *rsp,uint64_t *rbp,unsigned *syscall_id) {*rip=*rsp=*rbp=0;*syscall_id=123;}
#endif
#ifndef BOM_SYNC_HEADER
#define BOM_SYNC_HEADER "../native/diagnostics/bom_sync_trace.h"
#endif
#define BOM_SYNC_TEST 1
#include BOM_SYNC_HEADER
static pthread_mutex_t gate=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed=PTHREAD_COND_INITIALIZER;
static int ready,done,other_slot;
static void set_tid(unsigned tid) {test_teb.ClientId.UniqueThread=(HANDLE)(uintptr_t)tid;test_teb.Peb=&test_peb;}
static void *other(void *unused) {
    HANDLE h=(HANDLE)0x548;(void)unused;set_tid(548);
    other_slot=bom_begin("other",1,&h,0,NULL,NULL);
    pthread_mutex_lock(&gate);ready=1;pthread_cond_broadcast(&changed);
    while(!done)pthread_cond_wait(&changed,&gate);pthread_mutex_unlock(&gate);
    bom_end(other_slot,0);
#ifndef BOM_SYNC_LEGACY
    bom_sync_thread_exit();
#endif
    return NULL;
}
int main(void) {
    pthread_t worker;HANDLE h=(HANDLE)0x36;int first,current;
    bom_enabled=1;
#ifndef BOM_SYNC_LEGACY
    set_tid(0);if(bom_begin("before_thread_init",0,NULL,0,NULL,NULL)!=-1 || bom_slot!=-1)return 3;
#endif
    set_tid(36);
    first=bom_begin("first",1,&h,0,NULL,NULL);bom_end(first,0);
    pthread_create(&worker,NULL,other,NULL);
    pthread_mutex_lock(&gate);while(!ready)pthread_cond_wait(&changed,&gate);pthread_mutex_unlock(&gate);
    current=bom_begin("main",1,&h,0,NULL,NULL);
    int failed=current<0 || current==other_slot;
    printf("main_first=%d main_current=%d other=%d dropped=%llu %s\n",first,current,other_slot,(unsigned long long)atomic_load(&bom_dropped),failed?"FAIL":"PASS");
    if(current>=0)bom_end(current,0);
    pthread_mutex_lock(&gate);done=1;pthread_cond_broadcast(&changed);pthread_mutex_unlock(&gate);pthread_join(worker,NULL);
#ifndef BOM_SYNC_LEGACY
    if(atomic_load(&bom_waits[other_slot].owner)!=0)failed=1;
    FILE *out=fopen("artifacts/freeze-sync-slots.json","w");if(out){bom_dump(out);fclose(out);}
    bom_sync_thread_exit();
#endif
    return failed;
}

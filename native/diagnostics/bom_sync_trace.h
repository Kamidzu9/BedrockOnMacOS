/* LGPL-2.1-or-later. Diagnostic-only Wine Unix integration.
 * No allocation, I/O, symbol lookup or waiting for a lock on syscall paths.
 * Contention/capacity loses diagnostic records, never delays a Wine operation. */
#include <stdatomic.h>
#include <pthread.h>
#include <dlfcn.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>

#define BOM_WAITS 512
#define BOM_OBJECTS 4096
#define BOM_EVENTS 8192
#define BOM_HANDLES 64
struct bom_wait {
    atomic_int lock;
    atomic_uint owner;
    unsigned tid, count, all, phase;
    uint64_t native_tid;
    uint64_t id, handles[BOM_HANDLES], rip, rsp, rbp, caller, image;
    unsigned syscall_id;
    double start;
    long long timeout;
    int infinite; atomic_int active;
    char api[40], name[64];
};
struct bom_object { atomic_int lock; uint64_t handle, generation; unsigned type, signal_tid, owner;
                    double signaled; int state; };
struct bom_event { atomic_int lock; uint64_t sequence, handle, wait_id, generation; unsigned tid, op, status;
                   double time, duration; };
static struct bom_wait bom_waits[BOM_WAITS];
static struct bom_object bom_objects[BOM_OBJECTS];
static struct bom_event bom_events[BOM_EVENTS];
static atomic_ullong bom_sequence, bom_dropped, bom_ldr;
static atomic_ullong bom_events_written, bom_event_overwrites, bom_begin_contended, bom_capacity, bom_nested;
static int bom_enabled;
static double bom_threshold = 5;
static char bom_directory[PATH_MAX];
static __thread int bom_slot = -1;
static __thread char bom_name[64];
static __thread uint64_t bom_native_tid;
extern void bom_sync_context(uint64_t *rip, uint64_t *rsp, uint64_t *rbp, unsigned *syscall_id);
static double bom_now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static int bom_lock(atomic_int *lock) { int expected=0; return atomic_compare_exchange_strong(lock, &expected, 1); }
static void bom_unlock(atomic_int *lock) { atomic_store(lock, 0); }
static unsigned bom_tid(void) { return HandleToULong(NtCurrentTeb()->ClientId.UniqueThread); }
static void bom_event(unsigned op, uint64_t handle, unsigned status, uint64_t wait, double duration, uint64_t generation)
{
    uint64_t seq = atomic_fetch_add(&bom_sequence,1)+1;
    struct bom_event *e=&bom_events[seq%BOM_EVENTS];
    if (!bom_lock(&e->lock)) { atomic_fetch_add(&bom_dropped,1); return; }
    if(e->sequence)atomic_fetch_add(&bom_event_overwrites,1);
    e->sequence=seq; e->time=bom_now(); e->tid=bom_tid(); e->op=op; e->handle=handle;e->generation=generation;
    e->status=status; e->wait_id=wait; e->duration=duration; bom_unlock(&e->lock);
    atomic_fetch_add(&bom_events_written,1);
}
/* type: 1 event, 2 semaphore, 3 mutant. op: 1 create, 2 signal,
 * 3 reset, 4 release, 5 acquired, 6 close, 7 wait-end, 8 address wake. */
static void bom_object(unsigned op, HANDLE handle, unsigned type, int state)
{
    struct bom_object *o;
    uint64_t h=(uintptr_t)handle,generation;
    if (!bom_enabled) return;
    o=&bom_objects[(h>>2)%BOM_OBJECTS];
    if (!bom_lock(&o->lock)) { atomic_fetch_add(&bom_dropped,1); return; }
    if (op==1 || o->handle!=h) {
        o->handle=h; o->type=type; o->generation=atomic_fetch_add(&bom_sequence,1)+1;
        o->signal_tid=o->owner=0; o->signaled=0; o->state=-1;
    }
    if (type) o->type=type;
    if (op==1 || op==3) o->state=state;
    if (op==1 && type==3 && state) o->owner=bom_tid();
    if (op==2 || op==4) { o->signal_tid=bom_tid(); o->signaled=bom_now(); o->state=state; }
    if (op==4 && o->type==3) o->owner=0;
    if (op==5 && o->type==3) o->owner=bom_tid();
    if (op==6) { o->handle=0; o->owner=0; }
    /* Successful event acquisitions are extremely frequent and do not identify
     * an owner. Keep ownership acquisitions for mutants, preserving useful
     * create/signal/reset/close transitions in the bounded history. */
    type=o->type;generation=o->generation;
    bom_unlock(&o->lock); if(op!=5 || type==3) bom_event(op,h,0,0,0,generation);
}
void bom_sync_closed(HANDLE handle) { bom_object(6,handle,0,-1); }
void bom_sync_thread_register(void)
{
    unsigned tid,i,j;
    struct bom_wait *w;
    if(!bom_enabled || bom_slot>=0)return;
    tid=bom_tid();
    if(!tid)return; /* TEB client ID is not assigned during early bootstrap. */
    /* An inactive wait is still owned by its live thread. Never lend a slot
     * to another thread while its original TLS index can still reference it. */
    for(i=0;i<BOM_WAITS;i++) {
        unsigned index=(tid+i)%BOM_WAITS,empty=0;
        w=&bom_waits[index];
        if(!bom_lock(&w->lock))continue;
        if(!atomic_compare_exchange_strong(&w->owner,&empty,tid)) {bom_unlock(&w->lock);continue;}
        bom_slot=index;
        pthread_threadid_np(NULL,&bom_native_tid);
        pthread_getname_np(pthread_self(),bom_name,sizeof(bom_name));
        for(j=0;bom_name[j];j++)if((unsigned char)bom_name[j]<32 || bom_name[j]=='"' || bom_name[j]=='\\')bom_name[j]='_';
        w->tid=tid;w->native_tid=bom_native_tid;w->id=0;w->api[0]=0;
        snprintf(w->name,sizeof(w->name),"%s",bom_name);
        bom_unlock(&w->lock);
        return;
    }
    atomic_fetch_add(&bom_capacity,1);atomic_fetch_add(&bom_dropped,1);
}
void bom_sync_thread_exit(void)
{
    if(!bom_enabled || bom_slot<0)return;
    atomic_store(&bom_waits[bom_slot].active,0);
    atomic_store(&bom_waits[bom_slot].owner,0);
    bom_slot=-1;
}
void bom_sync_thread_name(const char *name)
{
    unsigned i;
    if(!bom_enabled)return;
    snprintf(bom_name,sizeof(bom_name),"%s",name);
    for(i=0;bom_name[i];i++)if((unsigned char)bom_name[i]<32 || bom_name[i]=='"' || bom_name[i]=='\\')bom_name[i]='_';
    bom_sync_thread_register();
    if(bom_slot>=0 && bom_lock(&bom_waits[bom_slot].lock)) {
        snprintf(bom_waits[bom_slot].name,sizeof(bom_waits[bom_slot].name),"%s",bom_name);
        bom_unlock(&bom_waits[bom_slot].lock);
    }
}
void bom_sync_phase(unsigned phase)
{
    struct bom_wait *w;
    if (!bom_enabled || bom_slot<0) return;
    w=&bom_waits[bom_slot];
    if (bom_lock(&w->lock)) { if(w->active && w->tid==bom_tid()) w->phase=phase; bom_unlock(&w->lock); }
}
static int bom_begin(const char *api, unsigned count, const HANDLE *handles, unsigned all,
                     const LARGE_INTEGER *timeout, void *caller)
{
    struct bom_wait *w; unsigned tid,i;
    if (!bom_enabled) return -1;
    tid=bom_tid();
    bom_sync_thread_register();
    if(bom_slot<0)return -1;
    w=&bom_waits[bom_slot];
    if(!bom_lock(&w->lock)) { atomic_fetch_add(&bom_begin_contended,1); atomic_fetch_add(&bom_dropped,1); return -1; }
    if(w->active) { bom_unlock(&w->lock); atomic_fetch_add(&bom_nested,1); return -1; }
    if(!bom_name[0]) { pthread_getname_np(pthread_self(),bom_name,sizeof(bom_name));
        for(i=0;bom_name[i];i++) if((unsigned char)bom_name[i]<32 || bom_name[i]=='"' || bom_name[i]=='\\') bom_name[i]='_'; }
    w->tid=tid; if(!bom_native_tid) pthread_threadid_np(NULL,&bom_native_tid); w->native_tid=bom_native_tid;
    w->active=1; w->id=atomic_fetch_add(&bom_sequence,1)+1; w->start=bom_now(); w->count=count;
    w->all=all; w->phase=0; w->infinite=!timeout; w->timeout=timeout?timeout->QuadPart:0;
    atomic_store(&bom_ldr,(uintptr_t)NtCurrentTeb()->Peb->LdrData);
    w->caller=(uintptr_t)caller; w->image=(uintptr_t)NtCurrentTeb()->Peb->ImageBaseAddress;
    bom_sync_context(&w->rip,&w->rsp,&w->rbp,&w->syscall_id);
    snprintf(w->api,sizeof(w->api),"%s",api); snprintf(w->name,sizeof(w->name),"%s",bom_name);
    for(i=0;i<count && i<BOM_HANDLES;i++) w->handles[i]=(uintptr_t)handles[i];
    bom_unlock(&w->lock); return bom_slot;
}
static NTSTATUS bom_end(int index, NTSTATUS status)
{
    struct bom_wait *w; unsigned i; double duration;
    if(index<0) return status;
    w=&bom_waits[index];
    /* Only the owning thread writes its slot; a reader may temporarily hold it.
     * Do not spin: mark inactive atomically through a separate flag below. */
    if(!bom_lock(&w->lock)) { atomic_store(&w->active,0); atomic_fetch_add(&bom_dropped,1); return status; }
    duration=bom_now()-w->start;
    if(duration>=bom_threshold) bom_event(7,w->count?w->handles[0]:0,status,w->id,duration*1000,0);
    if(status< w->count) {
        for(i=0;i<w->count && i<BOM_HANDLES;i++) if(w->all || i==status) bom_object(5,(HANDLE)(uintptr_t)w->handles[i],0,-1);
    }
    w->active=0; bom_unlock(&w->lock); return status;
}
#ifndef BOM_SYNC_TEST
#include "../ntsyscalls.h"
#define SYSCALL_ENTRY(id,name,args) [id] = #name,
static const char *const bom_syscall_names[] = { ALL_SYSCALLS };
#undef SYSCALL_ENTRY
static const char *bom_syscall_name(unsigned id) {
    return id<sizeof(bom_syscall_names)/sizeof(bom_syscall_names[0]) && bom_syscall_names[id]?bom_syscall_names[id]:"unknown_or_win32u";
}
int bom_sync_server_begin(const union select_op *op,size_t size,const LARGE_INTEGER *timeout,void *caller) {
    HANDLE handles[BOM_HANDLES];unsigned count=0,all=0,i;
    if(!bom_enabled || (bom_slot>=0 && atomic_load(&bom_waits[bom_slot].active)))return -1;
    if(op && (op->op==SELECT_WAIT || op->op==SELECT_WAIT_ALL) && size>=offsetof(union select_op,wait.handles)) {
        count=(size - offsetof(union select_op,wait.handles))/sizeof(op->wait.handles[0]);
        if(count>BOM_HANDLES)count=BOM_HANDLES;
        for(i=0;i<count;i++)handles[i]=wine_server_ptr_handle(op->wait.handles[i]);
        all=op->op==SELECT_WAIT_ALL;
    } else if(op && op->op==SELECT_SIGNAL_AND_WAIT && size>=sizeof(op->signal_and_wait)) {
        handles[0]=wine_server_ptr_handle(op->signal_and_wait.wait);count=1;
    } else if(op && (op->op==SELECT_KEYED_EVENT_WAIT || op->op==SELECT_KEYED_EVENT_RELEASE) && size>=sizeof(op->keyed_event)) {
        handles[0]=wine_server_ptr_handle(op->keyed_event.handle);count=1;
    }
    return bom_begin("server_wait",count,handles,all,timeout,caller);
}
void bom_sync_server_end(int slot,unsigned status) {bom_end(slot,status);}
#else
static const char *bom_syscall_name(unsigned id) {(void)id;return "test";}
#endif
/* Best-effort safe reads, off the syscall path, without the Wine loader lock.
 * Store mapped addresses only, never arbitrary stack contents or full paths. */
struct bom_module { uint64_t base,size; char name[64]; };
static struct bom_module bom_modules[256];
static unsigned bom_module_count;
static int bom_read(uint64_t address,void *target,size_t size) {
    mach_vm_size_t got=0;
    return address && mach_vm_read_overwrite(mach_task_self(),address,size,(mach_vm_address_t)target,&got)==KERN_SUCCESS && got==size;
}
static void bom_read_modules(void) {
    uint64_t loader=atomic_load(&bom_ldr),head=loader+offsetof(PEB_LDR_DATA,InLoadOrderModuleList);
    LIST_ENTRY list; uint64_t cursor; bom_module_count=0;
    if(!loader || !bom_read(head,&list,sizeof(list)))return;
    cursor=(uintptr_t)list.Flink;
    while(cursor && cursor!=head && bom_module_count<256) {
        LDR_DATA_TABLE_ENTRY entry;WCHAR name[64]={0};unsigned j,len;struct bom_module *m;
        if(!bom_read(cursor,&entry,sizeof(entry)))break;
        if(entry.DllBase && entry.SizeOfImage) {
            m=&bom_modules[bom_module_count++];m->base=(uintptr_t)entry.DllBase;m->size=entry.SizeOfImage;
            len=entry.BaseDllName.Length/sizeof(WCHAR);if(len>63)len=63;
            if(!bom_read((uintptr_t)entry.BaseDllName.Buffer,name,len*sizeof(WCHAR)))len=0;
            for(j=0;j<len;j++)m->name[j]=(name[j]>=32 && name[j]<127 && name[j]!='"' && name[j]!='\\')?name[j]:'_';
            m->name[len]=0;
        }
        if(cursor==(uintptr_t)entry.InLoadOrderLinks.Flink)break;
        cursor=(uintptr_t)entry.InLoadOrderLinks.Flink;
    }
}
static int bom_mapped_address(uint64_t address) {
    unsigned i;Dl_info native={0};
    for(i=0;i<bom_module_count;i++)if(address>=bom_modules[i].base && address-bom_modules[i].base<bom_modules[i].size)return 1;
    return address && dladdr((void*)(uintptr_t)address,&native);
}
static void bom_dump(FILE *out)
{
    unsigned i,j; int comma=0; double now=bom_now();
    bom_read_modules();
    fprintf(out,"{\"monotonic\":%.6f,\"clock\":\"macOS CLOCK_MONOTONIC\",\"pid\":%d,\"dropped\":%llu,\"threshold_ms\":%.0f,\"event_capacity\":%u,\"events_written\":%llu,\"begin_contended\":%llu,\"registration_unavailable\":%llu,\"nested_waits\":%llu,\"waits\":[",now,getpid(),(unsigned long long)atomic_load(&bom_dropped),bom_threshold*1000,BOM_EVENTS,(unsigned long long)atomic_load(&bom_events_written),(unsigned long long)atomic_load(&bom_begin_contended),(unsigned long long)atomic_load(&bom_capacity),(unsigned long long)atomic_load(&bom_nested));
    for(i=0;i<BOM_WAITS;i++) {
        struct bom_wait copy, *w=&bom_waits[i];
        if(!bom_lock(&w->lock)) continue;
        memcpy((char*)&copy + offsetof(struct bom_wait,tid), (char*)w + offsetof(struct bom_wait,tid), offsetof(struct bom_wait,active)-offsetof(struct bom_wait,tid));
        atomic_store(&copy.active,atomic_load(&w->active));
        memcpy(copy.api,w->api,sizeof(copy.api));memcpy(copy.name,w->name,sizeof(copy.name));
        bom_unlock(&w->lock); w=&copy;
        if(w->active) {
            uint64_t stack[64]={0}; mach_vm_size_t got=0; Dl_info symbol={0}; unsigned printed=0;
            mach_vm_read_overwrite(mach_task_self(),w->rsp,sizeof(stack),(mach_vm_address_t)stack,&got);
            dladdr((void*)(uintptr_t)w->caller,&symbol);
            fprintf(out,"%s{\"marker\":\"BOM_SYNC_WAIT_%s\",\"id\":%llu,\"thread_id\":%u,\"native_thread_id\":%llu,\"thread_name\":\"%s\",\"api\":\"%s\",\"elapsed_ms\":%.3f,\"timeout_100ns\":%lld,\"infinite\":%s,\"wait_all\":%s,\"phase\":\"%s\",\"caller_address\":\"0x%llx\",\"rip\":\"0x%llx\",\"rsp\":\"0x%llx\",\"rbp\":\"0x%llx\",\"main_image_base\":\"0x%llx\",\"native_module_offset\":%llu,\"stack_words\":[",comma?",":"",now-w->start>=bom_threshold?"STALLED":"BEGIN",(unsigned long long)w->id,w->tid,(unsigned long long)w->native_tid,w->name,w->api,(now-w->start)*1000,w->timeout,w->infinite?"true":"false",w->all?"true":"false",w->phase?"wine_server_select":"inproc_or_entry",(unsigned long long)w->caller,(unsigned long long)w->rip,(unsigned long long)w->rsp,(unsigned long long)w->rbp,(unsigned long long)w->image,symbol.dli_fbase?(unsigned long long)(w->caller-(uintptr_t)symbol.dli_fbase):0);
            for(j=0;j<got/sizeof(uint64_t);j++) if(bom_mapped_address(stack[j])) fprintf(out,"%s\"0x%llx\"",printed++?",":"",(unsigned long long)stack[j]);
            fprintf(out,"],\"native_module\":\"%s\",\"native_symbol\":\"%s\",\"handles\":[",symbol.dli_fname?(strrchr(symbol.dli_fname,'/')?strrchr(symbol.dli_fname,'/')+1:symbol.dli_fname):"unknown",symbol.dli_sname?symbol.dli_sname:"unknown");
            for(j=0;j<w->count && j<BOM_HANDLES;j++) {
                struct bom_object *o=&bom_objects[(w->handles[j]>>2)%BOM_OBJECTS];
                unsigned type=0,owner=0,signal_tid=0; double signaled=0; uint64_t generation=0;
                if(bom_lock(&o->lock)) {
                    if(o->handle==w->handles[j]) { type=o->type;owner=o->owner;signal_tid=o->signal_tid;signaled=o->signaled;generation=o->generation; }
                    bom_unlock(&o->lock);
                }
                fprintf(out,"%s{\"handle\":\"0x%llx\",\"object_type\":\"%s\",\"generation\":%llu,\"last_known_owner\":%u,\"last_signal_thread\":%u,\"last_signal_monotonic\":%.6f,\"state\":\"unknown-current-state\",\"gpu_fence\":\"unknown\"}",j?",":"",(unsigned long long)w->handles[j],type==1?"Event":type==2?"Semaphore":type==3?"Mutant":"unknown",(unsigned long long)generation,owner,signal_tid,signaled);
            }
            fprintf(out,"],\"syscall_id\":%u,\"syscall_name\":\"%s\",\"wait_started_monotonic\":%.6f}",w->syscall_id,bom_syscall_name(w->syscall_id),w->start); comma=1;
        }
    }
    fprintf(out,"],\"threads\":[");comma=0;
    for(i=0;i<BOM_WAITS;i++) {
        struct bom_wait *w=&bom_waits[i];unsigned tid;uint64_t native;int active;char name[64],api[40];
        if(!bom_lock(&w->lock))continue;
        tid=atomic_load(&w->owner);native=w->native_tid;active=atomic_load(&w->active);
        memcpy(name,w->name,sizeof(name));memcpy(api,w->api,sizeof(api));bom_unlock(&w->lock);
        if(tid) {fprintf(out,"%s{\"thread_id\":%u,\"native_thread_id\":%llu,\"thread_name\":\"%s\",\"wait_tracked\":%s,\"last_observed_api\":\"%s\"}",comma?",":"",tid,(unsigned long long)native,name,active?"true":"false",api);comma=1;}
    }
    fprintf(out,"],\"modules\":[");
    for(i=0;i<bom_module_count;i++) fprintf(out,"%s{\"name\":\"%s\",\"base\":\"0x%llx\",\"size\":%llu}",i?",":"",bom_modules[i].name,(unsigned long long)bom_modules[i].base,(unsigned long long)bom_modules[i].size);
    fprintf(out,"],\"events\":[");comma=0;
    for(i=0;i<BOM_EVENTS;i++) { struct bom_event copy,*e=&bom_events[i]; if(!bom_lock(&e->lock)) continue;
        memcpy((char*)&copy+offsetof(struct bom_event,sequence),(char*)e+offsetof(struct bom_event,sequence),sizeof(copy)-offsetof(struct bom_event,sequence));bom_unlock(&e->lock);e=&copy;
        if(e->sequence) { fprintf(out,"%s{\"seq\":%llu,\"monotonic\":%.6f,\"thread_id\":%u,\"op\":%u,\"handle\":\"0x%llx\",\"wait_id\":%llu,\"duration_ms\":%.3f,\"ntstatus\":%u,\"generation\":%llu}",comma?",":"",(unsigned long long)e->sequence,e->time,e->tid,e->op,(unsigned long long)e->handle,(unsigned long long)e->wait_id,e->duration,e->status,(unsigned long long)e->generation);comma=1;} }
    fprintf(out,"],\"event_overwrites\":%llu,\"limitations\":[\"zero owner/signal means unknown; no inferred GPU association\",\"handle aliases, foreign processes and unsampled transitions may be absent\",\"only mapped stack addresses retained; module walk is best effort and dispatcher repetition does not prove recursion\"]}",(unsigned long long)atomic_load(&bom_event_overwrites));
}
static void *bom_worker(void *unused)
{
    char path[PATH_MAX],temporary[PATH_MAX];
    (void)unused; pthread_setname_np("Blockintosh sync snapshot");
    snprintf(path,sizeof(path),"%s/%d.sync.json",bom_directory,getpid());
    snprintf(temporary,sizeof(temporary),"%s/%d.sync.tmp",bom_directory,getpid());
    for(;;) { int fd=open(temporary,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600); if(fd>=0) { FILE *out=fdopen(fd,"w"); if(out) {bom_dump(out);fclose(out);rename(temporary,path);} else close(fd); } sleep(1); }
    return NULL;
}
__attribute__((constructor)) static void bom_sync_init(void)
{
    const char *enabled=getenv("BOM_SYNC_TRACE"),*directory=getenv("BOM_DIAGNOSTICS_DIR"),*threshold=getenv("BOM_SYNC_THRESHOLD_MS");
    pthread_t worker;
    if(!enabled || strcmp(enabled,"1") || !directory || strlen(directory)>PATH_MAX-64) return;
    snprintf(bom_directory,sizeof(bom_directory),"%s",directory);
    if(threshold) { long ms=strtol(threshold,NULL,10);if(ms>=1000 && ms<=60000) bom_threshold=ms/1000.; }
    bom_enabled=1;
    if(!pthread_create(&worker,NULL,bom_worker,NULL)) pthread_detach(worker);
}

/* Retain event ancestry and signaling while unrelated global traffic wraps. */
#define main slot_regression_main
#include "freeze_sync_slots_probe.c"
#undef main

int main(void) {
    HANDLE event=(HANDLE)0x47c,alias=(HANDLE)0x480;unsigned i,j;int slot;
    uint64_t original,wait_id;struct bom_watch *watch=NULL;
    bom_enabled=1;bom_threshold=0;set_tid(36);
    bom_sync_thread_name("MINECRAFT MAIN THREAD");
    bom_object(1,event,1,0);bom_object(2,event,1,1);bom_object(3,event,1,0);
    bom_sync_device_io((HANDLE)0x234,event,NULL,0x120338,0x103);
    for(i=0;i<120000;i++)bom_event(2,0x900,0,0,0,999);
    slot=bom_begin("NtWaitForSingleObject",1,&event,0,NULL,NULL);
    if(slot<0)return 2;
    original=bom_waits[slot].object_ids[0];wait_id=bom_waits[slot].id;
    for(i=0;i<BOM_WATCHES;i++)if(bom_watches[i].wait_id==wait_id)watch=&bom_watches[i];
    if(!watch || !watch->seed_count)return 3;
    /* Same-process duplication shares object identity but not handle generation. */
    set_tid(548);
    bom_sync_duplicate(NtCurrentProcess(),event,NtCurrentProcess(),alias,0,0);
    bom_object(2,alias,1,1);bom_sync_closed(event);
    bom_object(1,event,1,0);bom_object(2,event,1,1); /* numeric handle reuse */
    for(i=0;i<180;i++){bom_object(3,alias,1,0);bom_object(2,alias,1,1);}
    for(i=0;i<120000;i++)bom_event(2,0x900,0,0,0,999);
    if(!watch->overwritten)return 7;
    unsigned created=0,reset=0,io=0,duplicate=0,signaled=0,closed=0,begin=0;
    for(j=0;j<watch->seed_count;j++) {
        struct bom_event *e=&watch->seed[j];created+=e->op==1;reset+=e->op==3;io+=e->op==11;
    }
    for(j=0;j<watch->count && j<BOM_WATCH_EVENTS;j++) {
        struct bom_event *e=&watch->events[j].event;
        if(e->object_id!=original)return 4;
        duplicate+=e->op==10 && e->related_handle==(uintptr_t)event;
        signaled+=e->op==2 && e->handle==(uintptr_t)alias && e->tid==548;
        closed+=e->op==6;begin+=e->op==9;
    }
    if(!created || !reset || !io || !duplicate || !signaled || !closed || !begin)return 5;
    set_tid(36);bom_end(slot,0);
    FILE *out=fopen("artifacts/freeze-event-history.json","w");if(!out)return 6;
    bom_dump(out);fclose(out);
    printf("Pinned event history survived 240000 unrelated events; create/reset/I/O/duplicate/signal/close/wait retained; reused handle excluded. PASS\n");
    return 0;
}

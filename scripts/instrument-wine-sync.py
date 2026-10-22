#!/usr/bin/env python3
"""Apply opt-in syscall observation to the prepared, pinned diagnostic Wine source."""
import argparse
import difflib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def instrument(source, patch):
    source = Path(source)
    files = ['dlls/ntdll/unix/' + name for name in ('sync.c', 'server.c', 'signal_x86_64.c', 'bom_sync_trace.h', 'thread.c', 'file.c')]
    before = {name: (source / name).read_text() if (source / name).exists() else '' for name in files}
    if 'bom_sync_trace.h' in before[files[0]]:
        raise RuntimeError('Diagnostic instrumentation is already applied.')
    sync = before[files[0]].replace('WINE_DEFAULT_DEBUG_CHANNEL(sync);',
        'WINE_DEFAULT_DEBUG_CHANNEL(sync);\n#include "bom_sync_trace.h"')

    def wrap(name, args, pre='', post='', declarations=''):
        nonlocal sync
        pattern = r'NTSTATUS WINAPI (?:GPT_IMPORT\(' + name + r'\)|' + name + r')\s*\([^;]+?\n\{.*?^}'
        match = re.search(pattern, sync, re.M | re.S)
        if not match:
            raise RuntimeError('Wine API signature changed: ' + name)
        old = match.group(0)
        signature = old[:old.index('{')]
        original = re.sub(r'GPT_IMPORT\(' + name + r'\)|\b' + name + r'\b', 'bom_original_' + name, old, count=1)
        wrapper = signature + '{\n    NTSTATUS status;\n' + declarations + pre
        wrapper += '    status = bom_original_' + name + '(' + args + ');\n' + post + '    return status;\n}'
        sync = sync[:match.start()] + original + '\n\n' + wrapper + sync[match.end():]

    for name, args, handles, count, all_ in (
        ('NtWaitForSingleObject', 'handle, alertable, timeout', '&handle', '1', '0'),
        ('NtWaitForMultipleObjects', 'count, handles, type, alertable, timeout', 'handles', 'count', 'type == WaitAll'),
        ('NtSignalAndWaitForSingleObject', 'signal, wait, alertable, timeout', '&wait', '1', '0'),
        ('NtWaitForKeyedEvent', 'handle, key, alertable, timeout', '&handle', '1', '0'),
        ('NtReleaseKeyedEvent', 'handle, key, alertable, timeout', '&handle', '1', '0'),
        ('NtWaitForAlertByThreadId', 'address, timeout', '&tracked_address', '1', '0'),
        ('NtDelayExecution', 'alertable, timeout', 'NULL', '0', '0'),
        ('NtRemoveIoCompletion', 'handle, key, value, io, timeout', '&handle', '1', '0'),
        ('NtRemoveIoCompletionEx', 'handle, info, count, written, timeout, alertable', '&handle', '1', '0')):
        valid = 'count && count <= MAXIMUM_WAIT_OBJECTS && handles' if name == 'NtWaitForMultipleObjects' else '1'
        decl = '    int slot;\n' + ('    HANDLE tracked_address = (HANDLE)address;\n' if 'AlertBy' in name else '')
        wrap(name, args, f'    slot = ({valid}) ? bom_begin("{name}", {count}, {handles}, {all_}, timeout, __builtin_return_address(0)) : -1;\n',
             '    status = bom_end(slot, status);\n', decl)
    for name, args, op, handle, type_, state in (
        ('NtCreateEvent','handle, access, attr, type, state',1,'*handle',1,'state'),
        ('NtOpenEvent','handle, access, attr',13,'*handle',1,'-1'),
        ('NtCreateSemaphore','handle, access, attr, initial, max',1,'*handle',2,'initial'),
        ('NtCreateMutant','handle, access, attr, owned',1,'*handle',3,'owned'),
        ('NtSetEvent','handle, prev_state',2,'handle',1,'1'),
        ('NtResetEvent','handle, prev_state',3,'handle',1,'0'),
        ('NtPulseEvent','handle, prev_state',2,'handle',1,'-1'),
        ('NtReleaseSemaphore','handle, count, previous',4,'handle',2,'-1'),
        ('NtReleaseMutant','handle, prev_count',4,'handle',3,'-1'),
        ('NtAlertThreadByThreadId','tid',8,'tid',0,'-1')):
        post = f'    if (!status) bom_object({op}, {handle}, {type_}, {state});\n'
        if name == 'NtCreateEvent':
            post = '    if (!status) bom_object_event(1,*handle,1,state,status,0,0,0,type,0,0);\n'
        wrap(name,args,post=post)
    (source / files[0]).write_text(sync)
    server = before[files[1]]
    server = server.replace('unsigned int server_wait( const union select_op',
        'extern void bom_sync_phase(unsigned phase);\nextern void bom_sync_closed(HANDLE handle);\nextern void bom_sync_thread_register(void);\nextern int bom_sync_server_begin(const union select_op *,size_t,const LARGE_INTEGER *,void *);\nextern void bom_sync_server_end(int,unsigned);\n\nunsigned int server_wait( const union select_op',1)
    server = server.replace('    ret = server_select( select_op, size, flags, abs_timeout, NULL, &apc );',
        '    bom_slot = bom_sync_server_begin(select_op,size,timeout,__builtin_return_address(0));\n    bom_sync_phase(1);\n    ret = server_select( select_op, size, flags, abs_timeout, NULL, &apc );\n    bom_sync_phase(0);\n    bom_sync_server_end(bom_slot,ret);',1)
    server = server.replace('    struct user_apc apc;\n\n    if (abs_timeout < 0)',
        '    struct user_apc apc;\n    int bom_slot;\n\n    if (abs_timeout < 0)', 1)
    server = server.replace('    if (ret != STATUS_INVALID_HANDLE || !handle) return ret;',
        '    if (!ret) bom_sync_closed(handle);\n    if (ret != STATUS_INVALID_HANDLE || !handle) return ret;',1)
    server = server.replace('    close( reply_pipe );\n}', '    close( reply_pipe );\n    bom_sync_thread_register();\n}', 1)
    sync = server
    wrap('NtDuplicateObject', 'source_process, source, dest_process, dest, access, attributes, options',
         post='    bom_sync_duplicate(source_process,source,dest_process,(!status && dest)?*dest:0,options,status);\n')
    server = sync.replace('extern void bom_sync_closed(HANDLE handle);',
        'extern void bom_sync_closed(HANDLE handle);\nextern void bom_sync_duplicate(HANDLE,HANDLE,HANDLE,HANDLE,unsigned,unsigned);')
    (source / files[1]).write_text(server)
    signal = before[files[2]]
    position = signal.index('C_ASSERT( offsetof( struct syscall_frame, xsave )')
    signal = signal[:position] + '''/* Capture the real saved syscall context; never unwind Rosetta stacks here. */
void bom_sync_context(ULONG64 *rip, ULONG64 *rsp, ULONG64 *rbp, unsigned *syscall_id)
{
    const struct syscall_frame *frame = get_syscall_frame();
    *rip = frame ? frame->rip : 0;
    *rsp = frame ? frame->rsp : 0;
    *rbp = frame ? frame->rbp : 0;
    *syscall_id = frame ? frame->syscall_id : 0;
}

''' + signal[position:]
    (source / files[2]).write_text(signal)
    (source / files[3]).write_text((ROOT / 'native/diagnostics/bom_sync_trace.h').read_text())
    thread = before[files[4]].replace('static DECLSPEC_NORETURN void pthread_exit_wrapper( int status )',
        'extern void bom_sync_thread_exit(void);\nextern void bom_sync_thread_name(const char *name);\n\nstatic DECLSPEC_NORETURN void pthread_exit_wrapper( int status )', 1)
    thread = thread.replace('    pthread_exit( UIntToPtr(status) );', '    bom_sync_thread_exit();\n    pthread_exit( UIntToPtr(status) );', 1)
    thread = thread.replace('    pthread_setname_np( nameA );', '    pthread_setname_np( nameA );\n    bom_sync_thread_name(nameA);', 1)
    (source / files[4]).write_text(thread)
    sync = before[files[5]].replace('WINE_DEFAULT_DEBUG_CHANNEL(file);',
        'WINE_DEFAULT_DEBUG_CHANNEL(file);\nextern void bom_sync_device_io(HANDLE,HANDLE,void *,unsigned,unsigned);', 1)
    wrap('NtDeviceIoControlFile', 'handle, event, apc, apc_context, io, code, in_buffer, in_size, out_buffer, out_size',
         post='    bom_sync_device_io(handle,event,io,code,status);\n')
    (source / files[5]).write_text(sync)
    diff = ''.join(''.join(difflib.unified_diff(before[name].splitlines(True), (source/name).read_text().splitlines(True),
                           fromfile='a/'+name if before[name] else '/dev/null', tofile='b/'+name)) for name in files[:4]+[files[5],files[4]])
    # Git accepts empty context lines without a space; retain clean patch text.
    diff = ''.join('\n' if line == ' \n' else line for line in diff.splitlines(True))
    Path(patch).write_text(diff)
    print('Recorded diagnostic-only Wine patch:', patch)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--patch', type=Path, default=ROOT / 'patches/mcsoda/0013-bounded-sync-diagnostics.patch')
    args = parser.parse_args()
    instrument(args.source, args.patch)

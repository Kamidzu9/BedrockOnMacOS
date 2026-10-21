"""Generate an ABI-exact diagnostic forwarding interface in an isolated GDK build."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def instrument(module):
    module = Path(module)
    header = (ROOT / 'native/diagnostics/bom_gdk_async.h').read_text()
    methods = re.findall(r'(HRESULT|ULONG|VOID|BOOLEAN)\s+\(STDMETHODCALLTYPE \*(\w+)\)\(([^;]+)\);', (module/'xthread.h').read_text())
    if len(methods) != 31:
        raise RuntimeError('Review the threading delegate ABI before instrumenting this version: ' + str(len(methods)))
    for result, name, parameters in methods[3:]:
        args = [re.search(r'(\w+)$', p.strip()).group(1) for p in parameters.split(',')]
        decl = parameters.replace('IXThreadingImpl* This', 'IXThreadingImpl* iface')
        pre, post = '', ''
        if name in ('XAsyncBegin', 'XAsyncRun'):
            provider = '(void*)provider' if name == 'XAsyncBegin' else '(void*)work'
            pre = f'    bom_async_record(1,asyncBlock,{provider},NULL,NULL,E_PENDING);\n'
            post = '    if(FAILED(value))bom_async_record(3,asyncBlock,NULL,NULL,NULL,value);\n'
        elif name == 'XAsyncComplete':
            pre = '    bom_async_record(2,asyncBlock,NULL,NULL,NULL,result);\n'
        elif name in ('XAsyncGetStatus', 'XAsyncGetResult'):
            post = '    if(value!=E_PENDING)bom_async_record(3,asyncBlock,NULL,NULL,NULL,value);\n'
        elif name == 'XTaskQueueRegisterWaiter':
            post = '    if(SUCCEEDED(value))bom_async_record(4,(void*)waitHandle,(void*)callback,(void*)queue,waitHandle,value);\n'
        call = 'p->inner->lpVtbl->'+name+'(p->inner'+(' ,'+','.join(args[1:]) if len(args)>1 else '')+')'
        header += f'\nstatic {result} WINAPI bom_proxy_{name}({decl}) {{\n    struct bom_threading_proxy *p=(void*)iface;\n'
        if result != 'VOID':
            header += f'    {result} value;\n'+pre+'    value='+call+';\n'+post+'    return value;\n}\n'
        else:
            header += pre+'    '+call+';\n'+post+'}\n'
    header += '\nstatic const IXThreadingImplVtbl bom_threading_vtable = {\n'+',\n'.join('    bom_proxy_'+name for _,name,_ in methods)+'\n};\n'
    header += '''static void bom_wrap_threading(void **out) {
    bom_async_init();if(!bom_async_enabled || !out || !*out)return;
    struct bom_threading_proxy *proxy=calloc(1,sizeof(*proxy));if(!proxy)return;
    proxy->iface.lpVtbl=&bom_threading_vtable;proxy->inner=*out;proxy->references=1;*out=&proxy->iface;
}
'''
    (module/'bom_gdk_async_generated.h').write_text(header)
    main = module/'main.c'
    source = main.read_text()
    # Include after all declarations/IIDs from the component headers.
    position = source.index('HRESULT WINAPI QueryApiImpl(') if 'HRESULT WINAPI QueryApiImpl(' in source else source.index('HRESULT WINAPI QueryApiImpl(' .replace('(', ' ('))
    source = source[:position]+'#include "bom_gdk_async_generated.h"\n\n'+source[position:]
    needle = 'ensure_native_process_task_queue( (IXThreadingImpl *)*out );'
    if source.count(needle) != 1:
        raise RuntimeError('Review native threading query boundary.')
    source = source.replace(needle, '{ '+needle+' bom_wrap_threading(out); }')
    main.write_text(source)

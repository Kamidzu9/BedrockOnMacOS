/* Diagnostic debugger for startup exits; never stores decrypted images. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <wchar.h>
#include <string.h>
#include <stdlib.h>

struct module { uintptr_t base; DWORD size; wchar_t name[MAX_PATH]; };
static struct module modules[512];
static unsigned count;
static HANDLE process;
struct breakpoint { uintptr_t address; BYTE original; char name[128]; BOOL returns; };
static struct breakpoint breaks[64];
static unsigned break_count;
static BOOL initial_break;

static void add_break(uintptr_t address, const char *name, BOOL returns) {
    if (!address || break_count == 64) return;
    for (unsigned i=0; i<break_count; i++) if (breaks[i].address == address) return;
    struct breakpoint *b = &breaks[break_count];
    SIZE_T done;
    BYTE trap = 0xcc;
    if (!ReadProcessMemory(process, (void *)address, &b->original, 1, &done) ||
        !WriteProcessMemory(process, (void *)address, &trap, 1, &done)) {
        printf("BREAKPOINT_ERROR %s error=%lu\n", name, GetLastError()); return;
    }
    b->address = address; b->returns = returns;
    snprintf(b->name, sizeof b->name, "%s", name);
    FlushInstructionCache(process, (void *)address, 1);
    break_count++;
    printf("BREAKPOINT %s%s at=0x%llx\n", name, returns ? " return" : "", (unsigned long long)address);
}

static BOOL read_remote(uintptr_t address, void *buffer, SIZE_T size) {
    SIZE_T done;
    return ReadProcessMemory(process, (void *)address, buffer, size, &done) && done == size;
}
static void describe(uintptr_t address) {
    for (unsigned i = count; i-- > 0;) {
        if (address >= modules[i].base && address - modules[i].base < modules[i].size) {
            printf("%ls+0x%llx", modules[i].name, (unsigned long long)(address - modules[i].base));
            return;
        }
    }
    printf("0x%llx", (unsigned long long)address);
}
static void add_module(HANDLE file, void *base, const wchar_t *fallback) {
    if (count == 512) return;
    struct module *m = &modules[count++];
    m->base = (uintptr_t)base;
    wchar_t path[32768];
    if (file && GetFinalPathNameByHandleW(file, path, 32768, FILE_NAME_NORMALIZED)) {
        const wchar_t *name = wcsrchr(path, L'\\');
        wcsncpy(m->name, name ? name + 1 : path, MAX_PATH - 1);
    } else wcsncpy(m->name, fallback, MAX_PATH - 1);
    IMAGE_DOS_HEADER dos;
    IMAGE_NT_HEADERS64 nt = {0};
    if (read_remote(m->base, &dos, sizeof dos) && dos.e_magic == IMAGE_DOS_SIGNATURE &&
        read_remote(m->base + dos.e_lfanew, &nt, sizeof nt) && nt.Signature == IMAGE_NT_SIGNATURE)
        m->size = nt.OptionalHeader.SizeOfImage;
    printf("MODULE %ls base=0x%llx size=0x%lx\n", m->name, (unsigned long long)m->base, m->size);
    if (count == 1 && nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64) {
        char values[4096];
        DWORD length = GetEnvironmentVariableA("BOM_TRACE_RVAS", values, sizeof values);
        if (length && length < sizeof values) {
            for (char *token = strtok(values, ","); token; token = strtok(NULL, ",")) {
                uintptr_t rva = strtoull(token, NULL, 0);
                char name[128]; snprintf(name, sizeof name, "main_RVA_0x%llx", (unsigned long long)rva);
                if (rva < m->size) add_break(m->base + rva, name, FALSE);
            }
        }
    }
    /* Intel INT3 is valid only in AMD64 modules, not ARM64EC host DLLs. */
    if (nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64) {
        IMAGE_DATA_DIRECTORY directory = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
        IMAGE_EXPORT_DIRECTORY exports;
        if (directory.VirtualAddress && read_remote(m->base + directory.VirtualAddress, &exports, sizeof exports) &&
            exports.NumberOfNames < 65536) {
            for (DWORD i=0; i<exports.NumberOfNames; i++) {
                DWORD name_rva, function_rva; WORD ordinal;
                char name[128] = {0};
                if (!read_remote(m->base + exports.AddressOfNames + 4*i, &name_rva, 4) ||
                    !read_remote(m->base + name_rva, name, sizeof name-1)) continue;
                if (strcmp(name, "RtlExitUserProcess") && strcmp(name, "MddBootstrapInitialize") &&
                    strcmp(name, "MddBootstrapInitialize2") && strcmp(name, "GetCurrentPackageFullName") &&
                    strcmp(name, "GetCurrentPackageFamilyName") && strcmp(name, "XGameRuntimeInitialize") &&
                    strcmp(name, "InitializeApiImplEx2") && strcmp(name, "D3D11CreateDevice") &&
                    strcmp(name, "D3D11CreateDeviceAndSwapChain") && strcmp(name, "D3D12CreateDevice") &&
                    strcmp(name, "CreateDXGIFactory") && strcmp(name, "CreateDXGIFactory1") &&
                    strcmp(name, "CreateDXGIFactory2")) continue;
                if (!read_remote(m->base + exports.AddressOfNameOrdinals + 2*i, &ordinal, 2) ||
                    !read_remote(m->base + exports.AddressOfFunctions + 4*ordinal, &function_rva, 4)) continue;
                /* Forwarder strings are not executable instructions. */
                if (function_rva >= directory.VirtualAddress && function_rva-directory.VirtualAddress < directory.Size) continue;
                add_break(m->base + function_rva, name, FALSE);
            }
        }
    }

}
static void snapshot(DWORD tid) {
    HANDLE thread = OpenThread(THREAD_GET_CONTEXT | THREAD_SET_CONTEXT, FALSE, tid);
    CONTEXT ctx = {0};
    ctx.ContextFlags = CONTEXT_FULL;
    if (thread && GetThreadContext(thread, &ctx)) {
        printf("CONTEXT rip=0x%llx rsp=0x%llx rcx=0x%llx rax=0x%llx\n", ctx.Rip, ctx.Rsp, ctx.Rcx, ctx.Rax);
        uintptr_t words[128];
        if (read_remote(ctx.Rsp, words, sizeof words)) {
            printf("RETURN_ADDRESS "); describe(words[0]); printf("\n");
            printf("STACK_CANDIDATES (raw stack, not unwound frames)\n");
            for (unsigned j = 0; j < 128; j++)
                for (unsigned i = 0; i < count; i++)
                    if (words[j] >= modules[i].base && words[j] - modules[i].base < modules[i].size) {
                        printf("  rsp+0x%x ", j * 8); describe(words[j]); printf("\n"); break;
                    }
        }

    } else printf("CONTEXT_ERROR %lu\n", GetLastError());
    if (thread) CloseHandle(thread);
}
int wmain(int argc, wchar_t **argv) {
    wchar_t log_path[32768];
    if (GetEnvironmentVariableW(L"BOM_STARTUP_TRACE_LOG", log_path, 32768) &&
        !_wfreopen(log_path, L"w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc != 2) { fprintf(stderr, "Usage: startup_trace.exe game.exe\n"); return 2; }
    wchar_t command[32768];
    _snwprintf(command, 32768, L"\"%ls\"", argv[1]);
    STARTUPINFOW si = {0}; si.cb = sizeof si;
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(argv[1], command, NULL, NULL, FALSE, DEBUG_ONLY_THIS_PROCESS, NULL, NULL, &si, &pi)) {
        printf("CREATE_ERROR %lu\n", GetLastError()); return 2;
    }
    process = pi.hProcess;
    CloseHandle(pi.hThread);
    DebugSetProcessKillOnExit(TRUE);
    char timeout_value[16];
    unsigned long timeout = 0;
    if (GetEnvironmentVariableA("BOM_STARTUP_TRACE_TIMEOUT_SECONDS", timeout_value, sizeof timeout_value))
        timeout = strtoul(timeout_value, NULL, 10);
    if (timeout > 600) timeout = 600;
    ULONGLONG deadline = timeout ? GetTickCount64() + timeout * 1000 : 0;
    DEBUG_EVENT e;
    for (;;) {
        ULONGLONG now = GetTickCount64();
        DWORD wait = deadline ? (now < deadline ? (DWORD)(deadline - now) : 0) : 120000;
        if (!WaitForDebugEvent(&e, wait)) {
            printf("DEBUG_TIMEOUT_OR_ERROR %lu\n", GetLastError());
            TerminateProcess(process, 124);
            CloseHandle(process); return 124;
        }
        DWORD status = DBG_CONTINUE;
        switch (e.dwDebugEventCode) {
        case CREATE_PROCESS_DEBUG_EVENT:
            add_module(e.u.CreateProcessInfo.hFile, e.u.CreateProcessInfo.lpBaseOfImage, L"Minecraft.Windows.exe");
            CloseHandle(e.u.CreateProcessInfo.hThread);
            CloseHandle(e.u.CreateProcessInfo.hProcess);
            if (e.u.CreateProcessInfo.hFile) CloseHandle(e.u.CreateProcessInfo.hFile);
            break;
        case CREATE_THREAD_DEBUG_EVENT:
            CloseHandle(e.u.CreateThread.hThread);
            break;
        case LOAD_DLL_DEBUG_EVENT:
            add_module(e.u.LoadDll.hFile, e.u.LoadDll.lpBaseOfDll, L"unknown");
            if (e.u.LoadDll.hFile) CloseHandle(e.u.LoadDll.hFile);
            break;
        case UNLOAD_DLL_DEBUG_EVENT: {
            uintptr_t base = (uintptr_t)e.u.UnloadDll.lpBaseOfDll;
            for (unsigned i = 0; i < count; i++) {
                struct module *m = &modules[i];
                if (m->base != base || !m->size) continue;
                printf("UNLOAD %ls base=0x%llx\n", m->name, (unsigned long long)base);
                for (unsigned j = 0; j < break_count; j++)
                    if (breaks[j].address >= base && breaks[j].address - base < m->size)
                        breaks[j].address = 0;
                m->size = 0;
            }
            break;
        }
        case EXCEPTION_DEBUG_EVENT: {
            EXCEPTION_RECORD *rec = &e.u.Exception.ExceptionRecord;
            BOOL own_break = FALSE;
            if (rec->ExceptionCode == EXCEPTION_BREAKPOINT) {
                for (unsigned i=0; i<break_count; i++) {
                    struct breakpoint *b = &breaks[i];
                    if (!b->address || (uintptr_t)rec->ExceptionAddress != b->address) continue;
                    own_break = TRUE;
                    HANDLE thread = OpenThread(THREAD_GET_CONTEXT | THREAD_SET_CONTEXT, FALSE, e.dwThreadId);
                    CONTEXT ctx = {0}; ctx.ContextFlags = CONTEXT_FULL;
                    if (thread && GetThreadContext(thread, &ctx)) {
                        printf("API_%s %s rcx=0x%llx rdx=0x%llx r8=0x%llx r9=0x%llx rax=0x%llx\n", b->returns ? "RETURN" : "ENTER", b->name, ctx.Rcx, ctx.Rdx, ctx.R8, ctx.R9, ctx.Rax);
                        uintptr_t caller=0;
                        read_remote(ctx.Rsp, &caller, sizeof caller);
                        if (!strcmp(b->name,"RtlExitUserProcess")) snapshot(e.dwThreadId);
                        SIZE_T done;
                        WriteProcessMemory(process, (void *)b->address, &b->original, 1, &done);
                        FlushInstructionCache(process, (void *)b->address, 1);
                        ctx.Rip = b->address;
                        SetThreadContext(thread, &ctx);
                        if (!b->returns && strcmp(b->name,"RtlExitUserProcess")) {
                            printf("API_CALLER %s ", b->name); describe(caller); printf("\n");
                            add_break(caller, b->name, TRUE);
                        }
                        b->address=0;
                    }
                    if (thread) CloseHandle(thread);
                    break;
                }
                if (!own_break && !initial_break) initial_break=TRUE;
                else if (!own_break) status=DBG_EXCEPTION_NOT_HANDLED;
            } else {
                printf("EXCEPTION code=0x%lx first_chance=%lu at=", rec->ExceptionCode, e.u.Exception.dwFirstChance);
                describe((uintptr_t)rec->ExceptionAddress); printf("\n");
                if (!e.u.Exception.dwFirstChance) snapshot(e.dwThreadId);
                status = DBG_EXCEPTION_NOT_HANDLED;
            }

            break;
        }
        case EXIT_PROCESS_DEBUG_EVENT:
            printf("PROCESS_EXIT code=0x%lx\n", e.u.ExitProcess.dwExitCode);
            ContinueDebugEvent(e.dwProcessId, e.dwThreadId, status);
            CloseHandle(process); return e.u.ExitProcess.dwExitCode ? 1 : 0;
        }
        ContinueDebugEvent(e.dwProcessId, e.dwThreadId, status);
    }
}

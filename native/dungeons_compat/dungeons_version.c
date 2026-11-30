/*
 * Minecraft Dungeons compatibility DLL, loaded as version.dll from Blockintosh's launch folder for the game
 * (scripts/launcher_dungeons.py). It forwards every version.dll function to Wine's own, unchanged.
 *
 * Inside the game only (Dungeons-Win64-Shipping.exe, Steam's; Dungeons.exe in Binaries\Win64, the Xbox PC build's),
 * it also applies CodeWeavers' CrossOver fix for the game's endless
 * Microsoft sign-in (skip_keychain_listing), in memory: nothing on disk changes, the runtime stays as it was signed,
 * and every other program, including Steam, sees Credential Manager as usual.
 *
 * Copyright 2026 Blockintosh contributors. AGPL-3.0-only, as the rest of Blockintosh's own code.
 */
#include <windows.h>

static HMODULE real_version;

static FARPROC real( const char *name )
{
    if (!real_version) real_version = LoadLibraryW( L"C:\\windows\\system32\\version.dll" );
    return real_version ? GetProcAddress( real_version, name ) : NULL;
}

/* version.dll's functions take at most eight integer or pointer arguments, which the x64 calling convention passes
 * the same way whatever their types, so one pass-through shape forwards them all. */
typedef ULONG_PTR (WINAPI *pass_through)( ULONG_PTR, ULONG_PTR, ULONG_PTR, ULONG_PTR,
                                          ULONG_PTR, ULONG_PTR, ULONG_PTR, ULONG_PTR );

#define FORWARD(name) \
    ULONG_PTR WINAPI proxy_##name( ULONG_PTR a, ULONG_PTR b, ULONG_PTR c, ULONG_PTR d, \
                                   ULONG_PTR e, ULONG_PTR f, ULONG_PTR g, ULONG_PTR h ) \
    { \
        static pass_through target; \
        if (!target) target = (pass_through)(void (*)(void))real( #name ); \
        if (!target) { SetLastError( ERROR_PROC_NOT_FOUND ); return 0; } \
        return target( a, b, c, d, e, f, g, h ); \
    }

FORWARD(GetFileVersionInfoA)
FORWARD(GetFileVersionInfoW)
FORWARD(GetFileVersionInfoExA)
FORWARD(GetFileVersionInfoExW)
FORWARD(GetFileVersionInfoSizeA)
FORWARD(GetFileVersionInfoSizeW)
FORWARD(GetFileVersionInfoSizeExA)
FORWARD(GetFileVersionInfoSizeExW)
FORWARD(VerFindFileA)
FORWARD(VerFindFileW)
FORWARD(VerInstallFileA)
FORWARD(VerInstallFileW)
FORWARD(VerLanguageNameA)
FORWARD(VerLanguageNameW)
FORWARD(VerQueryValueA)
FORWARD(VerQueryValueW)

/* CredEnumerateW lists Wine's registry-backed credentials and then asks a second source: the macOS Keychain listing,
 * which may answer ERROR_NOT_SUPPORTED. What that listing adds sends the game's Microsoft sign-in back to the start
 * forever. CodeWeavers' fix for CrossOver makes that one function return 0 (nothing more) by patching advapi32.dll
 * on disk; here the same three bytes are written in this process's memory only. The function is internal, so it is
 * found by its opening instructions, the pattern the CrossOver fix uses, which Blockintosh Wine's advapi32 contains
 * once. The game still finds the credentials it saved itself, so it stays signed in. */
static const unsigned char keychain_listing[] = {
    0x41, 0x57, 0x41, 0x56, 0x41, 0x55, 0x41, 0x54, 0x55, 0x57, 0x56, 0x53, 0x48, 0x81, 0xec, 0x98, 0x00, 0x00, 0x00,
    0x0f, 0x29, 0x74, 0x24, 0x60, 0x0f, 0x29, 0x7c, 0x24, 0x70, 0x44, 0x0f, 0x29, 0x84, 0x24, 0x80, 0x00, 0x00, 0x00 };

static void skip_keychain_listing( HMODULE advapi )
{
    static const unsigned char return_zero[] = { 0x31, 0xc0, 0xc3 };   /* xor eax, eax; ret */
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)advapi;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)((BYTE *)advapi + dos->e_lfanew);
    IMAGE_SECTION_HEADER *section = IMAGE_FIRST_SECTION( nt );
    unsigned char *found = NULL;
    DWORD protection;
    WORD i;

    for (i = 0; i < nt->FileHeader.NumberOfSections && !found; ++i, ++section)
    {
        unsigned char *start = (BYTE *)advapi + section->VirtualAddress, *at;
        DWORD size = section->Misc.VirtualSize;
        if (!(section->Characteristics & IMAGE_SCN_MEM_EXECUTE) || size < sizeof(keychain_listing)) continue;
        for (at = start; at + sizeof(keychain_listing) <= start + size; ++at)
            if (!memcmp( at, keychain_listing, sizeof(keychain_listing) )) { found = at; break; }
    }
    if (!found)
    {
        OutputDebugStringA( "Blockintosh Dungeons: Keychain credential listing not found in advapi32; left as it is\n" );
        return;
    }
    if (!VirtualProtect( found, sizeof(return_zero), PAGE_EXECUTE_READWRITE, &protection )) return;
    memcpy( found, return_zero, sizeof(return_zero) );
    VirtualProtect( found, sizeof(return_zero), protection, &protection );
    FlushInstructionCache( GetCurrentProcess(), found, sizeof(return_zero) );
    OutputDebugStringA( "Blockintosh Dungeons: Keychain credential listing skipped in the game\n" );
}

static BOOL is_dungeons( void )
{
    WCHAR path[MAX_PATH];
    const WCHAR *name;
    DWORD length = GetModuleFileNameW( NULL, path, MAX_PATH );
    if (!length || length >= MAX_PATH) return FALSE;
    name = wcsrchr( path, L'\\' );
    name = name ? name + 1 : path;
    /* Steam's top-level Dungeons.exe is only a bootstrap Blockintosh never runs; the Xbox PC build's game is
     * Dungeons\Binaries\Win64\Dungeons.exe */
    return !lstrcmpiW( name, L"Dungeons-Win64-Shipping.exe" ) || !lstrcmpiW( name, L"Dungeons.exe" );
}

BOOL WINAPI DllMain( HINSTANCE instance, DWORD reason, void *reserved )
{
    if (reason == DLL_PROCESS_ATTACH)
    {
        DisableThreadLibraryCalls( instance );
        if (is_dungeons())
        {
            HMODULE advapi = LoadLibraryW( L"advapi32.dll" );
            if (advapi) skip_keychain_listing( advapi );
        }
    }
    return TRUE;
}

/* Verify the Windows APIs and writable paths that Minecraft can observe. */
#define COBJMACROS
#include <windows.h>
#include <shlobj.h>
#include <stdio.h>
#include <string.h>

static unsigned failures;

static void check_path(const char *name, const char *actual, const char *expected)
{
    printf("%s=%s\n", name, actual);
    if (lstrcmpiA(actual, expected)) { printf("MISMATCH %s expected=%s\n", name, expected); ++failures; }
}

static void writable(const char *directory)
{
    char path[MAX_PATH];
    if (!GetTempFileNameA(directory, "bom", 0, path)) {
        printf("WRITE_FAILED %s error=%lu\n", directory, GetLastError()); ++failures; return;
    }
    if (!DeleteFileA(path)) ++failures;
}

int main(int argc, char **argv)
{
    char actual[MAX_PATH], expected[MAX_PATH];
    if (argc != 3 || !freopen(argv[2], "w", stdout)) return 2;
    const char *variables[] = {"USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP"};
    const char *suffixes[] = {"", "\\AppData\\Roaming", "\\AppData\\Local", "\\AppData\\Local\\Temp", "\\AppData\\Local\\Temp"};
    for (unsigned i = 0; i < 5; ++i) {
        snprintf(expected, sizeof expected, "%s%s", argv[1], suffixes[i]);
        if (!GetEnvironmentVariableA(variables[i], actual, sizeof actual)) { ++failures; continue; }
        check_path(variables[i], actual, expected);
        writable(actual);
    }
    const int folders[] = {CSIDL_PROFILE, CSIDL_APPDATA, CSIDL_LOCAL_APPDATA};
    const char *names[] = {"CSIDL_PROFILE", "CSIDL_APPDATA", "CSIDL_LOCAL_APPDATA"};
    for (unsigned i = 0; i < 3; ++i) {
        snprintf(expected, sizeof expected, "%s%s", argv[1], suffixes[i]);
        if (FAILED(SHGetFolderPathA(NULL, folders[i], NULL, SHGFP_TYPE_CURRENT, actual))) { ++failures; continue; }
        check_path(names[i], actual, expected);
        writable(actual);
    }
    snprintf(expected, sizeof expected, "%s\\AppData\\Local\\Temp\\", argv[1]);
    if (!GetTempPathA(sizeof actual, actual)) ++failures;
    else check_path("GetTempPath", actual, expected);
    printf("RESULT failures=%u\n", failures);
    return failures ? 1 : 0;
}

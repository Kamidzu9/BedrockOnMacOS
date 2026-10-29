/* Exercise Wine's CreateProcess loader path, rather than just its initial host. */
#include <windows.h>
#include <stdio.h>
int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    char command[4096];
    if (snprintf(command, sizeof(command), "\"%s\" \"%s\"", argv[1], argv[2]) >= (int)sizeof(command)) return 3;
    STARTUPINFOA startup = { .cb = sizeof(startup), .dwFlags = STARTF_USESTDHANDLES };
    startup.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION process;
    if (!CreateProcessA(NULL, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &process)) {
        fprintf(stderr, "CreateProcess failed: %lu\n", GetLastError()); return 4;
    }
    if (WaitForSingleObject(process.hProcess, 60000) != WAIT_OBJECT_0) return 5;
    DWORD code;
    if (!GetExitCodeProcess(process.hProcess, &code)) return 6;
    CloseHandle(process.hThread); CloseHandle(process.hProcess);
    return (int)code;
}

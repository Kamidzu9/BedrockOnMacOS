/* Discover saves through the Windows AppData API that Minecraft uses. */
#include <windows.h>
#include <shlobj.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    char roaming[MAX_PATH], search[MAX_PATH], level[MAX_PATH];
    WIN32_FIND_DATAA entry;
    if (argc != 2 || FAILED(SHGetFolderPathA(NULL, CSIDL_APPDATA, NULL, 0, roaming))) return 2;
    printf("APPDATA=%s\n", roaming);
    snprintf(search, sizeof(search), "%s\\%s\\Users\\123\\games\\com.mojang\\minecraftWorlds\\*", roaming, argv[1]);
    HANDLE find = FindFirstFileA(search, &entry);
    if (find == INVALID_HANDLE_VALUE) return 0;
    do {
        if (!(entry.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || entry.cFileName[0] == '.') continue;
        snprintf(level, sizeof(level), "%s\\%s\\Users\\123\\games\\com.mojang\\minecraftWorlds\\%s\\level.dat", roaming, argv[1], entry.cFileName);
        if (GetFileAttributesA(level) != INVALID_FILE_ATTRIBUTES) printf("WORLD=%s\n", entry.cFileName);
    } while (FindNextFileA(find, &entry));
    FindClose(find);
    return 0;
}

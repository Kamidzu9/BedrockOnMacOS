/* Read-only Win32 locale evidence; does not change language, keyboard or zone. */
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <stdio.h>

static void value(FILE *out, const char *key, const WCHAR *text)
{
    char utf8[2048];
    if (!WideCharToMultiByte(CP_UTF8, 0, text, -1, utf8, sizeof(utf8), NULL, NULL))
        fprintf(out, "%s=<conversion failed>\n", key);
    else fprintf(out, "%s=%s\n", key, utf8);
}

int main(int argc, char **argv)
{
    FILE *out = argc == 2 ? fopen(argv[1], "wb") : NULL;
    if (!out) return 2;
    WCHAR buffer[512] = {0};
    if (GetUserDefaultLocaleName(buffer, 512)) value(out, "userLocale", buffer);
    if (GetSystemDefaultLocaleName(buffer, 512)) value(out, "systemLocale", buffer);
    fprintf(out, "userUILanguage=0x%04x\nsystemUILanguage=0x%04x\n",
            GetUserDefaultUILanguage(), GetSystemDefaultUILanguage());
    const struct { const char *name; LCTYPE type; } fields[] = {
        {"decimal", LOCALE_SDECIMAL}, {"thousands", LOCALE_STHOUSAND},
        {"shortDate", LOCALE_SSHORTDATE}, {"timeFormat", LOCALE_STIMEFORMAT}
    };
    for (unsigned i = 0; i < sizeof(fields) / sizeof(fields[0]); ++i) {
        if (GetLocaleInfoEx(LOCALE_NAME_USER_DEFAULT, fields[i].type, buffer, 512))
            value(out, fields[i].name, buffer);
        else fprintf(out, "%s.error=%lu\n", fields[i].name, GetLastError());
    }
    DYNAMIC_TIME_ZONE_INFORMATION zone = {0};
    DWORD state = GetDynamicTimeZoneInformation(&zone);
    fprintf(out, "zoneState=%lu\nzoneBiasMinutes=%ld\n", state, zone.Bias);
    value(out, "zoneKey", zone.TimeZoneKeyName);
    if (GetKeyboardLayoutNameW(buffer)) value(out, "keyboardLayout", buffer);
    fclose(out);
    return state == TIME_ZONE_ID_INVALID ? 1 : 0;
}

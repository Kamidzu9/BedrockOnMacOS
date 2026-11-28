/* Checks that a UWP prototype launch runs Blockintosh's UWP DLLs and that they make nothing up:
 *  - kernel32 exports GetProcessDefaultCpuSets (wine-uwp 0073; Blockintosh Wine 6.0's own kernel32 doesn't)
 *  - Windows.ApplicationModel.Store.CurrentApp activates (wine-uwp's twinapi.appcore) and its LicenseInformation
 *    reports no licence: IsActive and IsTrial both FALSE (patches/uwp 0001)
 * usage: overlay_probe.exe */
#define COBJMACROS
#include <windows.h>
#include <stdio.h>
#include <roapi.h>
#include <winstring.h>

static const GUID IID_IActivationFactory_p = {0x00000035, 0x0000, 0x0000, {0xc0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46}};
static const GUID IID_ICurrentApp_p = {0xd52dc065, 0xda3f, 0x4685, {0x99, 0x5e, 0x9b, 0x48, 0x2e, 0xb5, 0xe6, 0x03}};

typedef HRESULT (WINAPI *slot_ptr)(void *, void **);
typedef HRESULT (WINAPI *slot_bool)(void *, unsigned char *);

int main(void)
{
    HSTRING name;
    void *factory = NULL, *statics = NULL, *licence = NULL;
    unsigned char active = 2, trial = 2;
    HRESULT hr;
    int failures = 0;

    setvbuf(stdout, NULL, _IONBF, 0);
    if (GetProcAddress(GetModuleHandleA("kernel32.dll"), "GetProcessDefaultCpuSets"))
        printf("kernel32: UWP build (GetProcessDefaultCpuSets exported)\n");
    else { printf("kernel32: the runtime's own, not the UWP build\n"); failures++; }

    RoInitialize(RO_INIT_MULTITHREADED);
    WindowsCreateString(L"Windows.ApplicationModel.Store.CurrentApp", 41, &name);
    hr = RoGetActivationFactory(name, &IID_IActivationFactory_p, &factory);
    printf("CurrentApp factory: %#lx\n", hr);
    if (SUCCEEDED(hr)) hr = IUnknown_QueryInterface((IUnknown *)factory, &IID_ICurrentApp_p, &statics);
    if (SUCCEEDED(hr)) hr = ((slot_ptr)(*(void ***)statics)[6])(statics, &licence);          /* get_LicenseInformation */
    if (SUCCEEDED(hr)) hr = ((slot_bool)(*(void ***)licence)[7])(licence, &active);           /* get_IsActive */
    if (SUCCEEDED(hr)) hr = ((slot_bool)(*(void ***)licence)[8])(licence, &trial);            /* get_IsTrial */
    printf("LicenseInformation: hr %#lx, IsActive %d, IsTrial %d\n", hr, active, trial);
    if (FAILED(hr) || active != 0 || trial != 0) failures++;
    printf("result: %s\n", failures ? "FAILED" : "ok");
    return failures;
}

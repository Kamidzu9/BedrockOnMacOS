/* Observe the game's Xbox-compatible input path, including Bluetooth hotplug. */
#include <windows.h>
#include <xinput.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
    unsigned seconds = argc > 1 ? (unsigned)atoi(argv[1]) : 15;
    if (!seconds || seconds > 300) return 1;
    DWORD packets[XUSER_MAX_COUNT] = {0};
    BOOL connected[XUSER_MAX_COUNT] = {0};
    BOOL found = FALSE;
    setvbuf(stdout, NULL, _IONBF, 0);
    for (unsigned tick = 0; tick < seconds * 50; tick++)
    {
        for (DWORD slot = 0; slot < XUSER_MAX_COUNT; slot++)
        {
            XINPUT_STATE state;
            DWORD error = XInputGetState(slot, &state);
            if (error == ERROR_DEVICE_NOT_CONNECTED)
            {
                if (connected[slot]) printf("DISCONNECTED slot=%lu\n", slot);
                connected[slot] = FALSE;
                continue;
            }
            if (error != ERROR_SUCCESS)
            {
                printf("XInputGetState failed: slot=%lu error=%lu\n", slot, error);
                return 1;
            }
            found = TRUE;
            if (!connected[slot] || packets[slot] != state.dwPacketNumber)
            {
                printf("STATE slot=%lu buttons=%04x LT=%u RT=%u LX=%d LY=%d RX=%d RY=%d\n",
                       slot, state.Gamepad.wButtons, state.Gamepad.bLeftTrigger,
                       state.Gamepad.bRightTrigger, state.Gamepad.sThumbLX,
                       state.Gamepad.sThumbLY, state.Gamepad.sThumbRX, state.Gamepad.sThumbRY);
            }
            connected[slot] = TRUE;
            packets[slot] = state.dwPacketNumber;
        }
        Sleep(20);
    }
    printf("%s\n", found ? "PASS: Xbox-compatible controller detected" : "NO_CONTROLLER: pair or connect a controller and retry");
    return found ? 0 : 2;
}

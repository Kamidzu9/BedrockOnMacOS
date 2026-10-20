/* Driver handlers are compiled from the real Wine source. The hardware sink
 * models queue_mouse_message's cursor delta calculation and NO_RAW/NO_MSG
 * routing, without launching Minecraft or accessing player data. */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef unsigned int UINT, DWORD;
typedef unsigned short WORD;
typedef int BOOL, HWND, macdrv_window;
#define FALSE 0
#define INPUT_MOUSE 0
#define MOUSEEVENTF_MOVE 0x0001
#define MOUSEEVENTF_LEFTDOWN 0x0002
#define MOUSEEVENTF_LEFTUP 0x0004
#define MOUSEEVENTF_RIGHTDOWN 0x0008
#define MOUSEEVENTF_RIGHTUP 0x0010
#define MOUSEEVENTF_MIDDLEDOWN 0x0020
#define MOUSEEVENTF_MIDDLEUP 0x0040
#define MOUSEEVENTF_XDOWN 0x0080
#define MOUSEEVENTF_XUP 0x0100
#define MOUSEEVENTF_WHEEL 0x0800
#define MOUSEEVENTF_HWHEEL 0x1000
#define MOUSEEVENTF_ABSOLUTE 0x8000
#define SEND_HWMSG_NO_RAW 1
#define SEND_HWMSG_NO_MSG 2
#define MOUSE_MOVED_RELATIVE 1
#define MOUSE_MOVED_ABSOLUTE 2
#define TRACE(...) ((void)0)
typedef struct { UINT type; struct { int dx, dy; DWORD mouseData, dwFlags; unsigned long time, dwExtraInfo; } mi; } INPUT;
typedef struct { int window, type;
    struct { int button, pressed, x, y; unsigned long time_ms; } mouse_button;
    struct { int x, y, dx, dy, drag; unsigned long time_ms; } mouse_moved;
    struct { int x, y, x_scroll, y_scroll; unsigned long time_ms; } mouse_scroll;
} macdrv_event;
static int cursor_x, cursor_y, raw_x, raw_y, raw_count, cooked_count;
static UINT raw_flags;
static DWORD raw_data;
static unsigned long raw_time;
static int failures, checks;
static void check(int condition) { checks++; if (!condition) failures++; }
static void NtUserSendHardwareInput(HWND hwnd, UINT routing, const INPUT *input, int unused)
{
    UINT flags = input->mi.dwFlags;
    int x = cursor_x, y = cursor_y;
    if (flags & MOUSEEVENTF_MOVE) {
        x = (flags & MOUSEEVENTF_ABSOLUTE) ? input->mi.dx : cursor_x + input->mi.dx;
        y = (flags & MOUSEEVENTF_ABSOLUTE) ? input->mi.dy : cursor_y + input->mi.dy;
    }
    if (!(routing & SEND_HWMSG_NO_RAW)) {
        raw_x += x - cursor_x; raw_y += y - cursor_y;
        raw_count++; raw_flags = flags & ~MOUSEEVENTF_ABSOLUTE;
        raw_data = input->mi.mouseData; raw_time = input->mi.time;
    }
    if (!(routing & SEND_HWMSG_NO_MSG)) { cursor_x = x; cursor_y = y; cooked_count++; }
}
static void send_mouse_input(HWND hwnd, macdrv_window window, UINT flags, int x, int y,
                             DWORD data, BOOL drag, unsigned long time, UINT routing)
{
    INPUT input = {0}; input.type = INPUT_MOUSE;
    input.mi.dx = x; input.mi.dy = y; input.mi.dwFlags = flags;
    input.mi.mouseData = data; input.mi.time = time;
    NtUserSendHardwareInput(hwnd, routing, &input, 0);
}
/* WINE_HANDLERS */
static void reset(void)
{
    cursor_x = 640; cursor_y = 360; raw_x = raw_y = raw_count = cooked_count = 0;
    raw_flags = raw_data = 0;
}
int main(void)
{
    const UINT down[] = {MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_XDOWN, MOUSEEVENTF_XDOWN};
    const UINT up[] = {MOUSEEVENTF_LEFTUP, MOUSEEVENTF_RIGHTUP, MOUSEEVENTF_MIDDLEUP, MOUSEEVENTF_XUP, MOUSEEVENTF_XUP};
    const int positions[][2] = {{640,360}, {0,0}, {-1920,1080}, {3840,-2160}};
    macdrv_event event = {0}; event.window = 1;
    for (unsigned p = 0; p < 4; p++) for (int button = 0; button < 5; button++) for (int pressed = 0; pressed < 2; pressed++) {
        reset(); event.mouse_button.button = button; event.mouse_button.pressed = pressed;
        event.mouse_button.x = positions[p][0]; event.mouse_button.y = positions[p][1]; event.mouse_button.time_ms = 1234;
        macdrv_mouse_button(1, &event);
        check(raw_count == 1 && cooked_count == 1);
        check(raw_x == 0 && raw_y == 0);
        check(raw_flags == (pressed ? down[button] : up[button]));
        check(raw_data == (button >= 3 ? (1u << (button - 3)) : 0));
        check(raw_time == 1234 && cursor_x == positions[p][0] && cursor_y == positions[p][1]);
    }
    for (int axis = 0; axis < 2; axis++) for (int direction = -1; direction <= 1; direction += 2) {
        reset(); event.mouse_scroll.x = -1920; event.mouse_scroll.y = -80; event.mouse_scroll.time_ms = 2345;
        event.mouse_scroll.x_scroll = axis ? direction * 120 : 0;
        event.mouse_scroll.y_scroll = axis ? 0 : direction * 120;
        macdrv_mouse_scroll(1, &event);
        check(raw_count == 1 && cooked_count == 1 && raw_x == 0 && raw_y == 0);
        check(raw_flags == (axis ? MOUSEEVENTF_HWHEEL : MOUSEEVENTF_WHEEL));
        check(raw_data == (DWORD)(direction * 120) && raw_time == 2345);
        check(cursor_x == -1920 && cursor_y == -80);
    }
    /* High-rate motion interleaved with rapid clicks and cursor recentering. */
    reset();
    for (int i = 0; i < 10000; i++) {
        event.type = i % 2 ? MOUSE_MOVED_ABSOLUTE : MOUSE_MOVED_RELATIVE;
        event.mouse_moved.x = event.type == MOUSE_MOVED_ABSOLUTE ? 640 : 3;
        event.mouse_moved.y = event.type == MOUSE_MOVED_ABSOLUTE ? 360 : -2;
        event.mouse_moved.dx = 3; event.mouse_moved.dy = -2;
        macdrv_mouse_moved(1, &event);
        event.mouse_button.button = i % 2; event.mouse_button.pressed = i % 3 != 0;
        event.mouse_button.x = 640; event.mouse_button.y = 360;
        macdrv_mouse_button(1, &event);
        check(raw_x == (i + 1) * 3 && raw_y == (i + 1) * -2);
    }
    check(raw_count == 20000 && cooked_count == 20000);
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? EXIT_FAILURE : EXIT_SUCCESS;
}

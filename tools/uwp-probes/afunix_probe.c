/* Can a Windows program under Blockintosh Wine reach a macOS AF_UNIX socket, the way BedrockNative's
 * Xodus bridge does on Linux? Sends one framed message ("XSDX", type 1 = ping, little-endian u16 size, payload)
 * to the socket named by BROKER_SOCKET (a macOS path) and prints the framed reply.
 * usage: afunix_probe.exe */
#include <winsock2.h>
#include <afunix.h>
#include <stdio.h>
#include <string.h>

static int transfer(SOCKET s, char *data, int size, int write)
{
    while (size)
    {
        int n = write ? send(s, data, size, 0) : recv(s, data, size, 0);
        if (n <= 0) return -1;
        data += n; size -= n;
    }
    return 0;
}

int main(void)
{
    char path[512], header[8], reply[256];
    const char payload[] = "<Ping/>";
    SOCKADDR_UN address = {AF_UNIX};
    WSADATA wsa;
    SOCKET s;
    int size;

    setvbuf(stdout, NULL, _IONBF, 0);
    if (!GetEnvironmentVariableA("BROKER_SOCKET", path, sizeof(path))) { printf("BROKER_SOCKET unset\n"); return 2; }
    snprintf(address.sun_path, sizeof(address.sun_path), "Z:%s", path);
    WSAStartup(MAKEWORD(2, 2), &wsa);
    s = socket(AF_UNIX, SOCK_STREAM, 0);
    if (s == INVALID_SOCKET) { printf("socket: %d\n", WSAGetLastError()); return 1; }
    if (connect(s, (struct sockaddr *)&address, sizeof(address))) { printf("connect %s: %d\n", address.sun_path, WSAGetLastError()); return 1; }
    memcpy(header, "XSDX", 4); header[4] = 1; header[5] = 0; header[6] = sizeof(payload) - 1; header[7] = 0;
    if (transfer(s, header, 8, 1) || transfer(s, (char *)payload, sizeof(payload) - 1, 1)) { printf("send failed: %d\n", WSAGetLastError()); return 1; }
    if (transfer(s, header, 8, 0)) { printf("recv header failed: %d\n", WSAGetLastError()); return 1; }
    size = (unsigned char)header[6] | ((unsigned char)header[7] << 8);
    if (size >= (int)sizeof(reply) || transfer(s, reply, size, 0)) { printf("recv body failed\n"); return 1; }
    reply[size] = 0;
    printf("reply type %d, %d bytes: %s\n", header[4], size, reply);
    closesocket(s);
    WSACleanup();
    return memcmp(header, "XSDX", 4) || header[4] != 2;
}

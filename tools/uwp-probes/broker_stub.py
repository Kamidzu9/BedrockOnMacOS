"""Answer one framed ping (type 1) with a pong (type 2) on a macOS AF_UNIX socket, then exit.
A stand-in for the engine's game-session broker in the AF_UNIX reachability probe; it handles no tokens."""
import os
import socket
import struct
import sys

path = sys.argv[1]
if os.path.exists(path):
    os.unlink(path)
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(path)
os.chmod(path, 0o600)
server.listen(1)
server.settimeout(120)
connection, _ = server.accept()
header = connection.recv(8, socket.MSG_WAITALL)
magic, kind, size = header[:4], header[4] | header[5] << 8, struct.unpack('<H', header[6:8])[0]
body = connection.recv(size, socket.MSG_WAITALL) if size else b''
print('broker got', magic, kind, body, flush=True)
reply = b'<Pong/>'
connection.sendall(b'XSDX' + struct.pack('<HH', kind + 1, len(reply)) + reply)
connection.close()
server.close()
os.unlink(path)

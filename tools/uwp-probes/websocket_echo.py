"""A one-connection WebSocket echo server for websocket_probe.c, on 127.0.0.1 only.

Echoes each text or binary message, answers the close handshake with the client's code, and reports (on stderr) the
subprotocol offered and whether the probe's test header arrived. Prints the port it listens on.
usage: python3 websocket_echo.py
"""
import base64
import hashlib
import socket
import struct
import sys

GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def read_exact(connection, count):
    data = b''
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            raise ConnectionError('closed')
        data += chunk
    return data


def read_frame(connection):
    first, second = read_exact(connection, 2)
    opcode, length = first & 0x0f, second & 0x7f
    if length == 126:
        length = struct.unpack('>H', read_exact(connection, 2))[0]
    elif length == 127:
        length = struct.unpack('>Q', read_exact(connection, 8))[0]
    mask = read_exact(connection, 4) if second & 0x80 else b'\0\0\0\0'
    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(read_exact(connection, length)))
    return opcode, payload


def send_frame(connection, opcode, payload):
    header = bytes([0x80 | opcode])
    if len(payload) < 126:
        header += bytes([len(payload)])
    elif len(payload) < 65536:
        header += bytes([126]) + struct.pack('>H', len(payload))
    else:
        header += bytes([127]) + struct.pack('>Q', len(payload))
    connection.sendall(header + payload)


def main():
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen(1)
    print(listener.getsockname()[1], flush=True)
    connection, _ = listener.accept()
    request = b''
    while b'\r\n\r\n' not in request:
        request += connection.recv(4096)
    headers = {}
    for line in request.decode('latin-1').split('\r\n')[1:]:
        if ':' in line:
            key, value = line.split(':', 1)
            headers[key.strip().lower()] = value.strip()
    accept = base64.b64encode(hashlib.sha1(headers['sec-websocket-key'].encode() + GUID).digest()).decode()
    protocol = headers.get('sec-websocket-protocol', '').split(',')[0].strip()
    print('echo: subprotocol offered:', protocol or '(none)', file=sys.stderr)
    print('echo: test header arrived:', headers.get('x-blockintosh-probe') == 'header-check', file=sys.stderr)
    response = ('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                'Sec-WebSocket-Accept: ' + accept + '\r\n' + ('Sec-WebSocket-Protocol: ' + protocol + '\r\n' if protocol else '')
                + '\r\n')
    connection.sendall(response.encode())
    while True:
        opcode, payload = read_frame(connection)
        if opcode in (1, 2):
            print('echo: %s message, %d bytes' % ('text' if opcode == 1 else 'binary', len(payload)), file=sys.stderr)
            send_frame(connection, opcode, payload)
        elif opcode == 8:
            print('echo: close, code %d' % (struct.unpack('>H', payload[:2])[0] if len(payload) >= 2 else 1005), file=sys.stderr)
            send_frame(connection, 8, payload[:2])
            break
        elif opcode == 9:
            send_frame(connection, 10, payload)
    connection.close()


if __name__ == '__main__':
    main()

import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_discord as discord


class DiscordTests(unittest.TestCase):
    def snapshot(self, **changes):
        return dict(enabled=True, applicationID=discord.APPLICATION_ID, showLauncher=True,
                    shareActivity=True, phase='launcher', page='Play', launcherStartedAt=100,
                    gameStartedAt=200, edition='release', version='1.21.100', **changes)

    def worker(self):
        worker = discord.Worker(-1, Mock(), paths=[])
        worker.snapshot = self.snapshot()
        worker.received = time.monotonic()
        worker.connection = Mock()
        worker.client_id = discord.APPLICATION_ID
        worker.ready = True
        return worker

    def test_launcher_game_world_preview_and_editor(self):
        snapshot = self.snapshot()
        launcher = discord.activity(snapshot)
        self.assertEqual(launcher['details'], 'In the launcher')
        self.assertEqual(launcher['timestamps']['start'], 100)
        snapshot.update(phase='game', edition='preview')
        game = discord.activity(snapshot)
        self.assertEqual(game['details'], 'Playing Minecraft')
        self.assertIn('Minecraft Preview', game['state'])
        self.assertEqual(game['assets']['small_image'], 'minecraft_preview')
        self.assertEqual(game['timestamps']['start'], 200)
        snapshot.update(phase='world', label='Singleplayer', startedAt=300)
        self.assertEqual(discord.activity(snapshot)['details'], 'Singleplayer')
        self.assertEqual(discord.activity(snapshot)['timestamps']['start'], 300)
        snapshot.update(label='LAN world', detail='Hosting LAN')
        self.assertIn('Hosting LAN', discord.activity(snapshot)['state'])
        snapshot.update(label='Realm', detail=None)
        self.assertEqual(discord.activity(snapshot)['details'], 'Realm')
        snapshot.update(editor=True)
        self.assertEqual(discord.activity(snapshot)['details'], 'Using The Editor')

    def test_privacy_controls_clear_and_redact_activity(self):
        snapshot = self.snapshot()
        snapshot['enabled'] = False
        self.assertIsNone(discord.activity(snapshot))
        snapshot.update(enabled=True, showLauncher=False)
        self.assertIsNone(discord.activity(snapshot))
        snapshot.update(phase='world', label='Private server', startedAt=300, shareActivity=False)
        value = discord.activity(snapshot)
        self.assertEqual(value['details'], 'Playing Minecraft')
        self.assertEqual(value['timestamps']['start'], 200)
        self.assertNotIn('Private', json.dumps(value))

    def test_payload_allowlist_never_exports_account_paths_or_join_data(self):
        snapshot = self.snapshot()
        snapshot.update(token='SECRET', gamertag='PRIVATE', worldPath='/secret/world',
                        party={'size': [1, 4]}, secrets={'join': 'SECRET'}, iconPath='/secret/icon.jpeg')
        value = discord.activity(snapshot)
        self.assertNotIn('SECRET', json.dumps(value))
        self.assertNotIn('PRIVATE', json.dumps(value))
        self.assertNotIn('/secret', json.dumps(value))
        self.assertNotIn('party', value)
        self.assertNotIn('secrets', value)

    def test_application_ids_and_utf8_limits(self):
        for identifier in ('', '0', '١' * 18, '1' * 21, 1558843816000360539, None):
            snapshot = self.snapshot(); snapshot['applicationID'] = identifier
            self.assertIsNone(discord.activity(snapshot))
        snapshot = self.snapshot(); snapshot.update(phase='world', label='🌍' * 100 + '\n')
        self.assertLessEqual(len(discord.activity(snapshot)['details'].encode()), 128)
        self.assertEqual(discord.timestamp(float('nan'), 100), 100)

    def test_socket_discovery_all_slots_and_environment_fallbacks(self):
        paths = list(discord.socket_paths({'XDG_RUNTIME_DIR': '/runtime', 'TMPDIR': '/private/tmp', 'TMP': '/runtime', 'TEMP': 'relative'}))
        self.assertEqual(paths[0], '/runtime/discord-ipc-0')
        self.assertIn('/private/tmp/discord-ipc-9', paths)
        self.assertIn('/tmp/discord-ipc-9', paths)
        self.assertEqual(len(paths), 30)

    def test_fragmented_frames_ping_and_matching_ack(self):
        worker = self.worker()
        worker.ready = False
        ready = discord.frame(1, {'evt': 'READY'})
        worker.connection.recv.side_effect = [ready[:3], ready[3:] + discord.frame(3, {'ping': 1})]
        worker.receive(); self.assertFalse(worker.ready)
        worker.receive(); self.assertTrue(worker.ready)
        self.assertEqual(worker.connection.sendall.call_args.args[0], discord.frame(4, {'ping': 1}))
        worker.send_activity({'details': 'Singleplayer'})
        nonce = worker.pending[0]
        worker.connection.recv.side_effect = None
        worker.connection.recv.return_value = discord.frame(1, {'cmd': 'SET_ACTIVITY', 'nonce': 'unrelated'})
        worker.receive(); self.assertIsNotNone(worker.pending)
        worker.connection.recv.return_value = discord.frame(1, {'cmd': 'SET_ACTIVITY', 'nonce': nonce})
        worker.receive(); self.assertIsNone(worker.pending)
        self.assertEqual(worker.published, {'details': 'Singleplayer'})

    def test_updates_are_coalesced_and_rate_limited(self):
        worker = self.worker()
        worker.published = discord.activity(worker.snapshot)
        worker.sent_at = time.monotonic()
        worker.snapshot.update(phase='world', label='Singleplayer')
        worker.tick(); worker.connection.sendall.assert_not_called()
        worker.snapshot.update(label='LAN world')
        worker.sent_at -= discord.UPDATE_SECONDS
        worker.tick()
        message = json.loads(worker.connection.sendall.call_args.args[0][8:])
        self.assertEqual(message['args']['activity']['details'], 'LAN world')
        worker.tick(); self.assertEqual(worker.connection.sendall.call_count, 1)

    def test_disable_and_expired_lease_clear_immediately(self):
        for stale in (False, True):
            worker = self.worker(); connection = worker.connection
            if stale: worker.received -= discord.LEASE_SECONDS
            else: worker.snapshot['enabled'] = False
            worker.tick()
            message = json.loads(connection.sendall.call_args.args[0][8:])
            self.assertIsNone(message['args']['activity'])
            connection.close.assert_called_once()
            self.assertIsNone(worker.connection)

    def test_close_oversized_and_error_frames_are_rejected(self):
        for response in (struct.pack('<II', 1, discord.MAX_FRAME + 1), discord.frame(2, {}),
                         discord.frame(1, {'evt': 'ERROR', 'data': {'message': 'PRIVATE'}})):
            worker = self.worker(); worker.connection.recv.return_value = response
            with self.assertRaises((ValueError, OSError)) as raised: worker.receive()
            self.assertNotIn('PRIVATE', str(raised.exception))

    def test_missing_client_retries_without_blocking_gameplay(self):
        worker = discord.Worker(-1, Mock(), paths=['/no-such-discord-ipc'])
        worker.snapshot = self.snapshot(); worker.received = time.monotonic()
        worker.tick()
        self.assertIsNone(worker.connection)
        self.assertGreater(worker.retry_at, time.monotonic())
        self.assertEqual(worker.last_status, 'Waiting for Discord desktop')

    def test_redacting_details_clears_pending_activity_without_throttle(self):
        worker = self.worker(); connection = worker.connection
        worker.snapshot.update(phase='world', label='Private server')
        worker.send_activity(discord.activity(worker.snapshot))
        redacted = dict(worker.snapshot, shareActivity=False)
        with patch.object(discord.os, 'read', return_value=json.dumps(redacted).encode() + b'\n'):
            self.assertTrue(worker.read_input())
        with patch.object(worker, 'connect') as connect:
            worker.tick()
        message = json.loads(connection.sendall.call_args.args[0][8:])
        self.assertIsNone(message['args']['activity'])
        connection.close.assert_called_once()
        connect.assert_called_once_with(discord.APPLICATION_ID)

    def test_worker_command_does_not_resolve_profile_or_read_accounts(self):
        import launcher_service as service
        with patch.object(sys, 'argv', ['launcher_service', 'discord-presence']), \
                patch.object(discord, 'main') as main, patch.object(service, 'find_profile') as profile, \
                patch.object(service.accounts, 'status') as accounts:
            service.main()
        main.assert_called_once_with()
        profile.assert_not_called()
        accounts.assert_not_called()

    def test_real_socket_handshake_publish_disconnect_reconnect_and_eof_clear(self):
        def read_frame(connection):
            def exact(size):
                data = b''
                while len(data) < size:
                    part = connection.recv(size - len(data))
                    if not part: raise EOFError()
                    data += part
                return data
            opcode, size = struct.unpack('<II', exact(8))
            return opcode, json.loads(exact(size))

        # /tmp keeps the Unix socket path under macOS's sockaddr_un limit.
        with tempfile.TemporaryDirectory(dir='/tmp') as folder:
            path = str(Path(folder) / 'discord-ipc-9')
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            server.bind(path); server.listen(); server.settimeout(4)
            read_fd, write_fd = os.pipe()
            worker = discord.Worker(read_fd, Mock(), paths=[path], pid=1234)
            thread = threading.Thread(target=worker.run, daemon=True)
            connections = []
            with patch.object(discord, 'RETRY_SECONDS', 0.01):
                thread.start()
                try:
                    os.write(write_fd, json.dumps(self.snapshot()).encode() + b'\n')
                    for attempt in range(2):
                        connection, _ = server.accept(); connections.append(connection); connection.settimeout(4)
                        opcode, handshake = read_frame(connection)
                        self.assertEqual((opcode, handshake), (0, {'v': 1, 'client_id': discord.APPLICATION_ID}))
                        connection.sendall(discord.frame(1, {'evt': 'READY'}))
                        opcode, message = read_frame(connection)
                        self.assertEqual(opcode, 1)
                        self.assertEqual(message['args']['pid'], 1234)
                        self.assertEqual(message['args']['activity']['details'], 'In the launcher')
                        connection.sendall(discord.frame(1, {'cmd': 'SET_ACTIVITY', 'nonce': message['nonce']}))
                        if attempt == 0: connection.close()
                    os.close(write_fd); write_fd = None
                    _, cleared = read_frame(connection)
                    self.assertIsNone(cleared['args']['activity'])
                    thread.join(3); self.assertFalse(thread.is_alive())
                finally:
                    if write_fd is not None: os.close(write_fd)
                    thread.join(3)
                    os.close(read_fd)
                    for connection in connections: connection.close()
                    server.close()


if __name__ == '__main__':
    unittest.main()

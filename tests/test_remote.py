import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import AsyncMock, Mock
sys.path.insert(0,str(Path(__file__).parents[1]/'app/src/main/python'))
import remote_core as r
class Tests(unittest.TestCase):
    def test_local(self):
        for ip in ('192.168.1.123','10.8.0.4','172.20.1.1'): self.assertEqual(r.local_ip(ip),ip)
    def test_block_public_and_injection(self):
        for ip in ('8.8.8.8','127.0.0.1','169.254.1.1','192.168.1.2:8001','http://192.168.1.2','192.168.1.2/24','::1'):
            with self.assertRaises(ValueError): r.local_ip(ip)
    def test_keys(self):
        self.assertEqual(r.key_name('KEY_VOLUP'),'KEY_VOLUP')
        self.assertEqual(r.key_name('KEY_9'),'KEY_9')
        with self.assertRaises(ValueError): r.key_name('not_a_key')
    def test_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'pair.json'; self.assertEqual(r.read_state(f),{})
            r.save_state(f,{'x':{'token':'dummy','session':'1'}})
            self.assertEqual(r.read_state(f)['x']['session'],'1')
            self.assertEqual(f.stat().st_mode & 0o777,0o600)
    def test_ws_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=r.Controller(str(Path(tmp)/'pair.json'))
            try:
                c.mode='websocket'; c.ws=AsyncMock()
                self.assertTrue(json.loads(c.key('KEY_VOLUP'))['ok'])
                payload=json.loads(c.ws.send.call_args.args[0])
                self.assertEqual(payload['params']['DataOfCmd'],'KEY_VOLUP')
                self.assertEqual(payload['method'],'ms.remote.control')
                self.assertFalse(json.loads(c.key('KEY_NOT_VALID'))['ok'])
            finally: c.shutdown()
    def test_no_unpaired_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=r.Controller(str(Path(tmp)/'pair.json'))
            try: self.assertFalse(json.loads(c.key('KEY_ENTER'))['ok'])
            finally: c.shutdown()
    def test_forget(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'pair.json';r.save_state(f,{'192.168.1.123':{'token':'t','session':'1'}})
            c=r.Controller(str(f))
            try:
                self.assertTrue(json.loads(c.forget('192.168.1.123'))['ok'])
                self.assertEqual(r.read_state(f),{})
            finally: c.shutdown()
    def test_heartbeat(self):
        import asyncio
        class ConnectionClosedError(Exception): pass
        ws=AsyncMock()
        ws.recv.side_effect=['1::','2::','2::','5::payload',ConnectionClosedError()]
        asyncio.run(r.encrypted_receive_loop(ws))
        self.assertEqual([c.args[0] for c in ws.send.call_args_list],['2::','2::'])
    def test_reconnect_before_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            c=r.Controller(str(Path(tmp)/'pair.json'))
            try:
                c.mode='encrypted';c.remote=Mock();c.remote.is_alive.return_value=False
                c._restore_encrypted=AsyncMock(return_value=True)
                c._send_encrypted=AsyncMock()
                result=json.loads(c.key('KEY_VOLUP'))
                self.assertTrue(result['ok'])
                c._restore_encrypted.assert_awaited_once()
                c._send_encrypted.assert_awaited_once_with('KEY_VOLUP')
            finally:
                c.remote=None;c.shutdown()
    def test_reconnect_after_closed(self):
        class ConnectionClosedError(Exception): pass
        with tempfile.TemporaryDirectory() as tmp:
            c=r.Controller(str(Path(tmp)/'pair.json'))
            try:
                c.mode='encrypted';c.remote=Mock();c.remote.is_alive.return_value=True
                c._restore_encrypted=AsyncMock(return_value=True)
                c._send_encrypted=AsyncMock(side_effect=[ConnectionClosedError(),None])
                self.assertTrue(json.loads(c.key('KEY_VOLUP'))['ok'])
                self.assertEqual(c._send_encrypted.await_count,2)
                c._restore_encrypted.assert_awaited_once()
            finally:
                c.remote=None;c.shutdown()
    def test_no_power_replay(self):
        class ConnectionClosedError(Exception): pass
        with tempfile.TemporaryDirectory() as tmp:
            c=r.Controller(str(Path(tmp)/'pair.json'))
            try:
                c.mode='encrypted';c.remote=Mock();c.remote.is_alive.return_value=True
                c._restore_encrypted=AsyncMock(return_value=True)
                c._send_encrypted=AsyncMock(side_effect=ConnectionClosedError())
                self.assertFalse(json.loads(c.key('KEY_POWEROFF'))['ok'])
                c._send_encrypted.assert_awaited_once()
                c._restore_encrypted.assert_not_awaited()
            finally:
                c.remote=None;c.shutdown()
if __name__=='__main__': unittest.main()

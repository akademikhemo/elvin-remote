import sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import AsyncMock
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
if __name__=='__main__': unittest.main()

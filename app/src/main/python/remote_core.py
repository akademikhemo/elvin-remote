"""Local-only Samsung remote. No cloud or analytics."""
import asyncio,base64,ipaddress,json,logging,os,re,threading,urllib.parse
from pathlib import Path
logging.getLogger('samsungtvws').setLevel(logging.CRITICAL)
NETS=tuple(ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))
KEYS=frozenset('POWER POWEROFF SOURCE MUTE CHUP CHDOWN VOLUP VOLDOWN MENU CONTENTS HOME GUIDE TOOLS INFO CH_LIST RETURN EXIT UP DOWN LEFT RIGHT ENTER RED GREEN YELLOW BLUE REWIND PLAY PAUSE STOP FF REC PRECH TTX_MIX PICTURE_SIZE AD PMODE SOUND_MODE CAPTION E_MANUAL SEARCH EXTRA HDMI DTV TV 0 1 2 3 4 5 6 7 8 9'.split())
def local_ip(value):
    ip=ipaddress.IPv4Address(str(value).strip())
    if not any(ip in net for net in NETS): raise ValueError('Yalnız lokal IPv4 ünvanı qəbul edilir.')
    return str(ip)
def key_name(value):
    k=str(value)
    if not k.startswith('KEY_') or k[4:] not in KEYS: raise ValueError('Naməlum düymə.')
    return k
def read_state(path):
    try:
        obj=json.loads(Path(path).read_text())
        return obj if isinstance(obj,dict) else {}
    except (OSError,ValueError): return {}
def save_state(path,obj):
    p=Path(path); temp=p.with_suffix('.tmp')
    with open(temp,'w',encoding='utf-8') as f: json.dump(obj,f)
    os.chmod(temp,0o600); os.replace(temp,p)
def safe_error(exc):
    if isinstance(exc,(asyncio.TimeoutError,TimeoutError)): return 'Vaxt bitdi. TV açıqdırmı və icazə verilibmi?'
    if isinstance(exc,ValueError): return 'Məlumat düzgün deyil və ya cihaz gözlənilməyən cavab qaytardı.'
    if isinstance(exc,(OSError,ConnectionError)): return 'Şəbəkə bağlantısı kəsildi və ya port əlçatan deyil.'
    return 'Əməliyyat alınmadı ('+type(exc).__name__+').'
async def encrypted_receive_loop(connection):
    """Reply to legacy Socket.IO heartbeat packets on the same connection."""
    try:
        while True:
            packet=await connection.recv()
            if isinstance(packet,str) and packet.startswith('2::'):
                await connection.send(packet)
    except Exception as exc:
        if type(exc).__name__ not in ('ConnectionClosed','ConnectionClosedOK','ConnectionClosedError'):
            raise

class Controller:
    def __init__(self,statefile):
        self.statefile=statefile; self.loop=asyncio.new_event_loop()
        self.thread=threading.Thread(target=self.loop.run_forever,daemon=True); self.thread.start()
        self.host=self.mode=self.http=self.auth=self.remote=self.ws=self.listener=None
    def _call(self,coro,timeout=45):
        future=asyncio.run_coroutine_threadsafe(coro,self.loop)
        try: return json.dumps(future.result(timeout),ensure_ascii=False)
        except Exception as e:
            future.cancel()
            return json.dumps({'ok':False,'message':safe_error(e)},ensure_ascii=False)
    async def _http(self):
        import aiohttp
        if self.http is None or self.http.closed:
            self.http=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),trust_env=False)
        return self.http
    async def _disconnect(self):
        self.mode=None
        if self.listener:
            self.listener.cancel(); await asyncio.gather(self.listener,return_exceptions=True); self.listener=None
        if self.ws:
            try: await asyncio.wait_for(self.ws.close(),3)
            except Exception: pass
        self.ws=None
        if self.remote:
            try: await asyncio.wait_for(self.remote.close(),3)
            except Exception: pass
        self.remote=self.auth=None
        if self.http: await self.http.close()
        self.http=None
    async def _port(self,host,port):
        try:
            _,writer=await asyncio.wait_for(asyncio.open_connection(host,port),1.3)
            writer.close(); await writer.wait_closed(); return True
        except Exception: return False
    async def _probe(self,host):
        http=await self._http()
        try:
            async with http.get('http://'+host+':8001/api/v2/',allow_redirects=False,timeout=2) as response:
                if response.status!=200: return None
                data=await response.json(content_type=None); d=data.get('device',{})
                if 'samsung' not in (str(d.get('type',''))+' '+str(d.get('description',''))).lower(): return None
                return {'ip':host,'name':str(d.get('name') or d.get('modelName') or 'Samsung TV')[:80],'model':str(d.get('modelName',''))[:80]}
        except Exception: return None
    async def _diagnose(self,host):
        host=local_ip(host); ports=(8001,8080,8000,8002,55000)
        results=await asyncio.gather(*[self._port(host,p) for p in ports]); tv=await self._probe(host)
        return {'ok':True,'message':(tv['name']+'\n' if tv else '')+' · '.join(str(p)+(': açıq' if yes else ': bağlı/əlçatmaz') for p,yes in zip(ports,results))}
    async def _discover(self,address):
        net=ipaddress.ip_network(local_ip(address)+'/24',strict=False); gate=asyncio.Semaphore(24)
        async def one(ip):
            async with gate: return await self._probe(str(ip))
        out=await asyncio.gather(*[one(x) for x in net.hosts() if str(x)!=address]); found=[x for x in out if x]
        found.sort(key=lambda x:ipaddress.IPv4Address(x['ip']))
        return {'ok':True,'devices':found,'message':str(len(found))+' Samsung cihazı tapıldı.'}
    async def _connect(self,host,mode):
        host=local_ip(host); await self._disconnect(); self.host=host
        if mode=='auto': mode='encrypted' if await self._port(host,8080) and await self._port(host,8000) else 'websocket'
        if mode=='encrypted':
            from samsungtvws.encrypted.authenticator import SamsungTVEncryptedWSAsyncAuthenticator
            saved=read_state(self.statefile).get(host,{})
            if isinstance(saved,dict) and saved.get('token') and saved.get('session'):
                try:
                    await self._open_encrypted(saved['token'],saved['session'])
                    return {'ok':True,'message':'J seriyası: saxlanmış cütləşmə ilə qoşuldu.'}
                except Exception:
                    await self._disconnect()
                    return {'ok':False,'message':'Saxlanmış cütləşmə alınmadı. Cütləşməni sıfırlayıb yenidən qoşul.'}
            self.auth=SamsungTVEncryptedWSAsyncAuthenticator(host,web_session=await self._http(),port=8080,timeout=12)
            await self.auth.start_pairing()
            return {'ok':True,'pin':True,'message':'TV ekranındakı 4 rəqəmli PIN-i daxil et.'}
        if mode!='websocket': raise ValueError('mode')
        from websockets.asyncio.client import connect
        name=urllib.parse.quote(base64.b64encode(b'Elvin remote').decode(),safe='')
        self.ws=await connect('ws://'+host+':8001/api/v2/channels/samsung.remote.control?name='+name,open_timeout=8,close_timeout=2,max_size=262144)
        try:
            async def authorize():
                while True:
                    event=json.loads(await self.ws.recv()).get('event')
                    if event=='ms.channel.connect': return
                    if event in ('ms.channel.unauthorized','ms.channel.timeOut','ms.error'): raise ConnectionError('TV refused')
            await asyncio.wait_for(authorize(),30)
        except Exception:
            await self._disconnect(); raise
        self.mode='websocket'; self.listener=asyncio.create_task(self._listen())
        return {'ok':True,'message':'WebSocket qoşuldu. Düymələri sına.'}
    async def _listen(self):
        try:
            async for _ in self.ws: pass
        except Exception: pass
    async def _open_encrypted(self,token,session):
        from samsungtvws.encrypted.remote import SamsungTVEncryptedWSAsyncRemote
        class HeartbeatRemote(SamsungTVEncryptedWSAsyncRemote):
            _do_start_listening=staticmethod(encrypted_receive_loop)
        self.remote=HeartbeatRemote(self.host,web_session=await self._http(),token=str(token),session_id=str(session),port=8000,timeout=8,key_press_delay=0.12)
        await self.remote.start_listening(); self.mode='encrypted'
    async def _pin(self,pin):
        if self.auth is None or not re.fullmatch(r'[0-9]{4}',str(pin)):
            return {'ok':False,'message':'Cütləşməni başlat və 4 rəqəmli PIN yaz.'}
        token=await self.auth.try_pin(str(pin))
        if not token: return {'ok':False,'pin':True,'message':'PIN qəbul edilmədi. Yenidən sına.'}
        sid=await self.auth.get_session_id_and_close()
        if not sid: raise ConnectionError('No session')
        self.auth=None; data=read_state(self.statefile); data[self.host]={'token':str(token),'session':str(sid)}
        save_state(self.statefile,data); await self._open_encrypted(token,sid)
        return {'ok':True,'message':'PIN qəbul edildi. Düymələri sına.'}
    async def _restore_encrypted(self):
        saved=read_state(self.statefile).get(self.host,{})
        if not isinstance(saved,dict) or not saved.get('token') or not saved.get('session'):
            return False
        await self._disconnect()
        # Keep the selected mode so the next button can try again if the TV is temporarily offline.
        self.mode='encrypted'
        try:
            await asyncio.wait_for(self._open_encrypted(saved['token'],saved['session']),10)
            return True
        except Exception:
            await self._disconnect()
            self.mode='encrypted'
            return False
    async def _send_encrypted(self,key):
        from samsungtvws.encrypted.remote import SendRemoteKey
        await self.remote.send_command(SendRemoteKey.click(key),key_press_delay=0.10)
    async def _key(self,key):
        key=key_name(key)
        if self.mode=='encrypted':
            restored=False
            if self.remote is None or not self.remote.is_alive():
                if not await self._restore_encrypted():
                    return {'ok':False,'recoverable':True,'message':'TV əlçatmazdır. Növbəti düymədə avtomatik qoşulacaq.'}
                restored=True
            try:
                await self._send_encrypted(key)
            except Exception as exc:
                if type(exc).__name__ not in ('ConnectionClosed','ConnectionClosedError','ConnectionClosedOK'):
                    raise
                # Delivery can be ambiguous after a socket closes. Never replay a
                # power or toggle command automatically after an attempted send.
                if key in ('KEY_POWER','KEY_POWEROFF','KEY_MUTE','KEY_PLAY','KEY_PAUSE','KEY_PRECH'):
                    if key not in ('KEY_POWER','KEY_POWEROFF'):
                        await self._restore_encrypted()
                    return {'ok':False,'recoverable':True,'message':'Bağlantı kəsildi. Əmrin icrasını TV-də yoxla.'}
                if restored or not await self._restore_encrypted():
                    return {'ok':False,'recoverable':True,'message':'Bağlantı kəsildi. Növbəti düymədə yenidən yoxlanacaq.'}
                try:
                    await self._send_encrypted(key)
                except Exception as retry_exc:
                    if type(retry_exc).__name__ not in ('ConnectionClosed','ConnectionClosedError','ConnectionClosedOK'):
                        raise
                    return {'ok':False,'recoverable':True,'message':'TV bağlantını bağladı. Növbəti düymədə yenidən yoxlanacaq.'}
                restored=True
            if restored:
                return {'ok':True,'message':'Avtomatik qoşuldu · Göndərildi: '+key[4:]}
        elif self.mode=='websocket' and self.ws:
            await self.ws.send(json.dumps({'method':'ms.remote.control','params':{'Cmd':'Click','DataOfCmd':key,'Option':'false','TypeOfRemote':'SendRemoteKey'}}))
        else: return {'ok':False,'message':'Əvvəlcə TV-yə qoşul.'}
        return {'ok':True,'message':'Göndərildi: '+key[4:]}
    async def _forget(self,host):
        host=local_ip(host); await self._disconnect()
        data=read_state(self.statefile); data.pop(host,None); save_state(self.statefile,data)
        return {'ok':True,'message':'Yerli cütləşmə məlumatı silindi.'}
    def connect(self,host,mode): return self._call(self._connect(host,mode),45)
    def pin(self,pin): return self._call(self._pin(pin),40)
    def key(self,key): return self._call(self._key(key),40)
    def diagnose(self,host): return self._call(self._diagnose(host),10)
    def discover(self,ip): return self._call(self._discover(ip),35)
    def forget(self,host): return self._call(self._forget(host),12)
    def disconnect(self):
        async def task():
            await self._disconnect(); return {'ok':True,'message':'Bağlantı bağlandı.'}
        return self._call(task(),12)
    def shutdown(self):
        self.disconnect(); self.loop.call_soon_threadsafe(self.loop.stop); self.thread.join(timeout=2)
        if not self.thread.is_alive(): self.loop.close()

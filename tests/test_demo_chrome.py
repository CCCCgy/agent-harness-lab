"""Chrome DevTools Protocol over an isolated loopback WebSocket."""
import base64
import functools
import http.server
import json
import os
import socket
import struct
import subprocess
import threading
import time
import unittest
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

from harness_lab.common import ROOT, scratch

CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'


class CDP:
    def __init__(self, port, url):
        self.sock = socket.create_connection(('127.0.0.1',port),timeout=10)
        path = '/'+url.split('/',3)[3]
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n'
                           'Upgrade: websocket\r\nConnection: Upgrade\r\n'
                           f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        self.reader = self.sock.makefile('rb')
        if b' 101 ' not in self.reader.readline():
            raise RuntimeError('WebSocket handshake failed')
        while self.reader.readline().strip():
            pass
        self.seq = 0
        self.events = []

    def send(self, method, **params):
        self.seq += 1
        msg = json.dumps(dict(id=self.seq,method=method,params=params)).encode()
        mask = os.urandom(4)
        size = len(msg)
        header = bytes([128+size]) if size<126 else b'\xfe'+struct.pack('>H',size)
        self.sock.sendall(b'\x81'+header+mask+bytes(x^mask[i%4] for i,x in enumerate(msg)))
        read = self.reader.read
        buf = bytearray()
        while True:
            op,n = read(2)
            if n in (126,127):
                n = int.from_bytes(read(2 if n==126 else 8),'big')
            buf.extend(read(n))
            if not op & 128:
                continue
            response = json.loads(buf)
            buf.clear()
            if response.get('id')==self.seq:
                if 'error' in response:
                    raise RuntimeError(response)
                return response['result']
            self.events.append(response)

    def js(self,expression):
        res = self.send('Runtime.evaluate',expression=expression,returnByValue=True)
        if 'exceptionDetails' in res:
            raise AssertionError(res)
        return res['result'].get('value')

    def close(self):
        self.reader.close()
        self.sock.close()


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):
        pass


class Demo(unittest.TestCase):
    def test_page(self):
        page = ROOT/'demo/index.html'
        source = page.read_text(encoding='utf8')
        for forbidden in ('innerHTML','http://','https://'):
            self.assertNotIn(forbidden,source)
        expected = json.loads((ROOT/'results/benchmark_summary.json').read_text(encoding='utf8'))
        with scratch() as folder:
            server = http.server.ThreadingHTTPServer(('127.0.0.1',0),
                functools.partial(Handler,directory=str(page.parent)))
            threading.Thread(target=server.serve_forever,daemon=True).start()
            origin = f'http://127.0.0.1:{server.server_port}/'
            proc = subprocess.Popen([CHROME,'--headless=new','--no-first-run',
                '--no-default-browser-check','--disable-background-networking','--disable-sync',
                '--disable-extensions','--disable-component-update','--disable-gpu',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                '--remote-debugging-port=0','--user-data-dir='+folder,'about:blank'],
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            client = None
            try:
                portfile = Path(folder)/'DevToolsActivePort'
                for _ in range(200):
                    if portfile.exists() and portfile.stat().st_size:
                        break
                    time.sleep(.05)
                port = int(portfile.read_text().splitlines()[0])
                opener = build_opener(ProxyHandler({}))
                with opener.open(f'http://127.0.0.1:{port}/json/list',timeout=5) as response:
                    tab = next(t for t in json.load(response) if t['type']=='page')
                client = CDP(port,tab['webSocketDebuggerUrl'])
                send,js = client.send,client.js
                for domain in ('Page','Runtime','Network','Log'):
                    send(domain+'.enable')
                viewports = set()
                issues = []
                for url in (origin+'index.html',page.as_uri()):
                    send('Page.navigate',url=url)
                    for _ in range(100):
                        if js("location.href==="+json.dumps(url)+" && document.readyState==='complete'"):
                            break
                        time.sleep(.05)
                    else:
                        self.fail(url)
                    self.assertEqual(js("JSON.parse(document.querySelector('#data').textContent)"),expected)
                    for width in (1440,900):
                        send('Emulation.setDeviceMetricsOverride',width=width,height=900,
                             deviceScaleFactor=1,mobile=False)
                        viewports.add(f"{js('innerWidth')}×{js('innerHeight')}")
                        for i,row in enumerate(expected['labs']):
                            js(f"document.querySelectorAll('nav button')[{i}].click()")
                            self.assertEqual(js("Array.from(document.querySelectorAll('nav button')).findIndex(b=>b.ariaPressed==='true')"),i)
                            self.assertEqual(js("innerWidth"),width)
                            self.assertEqual(js("innerHeight"),900)
                            self.assertTrue(js("document.querySelector('svg').childElementCount>0"))
                            values = js("""Array.from(document.querySelectorAll('.metric b'))
                                .filter(e=>e.offsetWidth && e.offsetHeight).map(e=>e.innerText)""")
                            self.assertEqual(values,js(f"Object.values(data.labs[{i}]).flatMap(r=>Object.values(r.metrics).map(String))"))
                            self.assertTrue(values)
                            before = js("document.querySelector('#out').innerText")
                            js("document.querySelector('#step').click()")
                            self.assertNotEqual(before,js("document.querySelector('#out').innerText"))
                            if not js("""(()=>{
                                const s=document.querySelector('select');
                                for(let i=0;i<s.length;i++){
                                    s.selectedIndex=i;s.dispatchEvent(new Event('change'));
                                    if(document.documentElement.scrollWidth>innerWidth)return false
                                }return true})()"""):
                                issues.append((i,width))
                for e in client.events:
                    kind,p = e['method'],e['params']
                    if kind=='Runtime.exceptionThrown':
                        issues.append(p)
                    if kind=='Log.entryAdded':
                        self.assertNotEqual(p['entry']['level'],'error',p)
                    if kind=='Network.requestWillBeSent':
                        u = p['request']['url']
                        if u not in (origin+'index.html',page.as_uri(),'data:,'):
                            issues.append(u)
                self.assertFalse(issues)
                print('BROWSER '+json.dumps(dict(viewports=sorted(viewports),browser_issues=len(issues))))
            finally:
                server.shutdown()
                server.server_close()
                if client:
                    try:
                        client.send('Browser.close')
                    finally:
                        client.close()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait()


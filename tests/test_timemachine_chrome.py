"""Exercise the standalone player with Chrome's real input and file controls."""
import base64
import json
import struct
import subprocess
import time
import unittest
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
from harness_lab.common import ROOT, TEMP, scratch
from tests.test_demo_chrome import CHROME, CDP

SHOTS = TEMP.parent/'timemachine-screenshots'


class TimeMachineChrome(unittest.TestCase):
    def test_interactions(self):
        page = ROOT/'demo/timemachine.html'
        self.assertEqual(SHOTS.resolve(),SHOTS)
        SHOTS.mkdir(exist_ok=True)
        with scratch() as folder:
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
                send('Page.navigate',url=page.as_uri())
                for _ in range(150):
                    if js("document.querySelectorAll('nav button').length===6"):
                        break
                    time.sleep(.05)
                else:
                    self.fail(str(client.events[-3:]))

                def shot(name):
                    raw = base64.b64decode(send('Page.captureScreenshot',format='png')['data'])
                    self.assertEqual(struct.unpack('>II',raw[16:24]),(width,900))
                    dest = SHOTS/name
                    self.assertEqual(dest.resolve(),dest)
                    dest.write_bytes(raw)

                def fits():
                    self.assertTrue(js('document.documentElement.scrollWidth<=innerWidth'))
                    self.assertTrue(js("document.querySelectorAll('article').length>=1"))

                def click(selector):
                    js(f"document.querySelector({selector!r}).click()")

                def key(code):
                    for kind in ('keyDown','keyUp'):
                        send('Input.dispatchKeyEvent',type=kind,code=code,key=code)

                for width in (1440,960):
                    send('Emulation.setDeviceMetricsOverride',width=width,height=900,
                         deviceScaleFactor=1,mobile=False)
                    viewports.add(f"{js('innerWidth')}×{js('innerHeight')}")
                    for i in range(6):
                        click(f'nav button:nth-child({i+1})')
                        self.assertEqual(js('lab'),i)
                        click('#next')
                        self.assertEqual(js('pos'),1)
                        click('#prev')
                        self.assertEqual(js('pos'),0)
                        x,y,w = js("(()=>{const r=scrub.getBoundingClientRect();return [r.x+8,r.y+9,r.width-16]})()")
                        for kind,offset in [('mousePressed',0),('mouseMoved',w*.5),('mouseReleased',w*.5)]:
                            send('Input.dispatchMouseEvent',type=kind,x=x+offset,y=y,
                                 button='left',buttons=0 if kind=='mouseReleased' else 1,clickCount=1)
                        self.assertGreater(js('pos'),0)
                        click('#reset')
                        old = js('JSON.stringify(paths)')
                        click('#fault')
                        self.assertNotEqual(js('JSON.stringify(paths)'),old)
                        fits()
                        click('#fault')
                        fits()
                        if i==0:
                            self.assertTrue(js("$('#left').innerText.includes('400') && $('#right').innerText.includes('ToolCancelled')"))
                            shot('tm-1440-overview.png' if width==1440 else 'tm-960-narrow.png')
                        if i==4:
                            self.assertEqual(js('order.length'),120)
                            js("order.selectedIndex=db.scenes[4].orders.findIndex(o=>o.order.join('')==='14253');order.onchange()")
                            self.assertTrue(js("$('#left').innerText.includes('InputHashMismatch') && $('#right').innerText.includes('FIFO')"))
                            if width==1440:
                                shot('tm-1440-replay-fault.png')
                            for k in range(120):
                                self.assertTrue(js(f"order.selectedIndex={k};order.onchange();paths[1].at(-1).checks.every(Boolean)"))
                    click('#markers button:first-child')
                    js("$('#speed').value='2';document.activeElement.blur()")
                    click('#play')
                    time.sleep(.65)
                    self.assertGreater(js('pos'),0)
                    click('#play')
                    self.assertTrue(js('timer===null'))
                    click('#reset')
                    key('ArrowRight')
                    self.assertEqual(js('pos'),1)
                    key('ArrowLeft')
                    self.assertEqual(js('pos'),0)
                    key('Space')
                    self.assertTrue(js('timer!==null'))
                    key('Space')
                    js("$('#speed').focus()")
                    key('ArrowRight')
                    self.assertEqual(js('pos'),0)
                    click('#sample')
                    self.assertTrue(js('lab===-1 && paths[0].length===db.sample.length'))
                    fits()
                    root = send('DOM.getDocument')['root']['nodeId']
                    node = send('DOM.querySelector',nodeId=root,selector='#file')['nodeId']
                    for name,content,condition in [
                        ('bad.json','[{}]',"!$('#alert').hidden"),
                        ('valid.jsonl',(ROOT/'examples/sample_narrativeos_trace.jsonl').read_text(encoding='utf8'),"localName.endsWith('valid.jsonl')"),
                        ('valid.json',js("JSON.stringify([{...db.sample[0],title:'<img onerror=alert(1)>'}])"),"$('#event').textContent.startsWith('<img') && !document.querySelector('img')")]:
                        p = Path(folder)/name
                        p.write_text(content,encoding='utf8')
                        send('DOM.setFileInputFiles',nodeId=node,files=[str(p)])
                        for _ in range(50):
                            if js(condition):
                                break
                            time.sleep(.02)
                        self.assertTrue(js(condition))
                        fits()
                    js("choose(-1,parse(JSON.stringify(Array.from({length:2000},(_,i)=>({...db.sample[0],step:i+1,fault_injected:'test'})))),'长日志');jump(1999)")
                    self.assertEqual(js("$('#markers').childElementCount"),2000)
                    self.assertEqual(js("$('#markers [aria-current=true]').title.split(' ')[0]"),'2000')
                    fits()
                for e in client.events:
                    kind,p = e['method'],e['params']
                    if kind=='Runtime.exceptionThrown':
                        issues.append(p)
                    if kind=='Log.entryAdded':
                        self.assertNotEqual(p['entry']['level'],'error',p)
                    if kind=='Network.requestWillBeSent':
                        u = p['request']['url']
                        if u not in (page.as_uri(),'data:,'):
                            issues.append(u)
                self.assertFalse(issues)
                print('BROWSER '+json.dumps(dict(viewports=sorted(viewports),browser_issues=len(issues))))
            finally:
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


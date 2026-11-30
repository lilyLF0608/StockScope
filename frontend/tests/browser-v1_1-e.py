"""Real Chrome CDP acceptance checks. Uses an already installed websocket-client.

Start a headless Chrome listening on 127.0.0.1:9222 and both project services.
Run from frontend: python tests/browser-phase2.py
No package installation or browser downloading is performed.
"""

import base64
import argparse
import json
import time
import sys
import urllib.request
from pathlib import Path

import websocket

sys.stdout.reconfigure(encoding='utf-8')


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--artifacts', type=Path, default=Path(__file__).resolve().parent / 'artifacts/phase1_1/E')
parser.add_argument('--report', default='responsive-v1_1-e.json')
options = parser.parse_args()
ARTIFACTS = options.artifacts.resolve()
ARTIFACTS.mkdir(parents=True, exist_ok=True)
page = next(tab for tab in json.load(urllib.request.urlopen("http://127.0.0.1:9222/json")) if tab["type"] == "page")
ws = websocket.create_connection(page["webSocketDebuggerUrl"], suppress_origin=True, timeout=15)
events = []
sequence = 0
checks = []


def command(method, params=None):
    global sequence
    sequence += 1
    ident = sequence
    ws.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
    while True:
        message = json.loads(ws.recv())
        if message.get("id") == ident:
            if "error" in message:
                raise RuntimeError(message["error"])
            return message.get("result", {})
        events.append(message)


def evaluate(expression):
    result = command("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
    if "exceptionDetails" in result:
        raise RuntimeError(result["exceptionDetails"])
    return result.get("result", {}).get("value")


def wait(expression, timeout=12):
    started = time.monotonic()
    while time.monotonic() - started < timeout:
        value = evaluate('Boolean(' + expression + ')')
        if value:
            return value
        time.sleep(0.12)
    raise AssertionError("Timed out: " + expression + "\n" + str(evaluate("document.body.innerText"))[:1800])


def click(selector):
    evaluate(f"document.querySelector({json.dumps(selector)}).scrollIntoView({{block:'nearest'}})")
    evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))")
    box = evaluate(f"document.querySelector({json.dumps(selector)}).getBoundingClientRect().toJSON()")
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    command('Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})
    command('Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
    command('Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})


def key(name):
    params = {"type": "keyDown", "key": name, "code": name, "windowsVirtualKeyCode": {"Enter": 13, "Escape": 27, "ArrowDown": 40, "ArrowUp": 38}.get(name, 0)}
    if name == "Enter":
        params.update({"text": "\r", "unmodifiedText": "\r"})
    command("Input.dispatchKeyEvent", params)
    command("Input.dispatchKeyEvent", {"type": "keyUp", "key": name, "code": name})


def search(text):
    click('input[role="combobox"]')
    command("Input.dispatchKeyEvent", {"type": "keyDown", "key": "a", "code": "KeyA", "modifiers": 2, "windowsVirtualKeyCode": 65})
    command("Input.dispatchKeyEvent", {"type": "keyUp", "key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65})
    command("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8})
    command("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace"})
    command("Input.insertText", {"text": text})
    wait("document.querySelector('input[role=combobox]').value === " + json.dumps(text))


def selected(symbol):
    return wait("document.querySelector('.quote-hero')?.dataset.symbol === " + json.dumps(symbol))


def screenshot(name):
    result = command("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
    (ARTIFACTS / name).write_bytes(base64.b64decode(result["data"]))


def viewport(width, height):
    command("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})
    evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))")


def check(name, detail=None):
    checks.append({"name": name, "status": "PASS", "detail": detail})
    print("PASS " + name, flush=True)


try:
    command('Page.enable')
    command('Runtime.enable')
    command('Network.enable')
    command('Log.enable')
    for width,height in [(360,1400),(390,1500),(768,1150),(1024,1250),(1440,1300),(1920,1400)]:
        viewport(width,height)
        command('Page.navigate',{'url':'http://127.0.0.1:5173/'})
        wait("document.querySelectorAll('.watchlist-price small').length===7")
        wait("document.querySelector('.chart-canvas canvas')!==null")
        evaluate('window.scrollTo(0,0)')
        time.sleep(.25)
        geometry=evaluate("""(()=>{
          const R=s=>document.querySelector(s).getBoundingClientRect().toJSON();
          const buttons=Array.from(document.querySelectorAll('.periods button,.chart-types button,.watchlist button,.color-toggle,.search-submit'));
          const metrics=Array.from(document.querySelectorAll('.metrics-grid > div')).map(e=>({scroll:e.scrollWidth,client:e.clientWidth}));
          const canvas=R('.chart-canvas'),toolbar=R('.chart-toolbar'),search=R('.stock-search'),hero=R('.quote-hero'),list=R('.watchlist');
          return {viewport:innerWidth,documentWidth:document.documentElement.scrollWidth,
            contentWidth:R('.main-content').width,heroWidth:hero.width,searchWidth:search.width,
            canvasWidth:canvas.width,canvasHeight:canvas.height,toolbarWidth:toolbar.width,
            toolbarScroll:document.querySelector('.chart-toolbar').scrollWidth,
            metricColumns:getComputedStyle(document.querySelector('.metrics-grid')).gridTemplateColumns,
            metricOverflow:metrics.some(m=>m.scroll>m.client+1),
            minimumControlHeight:Math.min(...buttons.map(e=>e.getBoundingClientRect().height)),
            colors:{blue:getComputedStyle(document.documentElement).getPropertyValue('--blue').trim(),up:getComputedStyle(document.querySelector('.quote-change')).color},
            tokens:{radius:getComputedStyle(document.querySelector('.quote-hero')).borderRadius,border:getComputedStyle(document.querySelector('.quote-hero')).borderColor}};
        })()""")
        assert geometry['documentWidth']<=width,geometry
        assert geometry['heroWidth']>300 and geometry['canvasWidth']>300,geometry
        assert geometry['canvasHeight']==(310 if width<=560 else 420),geometry
        assert geometry['toolbarScroll']<=geometry['toolbarWidth'],geometry
        assert not geometry['metricOverflow'],geometry
        assert geometry['minimumControlHeight']>=24,geometry
        if width<=780:assert evaluate("document.querySelector('.watchlist').scrollWidth>document.querySelector('.watchlist').clientWidth") is True,geometry
        screenshot(f'viewport-{width}.png')
        search('平安')
        wait("document.querySelectorAll('[role=option]').length===2")
        panel=evaluate("document.querySelector('.search-dropdown').getBoundingClientRect().toJSON()")
        assert panel['left']>=0 and panel['right']<=width,panel
        assert evaluate("(()=>{const r=document.querySelector('[role=option]').getBoundingClientRect();return !!document.elementFromPoint(r.x+Math.min(20,r.width/2),r.y+Math.min(12,r.height/2))?.closest('[role=option]')})()")
        screenshot(f'search-{width}.png')
        key('Escape')
        check(f'responsive_visual_{width}',geometry)
    exceptions=[e for e in events if e.get('method')=='Runtime.exceptionThrown']
    assert not exceptions,exceptions
    check('no_uncaught_exceptions_all_six_viewports')
    report={'status':'PASS','checks':checks}
    (ARTIFACTS/options.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','checks':len(checks)}))
except Exception as error:
    screenshot('responsive-failure.png')
    (ARTIFACTS/options.report).write_text(json.dumps({'status':'FAIL','checks':checks,'error':str(error)},ensure_ascii=False,indent=2),encoding='utf-8')
    raise
finally:
    ws.close()

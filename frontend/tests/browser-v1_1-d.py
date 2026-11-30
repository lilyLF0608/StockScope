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
parser.add_argument('--artifacts', type=Path, default=Path(__file__).resolve().parent / 'artifacts/phase1_1/D')
parser.add_argument('--report', default='interactions-v1_1-d.json')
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
    viewport(1440,1300)
    command('Network.emulateNetworkConditions', {'offline':False,'latency':500,'downloadThroughput':-1,'uploadThroughput':-1})
    command('Page.navigate', {'url':'http://127.0.0.1:5173/'})
    wait("document.querySelector('.hero-placeholder[aria-busy=true]') && document.querySelector('.watchlist-price.skeleton')")
    screenshot('first-load.png')
    command('Network.emulateNetworkConditions', {'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':-1})
    selected('SZ399001')
    wait("document.querySelectorAll('.watchlist-price small').length===7")
    check('initial_loading_and_watchlist_skeletons')

    search('')
    wait("document.querySelector('.search-dropdown')?.dataset.state==='idle'")
    assert evaluate("document.activeElement.matches('input[role=combobox]') && getComputedStyle(document.querySelector('.search-form')).boxShadow!=='none'")
    search('平安')
    wait("document.querySelector('.search-dropdown')?.dataset.state==='loading'")
    wait("document.querySelectorAll('[role=option]').length===2")
    assert evaluate("Array.from(document.querySelectorAll('.search-result-name')).every(e=>e.querySelector('small'))")
    assert evaluate("Array.from(document.querySelectorAll('.search-result-code')).map(e=>e.textContent)") == ['601318','000001']
    key('ArrowDown')
    active=evaluate("document.querySelector('input[role=combobox]').getAttribute('aria-activedescendant')")
    assert evaluate('document.getElementById('+json.dumps(active)+').getAttribute("aria-selected")')=='true'
    key('Enter')
    selected('000001')
    check('search_focus_loading_name_code_and_keyboard')

    search('查无此股')
    wait("document.querySelector('.search-dropdown')?.dataset.state==='empty'")
    assert '没有找到' in evaluate("document.querySelector('.search-status').textContent")
    search('INVALID')
    wait("document.querySelector('.search-status')?.textContent.includes('代码无效')")
    key('Escape')
    assert evaluate("document.querySelector('.search-dropdown')===null")
    check('empty_invalid_search_and_escape')

    command('Network.setBlockedURLs',{'urls':['*api/v1/stocks/search*']})
    search('600519')
    wait("document.querySelector('.search-dropdown')?.dataset.state==='error'")
    screenshot('search-error.png')
    command('Network.setBlockedURLs',{'urls':[]})
    click('.search-retry')
    wait("document.querySelector('[role=option]')?.textContent.includes('贵州茅台')")
    key('Escape')
    check('search_request_failure_and_retry')

    evaluate("window.__realFetch=window.fetch;window.fetch=async(...args)=>{if(String(args[0]).includes('q=600519'))await new Promise(r=>setTimeout(r,800));return window.__realFetch(...args)}")
    search('600519')
    time.sleep(.35)
    search('宁德时代')
    wait("document.querySelector('.search-result-name')?.textContent.includes('宁德时代')")
    time.sleep(.9)
    assert evaluate("document.querySelectorAll('[role=option]').length===1 && document.querySelector('.search-result-code').textContent==='300750'")
    key('Enter')
    selected('300750')
    evaluate('window.fetch=window.__realFetch')
    check('latest_search_wins_after_delayed_old_request')

    command('Network.setBlockedURLs',{'urls':['*api/v1/stocks/600519/quote*']})
    command('Page.navigate',{'url':'http://127.0.0.1:5173/'})
    selected('SZ399001')
    wait("document.querySelector('.watchlist-retry')!==null")
    unavailable=evaluate("document.querySelector('.watchlist [data-symbol=\"600519\"]').textContent")
    assert '暂不可用' in unavailable and '加载中' not in unavailable,unavailable
    assert evaluate("document.querySelectorAll('.watchlist-price small').length") == 6
    screenshot('watchlist-error.png')
    command('Network.setBlockedURLs',{'urls':[]})
    click('.watchlist-retry')
    wait("document.querySelectorAll('.watchlist-price small').length===7 && document.querySelector('.watchlist-retry')===null")
    check('watchlist_partial_failure_is_not_fake_price_and_recovers')

    for code,name in [('SZ399001','深证成指'),('SH000001','上证指数'),('600519','贵州茅台'),('300750','宁德时代'),('601318','中国平安'),('000333','美的集团'),('000001','平安银行')]:
        click(f'[aria-label="切换{name}"]')
        selected(code)
        wait("document.querySelectorAll('.watchlist-price small').length===7")
        values=evaluate("""(async()=>{
          const symbol=document.querySelector('.quote-hero').dataset.symbol;
          const q=await(await fetch('http://127.0.0.1:8000/api/v1/stocks/'+symbol+'/quote')).json();
          const b=document.querySelector('.watchlist [aria-pressed=true]');
          return {symbol:b.dataset.symbol,price:b.querySelector('.watchlist-price').childNodes[0].textContent.trim(),
            expected:q.price.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2}),
            status:b.querySelector('.watchlist-status').textContent,mock:q.is_mock};
        })()""")
        assert values['symbol']==code and values['price']==values['expected'] and values['status']=='当前' and values['mock'],values
    check('all_seven_watchlist_cards_match_backend_and_selected_state')

    viewport(390,1500)
    evaluate("document.querySelector('[data-symbol=\"SZ399001\"]').focus()")
    key('Tab')
    assert evaluate("document.activeElement.matches('.watchlist button')")
    assert evaluate("getComputedStyle(document.activeElement).outlineStyle")=='solid'
    click('[aria-label="切换平安银行"]')
    selected('000001')
    time.sleep(.5)
    bounds=evaluate("(()=>{const l=document.querySelector('.watchlist'),r=l.getBoundingClientRect(),s=l.querySelector('[aria-pressed=true]').getBoundingClientRect();return {scroll:l.scrollLeft,left:s.left,right:s.right,listLeft:r.left,listRight:r.right}})()")
    assert bounds['scroll']>0 and bounds['left']>=bounds['listLeft']-1 and bounds['right']<=bounds['listRight']+1,bounds
    check('mobile_watchlist_keyboard_focus_and_selected_scroll',bounds)

    evaluate("window.__realFetch=window.fetch;window.fetch=async(...args)=>{if(String(args[0]).includes('/600519/'))await new Promise(r=>setTimeout(r,850));return window.__realFetch(...args)}")
    evaluate("document.querySelector('[aria-label=切换贵州茅台]').click();document.querySelector('.periods button:last-child').click();document.querySelector('.chart-types button:last-child').click();document.querySelector('[aria-label=切换涨跌配色]').click()")
    wait("document.querySelector('.hero-placeholder')!==null")
    evaluate("document.querySelector('[aria-label=切换美的集团]').click();document.querySelectorAll('.periods button')[1].click()")
    selected('000333')
    wait("document.querySelector('.stock-chart').dataset.range==='5D' && document.querySelector('.stock-chart').dataset.points==='5'")
    time.sleep(1)
    assert evaluate("document.querySelector('.quote-hero').dataset.symbol===document.querySelector('.metrics-section').dataset.symbol && document.querySelector('.watchlist [aria-pressed=true]').dataset.symbol==='000333'")
    assert evaluate("document.querySelector('.chart-types button:last-child').getAttribute('aria-pressed')==='true'")
    evaluate('window.fetch=window.__realFetch')
    search('600000')
    wait("document.querySelector('[role=option]')?.textContent.includes('模拟标的')")
    key('Enter')
    selected('600000')
    assert evaluate("document.querySelectorAll('.watchlist [aria-pressed=true]').length") == 0
    check('mixed_stock_range_type_color_search_race_and_unknown_symbol')

    # Block only history for one symbol to test API failure/retry UI.
    command('Network.setBlockedURLs',{'urls':['*api/v1/stocks/601318/history*']})
    evaluate("document.querySelector('.periods button:first-child').click();document.querySelector('[aria-label=切换中国平安]').click()")
    wait("document.querySelector('.error-panel[role=alert]')!==null")
    screenshot('history-api-error.png')
    command('Network.setBlockedURLs',{'urls':[]})
    click('.error-panel .primary-button')
    selected('601318')
    wait("document.querySelector('.error-panel')===null && document.querySelector('.stock-chart').dataset.points==='48'")
    check('history_api_failure_style_retry_and_recovery')

    command('Emulation.setEmulatedMedia',{'features':[{'name':'prefers-reduced-motion','value':'reduce'}]})
    search('600519')
    wait("document.querySelector('.search-dropdown')!==null")
    reduced=evaluate("({hero:getComputedStyle(document.querySelector('.quote-hero')).animationName,popover:getComputedStyle(document.querySelector('.search-dropdown')).animationName,transition:getComputedStyle(document.querySelector('.search-form')).transitionDuration})")
    assert reduced=={'hero':'none','popover':'none','transition':'0s'},reduced
    key('Escape')
    command('Emulation.setEmulatedMedia',{'features':[]})
    check('reduced_motion_disables_transitions_and_entry_animation',reduced)

    # Fresh default state for final evidence.
    command('Page.navigate',{'url':'http://127.0.0.1:5173/'})
    selected('SZ399001')
    wait("document.querySelectorAll('.watchlist-price small').length===7")
    for width,height in [(1440,1300),(1024,1250),(390,1500)]:
        viewport(width,height)
        command('Page.navigate',{'url':'http://127.0.0.1:5173/'})
        selected('SZ399001')
        wait("document.querySelectorAll('.watchlist-price small').length===7")
        evaluate('window.scrollTo(0,0)')
        time.sleep(.3)
        assert evaluate('document.documentElement.scrollWidth')<=width
        screenshot(f'final-{width}.png')
        search('平安')
        wait("document.querySelectorAll('[role=option]').length===2")
        bounds=evaluate("document.querySelector('.search-dropdown').getBoundingClientRect().toJSON()")
        assert bounds['left']>=0 and bounds['right']<=width,bounds
        assert evaluate("(()=>{const r=document.querySelector('[role=option]').getBoundingClientRect();return !!document.elementFromPoint(r.x+20,r.y+10)?.closest('[role=option]')})()")
        screenshot(f'search-{width}.png')
        key('Escape')
        check(f'layout_and_search_dropdown_{width}')
    exceptions=[e for e in events if e.get('method')=='Runtime.exceptionThrown']
    assert not exceptions,exceptions
    check('no_uncaught_browser_exception')
    report={'status':'PASS','checks':checks}
    (ARTIFACTS/options.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'PASS','checks':len(checks)}))
except Exception as error:
    screenshot('d-failure.png')
    (ARTIFACTS/options.report).write_text(json.dumps({'status':'FAIL','checks':checks,'error':str(error)},ensure_ascii=False,indent=2),encoding='utf-8')
    raise
finally:
    command('Network.setBlockedURLs',{'urls':[]})
    command('Network.emulateNetworkConditions',{'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':-1})
    command('Emulation.setEmulatedMedia',{'features':[]})
    evaluate('if(window.__realFetch)window.fetch=window.__realFetch')
    ws.close()

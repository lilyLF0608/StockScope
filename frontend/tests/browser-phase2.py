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
parser.add_argument('--artifacts', type=Path, default=Path(__file__).resolve().parent / 'artifacts')
parser.add_argument('--report', default='browser-phase2.json')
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
        value = evaluate(expression)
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
    command("Page.enable")
    command("Runtime.enable")
    command("Network.enable")
    command("Log.enable")
    viewport(1440, 1300)
    command("Network.emulateNetworkConditions", {"offline": False, "latency": 400, "downloadThroughput": -1, "uploadThroughput": -1})
    command("Page.navigate", {"url": "http://127.0.0.1:5173/"})
    wait("document.querySelector('.hero-placeholder') !== null && document.querySelector('.spinner') !== null")
    selected("SZ399001")
    command("Network.emulateNetworkConditions", {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": -1})
    check("first_load_placeholders")
    wait("document.querySelectorAll('.chart-canvas canvas').length >= 4")
    assert evaluate("document.querySelector('.price-unit').textContent") == "点"
    assert evaluate("Array.from(document.querySelectorAll('.metrics-grid dd')).slice(-2).map(e=>e.textContent)") == ["—", "—"]
    check("default_index_and_inapplicable_metrics")

    for width, height in [(1440, 1300), (1024, 1250), (390, 1500)]:
        viewport(width, height)
        time.sleep(0.35)
        dimensions = evaluate("({width:innerWidth,scroll:document.documentElement.scrollWidth,chart:document.querySelector('.chart-canvas').getBoundingClientRect().toJSON(),metrics:getComputedStyle(document.querySelector('.metrics-grid')).gridTemplateColumns})")
        assert dimensions["scroll"] <= width, dimensions
        assert dimensions["chart"]["width"] > 200
        assert dimensions["chart"]["height"] == (310 if width < 560 else 420)
        screenshot(f"viewport-{width}.png")
        check(f"responsive_{width}", dimensions)
    viewport(1440, 1300)

    search("600519")
    wait("document.querySelector('.search-status')?.textContent.includes('正在搜索')")
    check("search_loading")
    wait("document.querySelector('[role=option]')?.textContent.includes('贵州茅台')")
    key("Enter")
    selected("600519")
    assert evaluate("document.querySelector('.price-unit').textContent") == "CNY / 元"
    check("code_search_enter")

    search("平安")
    wait("document.querySelectorAll('[role=option]').length === 2")
    key("ArrowDown")
    assert evaluate("document.querySelector('[role=option][aria-selected=true]').textContent.includes('平安银行')")
    key("ArrowUp")
    assert evaluate("document.querySelector('[role=option][aria-selected=true]').textContent.includes('中国平安')")
    key("ArrowDown")
    key("Enter")
    selected("000001")
    click('[aria-label="切换上证指数"]')
    selected("SH000001")
    check("chinese_search_keyboard_and_bank_index_distinction")

    search("600000")
    wait("document.querySelector('[role=option]')?.textContent.includes('模拟标的')")
    click('[role="option"] button')
    selected("600000")
    check("unknown_legal_symbol_click_suggestion")

    search("INVALID")
    wait("document.querySelector('.search-status')?.textContent.includes('代码无效')")
    key("Escape")
    assert evaluate("document.querySelector('.search-dropdown') === null")
    search("没有这只股票")
    wait("document.querySelector('.search-status')?.textContent.includes('没有找到')")
    key("Escape")
    check("invalid_empty_search_and_escape")

    search("宁德时代")
    wait("document.querySelector('[role=option]')?.textContent.includes('宁德时代')")
    click('[role="option"] button')
    selected("300750")
    check("chinese_exact_name_search")

    for label, count in [("分时", 48), ("5日", 5), ("1月", 20), ("1年", 240)]:
        evaluate(f"Array.from(document.querySelectorAll('.periods button')).find(e=>e.textContent==={json.dumps(label)}).click()")
        selected("300750")
        wait("document.querySelector('.stock-chart').getAttribute('aria-busy')==='false'")
        wait("document.querySelector('.chart-legend .legend-time').textContent !== '—'")
        wait(f"document.querySelector('.stock-chart').dataset.points === '{count}'")
        check("period_" + label, {"expected_points": count})

    click('.chart-types button:last-child')
    assert evaluate("document.querySelector('.chart-types button:last-child').getAttribute('aria-pressed')") == "true"
    screenshot("candles-desktop.png")
    before = evaluate("document.querySelector('.chart-legend').textContent")
    box = evaluate("document.querySelector('.chart-canvas').getBoundingClientRect().toJSON()")
    command("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": box["x"] + box["width"] * 0.4, "y": box["y"] + 100})
    wait("document.querySelector('.chart-legend').textContent !== " + json.dumps(before))
    legend = evaluate("document.querySelector('.chart-legend').textContent")
    for label in ("开", "高", "低", "收", "量"):
        assert label in legend
    assert '股' in legend
    evaluate("window.__plotBefore=document.querySelector('.chart-canvas canvas').toDataURL()")
    command("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": box["x"] + 300, "y": box["y"] + 100, "deltaX": 0, "deltaY": -120})
    wait("document.querySelector('.chart-canvas canvas').toDataURL() !== window.__plotBefore")
    evaluate("window.__plotBefore=document.querySelector('.chart-canvas canvas').toDataURL()")
    command("Input.dispatchMouseEvent", {"type": "mousePressed", "x": box["x"] + 300, "y": box["y"] + 100, "button": "left", "clickCount": 1})
    for offset in (320, 340, 360, 380, 400):
        command("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": box["x"] + offset, "y": box["y"] + 100, "button": "left", "buttons": 1})
        time.sleep(0.04)
    command("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": box["x"] + 400, "y": box["y"] + 100, "button": "left", "clickCount": 1})
    wait("document.querySelector('.chart-canvas canvas').toDataURL() !== window.__plotBefore")
    check("candles_crosshair_ohlcv_zoom_drag", legend)

    evaluate("window.__chartCanvases=Array.from(document.querySelectorAll('.chart-canvas canvas'))")
    request_count = len([event for event in events if event.get('method') == 'Network.requestWillBeSent' and '/api/v1/' in event['params']['request']['url']])
    price_before = evaluate("document.querySelector('.hero-price').textContent")
    color_before = evaluate("getComputedStyle(document.querySelector('.quote-change')).color")
    click('[aria-label="切换涨跌配色"]')
    wait("getComputedStyle(document.querySelector('.quote-change')).color !== " + json.dumps(color_before))
    assert evaluate("document.querySelector('.hero-price').textContent") == price_before
    assert evaluate("window.__chartCanvases.every((e,i)=>e===document.querySelectorAll('.chart-canvas canvas')[i])")
    new_request_count = len([event for event in events if event.get('method') == 'Network.requestWillBeSent' and '/api/v1/' in event['params']['request']['url']])
    assert request_count == new_request_count
    click('.chart-types button:first-child')
    assert evaluate("document.querySelector('.chart-types button:first-child').getAttribute('aria-pressed')") == "true"
    check("color_and_type_toggle_keep_data_and_chart_instance")

    assert evaluate("document.querySelectorAll('.metrics-grid dd').length") == 8
    assert not any(value in evaluate("document.querySelector('.metrics-grid').textContent") for value in ['undefined', 'NaN', 'null'])
    check("eight_formatted_metrics")

    # Controlled latency injection still delegates every successful response to real fetch.
    evaluate("window.__realFetch=window.fetch;window.fetch=async (...args)=>{const u=String(args[0]);if(u.includes('/600519/')||u.includes('q=600519'))await new Promise(r=>setTimeout(r,850));return window.__realFetch(...args)}")
    click('[aria-label="切换贵州茅台"]')
    wait("document.querySelector('.hero-placeholder') !== null")
    assert evaluate("document.querySelector('.quote-hero')===null")
    click('[aria-label="切换美的集团"]')
    selected("000333")
    time.sleep(1)
    selected("000333")
    assert evaluate("document.querySelector('[aria-label=切换美的集团]').getAttribute('aria-pressed')") == "true"
    search("600519")
    time.sleep(0.35)
    search("000001")
    wait("document.querySelector('[role=option]')?.textContent.includes('平安银行')")
    time.sleep(1)
    assert evaluate("!document.querySelector('[role=listbox]').textContent.includes('贵州茅台')")
    key("Escape")
    evaluate("window.fetch=window.__realFetch")
    check("loading_and_quote_search_race_protection")

    command("Network.setBlockedURLs", {"urls": ["*api/v1/stocks/601318/*"]})
    click('[aria-label="切换中国平安"]')
    wait("document.querySelector('.error-panel[role=alert]') !== null")
    assert evaluate("document.querySelector('.quote-hero')===null")
    screenshot("api-error.png")
    command("Network.setBlockedURLs", {"urls": []})
    click('.error-panel .primary-button')
    selected("601318")
    check("api_failure_retry_recovery")

    command("Network.setBlockedURLs", {"urls": ["*api/v1/stocks/search*"]})
    search("600519")
    wait("document.querySelector('.search-status')?.textContent.includes('连接失败')")
    command("Network.setBlockedURLs", {"urls": []})
    click('.search-retry')
    wait("document.querySelector('[role=option]')?.textContent.includes('贵州茅台')")
    key("Escape")
    check("search_failure_retry_recovery")

    # Empty-history response injection only in this test, never in product code.
    evaluate("window.fetch=async (...args)=>{const r=await window.__realFetch(...args);if(String(args[0]).includes('/history')){const j=await r.json();return new Response(JSON.stringify({...j,points:[]}),{status:200,headers:{'Content-Type':'application/json'}})}return r}")
    click('[aria-label="切换深证成指"]')
    selected("SZ399001")
    wait("document.querySelector('.chart-overlay')?.textContent.includes('暂无可展示')")
    evaluate("window.fetch=window.__realFetch")
    click('.chart-overlay button')
    selected("SZ399001")
    wait("document.querySelector('.chart-overlay')===null")
    check("empty_chart_recovery")

    viewport(390, 1500)
    search("贵州茅台")
    wait("document.querySelector('[role=option]')?.textContent.includes('贵州茅台')")
    bounds = evaluate("document.querySelector('.search-dropdown').getBoundingClientRect().toJSON()")
    assert bounds['x'] >= 0 and bounds['right'] <= 390
    assert evaluate("(()=>{const r=document.querySelector('[role=option]').getBoundingClientRect();return !!document.elementFromPoint(r.x+20,r.y+10)?.closest('[role=option]')})()")
    screenshot("mobile-search.png")
    key("Escape")
    check("mobile_suggestions_visible", bounds)

    # Verify all presets and displayed numbers against real backend responses on mobile.
    for symbol, name in [('SZ399001', '深证成指'), ('SH000001', '上证指数'),
                         ('600519', '贵州茅台'), ('300750', '宁德时代'),
                         ('601318', '中国平安'), ('000333', '美的集团'), ('000001', '平安银行')]:
        click(f'[aria-label="切换{name}"]')
        selected(symbol)
        result = evaluate("""(async () => {
          const symbol = document.querySelector('.quote-hero').dataset.symbol;
          const q = await (await fetch('http://127.0.0.1:8000/api/v1/stocks/'+symbol+'/quote')).json();
          const price = v => v.toLocaleString('zh-CN', {minimumFractionDigits:2,maximumFractionDigits:2});
          const compact = (v,u) => Math.abs(v)>=1e8 ? (v/1e8).toFixed(2)+'亿'+u : Math.abs(v)>=1e4 ? (v/1e4).toFixed(2)+'万'+u : v.toLocaleString('zh-CN',{maximumFractionDigits:2})+u;
          const expected = [price(q.open),price(q.prev_close),price(q.high),price(q.low),compact(q.volume,'股'),compact(q.turnover,'元'),q.market==='INDEX'?'—':price(q.pe),q.market==='INDEX'?'—':compact(q.market_cap,'元')];
          return {price:document.querySelector('.hero-price').textContent,expectedPrice:price(q.price),
            metrics:Array.from(document.querySelectorAll('.metrics-grid dd')).map(e=>e.textContent),expected,
            mock:document.querySelector('.mock-badge').textContent,
            selected:document.querySelector('.watchlist [aria-pressed=true]')?.textContent};
        })()""")
        assert result['price'] == result['expectedPrice'], result
        assert result['metrics'] == result['expected'], result
        assert '模拟数据' in result['mock'] and symbol in result['selected'], result
    check("all_presets_mobile_switch_and_api_metric_values")

    errors = [event['params'] for event in events if event.get('method') == 'Runtime.exceptionThrown']
    console_errors = [event['params'] for event in events if event.get('method') == 'Runtime.consoleAPICalled' and event['params'].get('type') == 'error']
    browser_log_errors = [event['params']['entry'] for event in events if event.get('method') == 'Log.entryAdded' and event['params']['entry'].get('level') == 'error']
    unexpected_log_errors = [entry for entry in browser_log_errors if '/601318/' not in entry.get('url', '') and '/stocks/search' not in entry.get('url', '')]
    assert not errors, errors
    assert not console_errors, console_errors
    assert not unexpected_log_errors, unexpected_log_errors
    responses = [event['params']['response'] for event in events if event.get('method') == 'Network.responseReceived']
    api_responses = [{'url': response['url'], 'status': response['status']} for response in responses if '/api/v1/' in response['url']]
    requests = {event['params']['requestId']: event['params']['request']['url'] for event in events if event.get('method') == 'Network.requestWillBeSent'}
    failed_requests = [event['params'] for event in events if event.get('method') == 'Network.loadingFailed']
    unexpected_failures = [entry for entry in failed_requests if not entry.get('canceled') and not (
        entry.get('blockedReason') == 'inspector' and any(part in requests.get(entry['requestId'], '') for part in ('/601318/', '/stocks/search')))]
    assert not unexpected_failures, unexpected_failures
    assert any('/SZ399001/quote' in response['url'] for response in api_responses)
    assert all(response['status'] == 200 for response in api_responses), api_responses
    check("console_and_network", {"uncaught_exceptions": len(errors), "console_errors": len(console_errors), "unexpected_browser_log_errors": len(unexpected_log_errors), "unexpected_network_failures": len(unexpected_failures), "successful_api_responses": len(api_responses), "intentional_failures": "601318 quote/history and search blocked during recovery tests", "expected_network_error_logs": len(browser_log_errors)})
    report = {"status": "PASS", "browser": "local headless Chrome via CDP", "checks": checks, "api_responses": api_responses}
    (ARTIFACTS / options.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'PASS', 'checks': len(checks), 'artifacts': str(ARTIFACTS)}, ensure_ascii=False))
except Exception as error:
    try:
        screenshot('failure.png')
    except Exception:
        pass
    (ARTIFACTS / options.report).write_text(json.dumps({'status': 'FAIL', 'checks': checks, 'error': str(error)}, ensure_ascii=False, indent=2), encoding='utf-8')
    raise
finally:
    ws.close()

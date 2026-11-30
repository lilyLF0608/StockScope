"""V1.1-B focused checks using the existing Chrome CDP and websocket-client."""
import base64
import json
import time
import urllib.request
from pathlib import Path

import websocket

artifacts = Path(__file__).parent / 'artifacts/phase1_1/B'
artifacts.mkdir(parents=True, exist_ok=True)
page = next(p for p in json.load(urllib.request.urlopen('http://127.0.0.1:9222/json')) if p['type'] == 'page')
ws = websocket.create_connection(page['webSocketDebuggerUrl'], suppress_origin=True, timeout=15)
sequence = 0


def command(method, params=None):
    global sequence
    sequence += 1
    ws.send(json.dumps({'id': sequence, 'method': method, 'params': params or {}}))
    while True:
        message = json.loads(ws.recv())
        if message.get('id') == sequence:
            assert 'error' not in message, message
            return message.get('result', {})


def evaluate(expression):
    result = command('Runtime.evaluate', {'expression': expression, 'returnByValue': True, 'awaitPromise': True})
    assert 'exceptionDetails' not in result, result
    return result.get('result', {}).get('value')


def wait(expression):
    for _ in range(100):
        if evaluate(expression):
            return
        time.sleep(.12)
    raise AssertionError(expression)


checks = []
try:
    command('Page.enable')
    command('Runtime.enable')
    command('Page.navigate', {'url': 'http://127.0.0.1:5173/'})
    wait("document.querySelectorAll('.watchlist-price small').length===7")
    values = evaluate("""(async()=>{
      const rows=[];
      for(const button of document.querySelectorAll('.watchlist button')){
        const symbol=button.querySelector('.watchlist-symbol').textContent;
        const q=await(await fetch('http://127.0.0.1:8000/api/v1/stocks/'+symbol+'/quote')).json();
        const price=q.price.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2});
        const signed=v=>(v>0?'+':'')+v.toLocaleString('zh-CN',{minimumFractionDigits:2,maximumFractionDigits:2});
        rows.push({symbol,name:button.querySelector('.watchlist-name').textContent,expectedName:q.name,
          price:button.querySelector('.watchlist-price').childNodes[0].textContent.trim(),expectedPrice:price,
          change:button.querySelector('.watchlist-change').textContent,expectedChange:signed(q.change)+' / '+signed(q.change_pct)+'%',
          mock:q.is_mock,source:q.data_source});
      }
      return rows;
    })()""")
    for row in values:
        assert row['name'] == row['expectedName'], row
        assert row['price'] == row['expectedPrice'], row
        assert row['change'] == row['expectedChange'], row
        assert row['mock'] and row['source'] == 'mock', row
    checks.append({'name': 'seven_watchlist_quotes_match_HTTP_API', 'status': 'PASS', 'detail': values})
    for width, height in [(1440,1300),(1024,1250),(390,1500)]:
        command('Emulation.setDeviceMetricsOverride', {'width': width, 'height': height, 'deviceScaleFactor': 1, 'mobile': width < 600})
        evaluate('window.scrollTo(0,0)')
        time.sleep(.4)
        dimensions = evaluate("""(()=>{
          const list=document.querySelector('.watchlist');
          const rect=s=>document.querySelector(s).getBoundingClientRect().toJSON();
          return {width:innerWidth,scroll:document.documentElement.scrollWidth,
            hero:rect('.quote-hero'),metrics:rect('.metrics-section'),watchlist:rect('.watchlist-section'),chart:rect('.chart-section'),
            listWidth:list.clientWidth,listScroll:list.scrollWidth,
            metricPadding:getComputedStyle(document.querySelector('.metric-item')).paddingLeft};
        })()""")
        assert dimensions['scroll'] <= width, dimensions
        assert dimensions['hero']['bottom'] <= dimensions['metrics']['top'], dimensions
        assert dimensions['metrics']['bottom'] <= dimensions['watchlist']['top'], dimensions
        assert dimensions['watchlist']['bottom'] <= dimensions['chart']['top'], dimensions
        if width == 390:
            assert dimensions['listScroll'] > dimensions['listWidth'], dimensions
            assert evaluate("(()=>{const e=document.querySelector('.watchlist');e.scrollLeft=e.scrollWidth;return e.scrollLeft>0})()")
            evaluate("document.querySelector('.watchlist').scrollLeft=0")
        result=command('Page.captureScreenshot', {'format':'png','captureBeyondViewport':True})
        (artifacts / f'final-{width}.png').write_bytes(base64.b64decode(result['data']))
        checks.append({'name': f'central_layout_{width}', 'status':'PASS', 'detail':dimensions})
    report={'status':'PASS','checks':checks}
    print(json.dumps({'status':'PASS','checks':len(checks)}))
except Exception as error:
    report={'status':'FAIL','checks':checks,'error':str(error)}
    raise
finally:
    (artifacts/'layout-and-watchlist.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    ws.close()

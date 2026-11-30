"""V1.1-C chart styling and metric checks using the existing Chrome CDP and websocket-client."""
import base64
import json
import time
import urllib.request
from pathlib import Path

import websocket

artifacts = Path(__file__).parent / 'artifacts/phase1_1/C'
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


def screenshot(name):
    result = command('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True})
    (artifacts / name).write_bytes(base64.b64decode(result['data']))


checks = []
try:
    command('Page.enable')
    command('Runtime.enable')
    command('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1300, 'deviceScaleFactor': 1, 'mobile': False})
    command('Page.navigate', {'url': 'http://127.0.0.1:5173/'})
    wait("document.querySelector('.stock-chart')?.dataset.points==='48'")
    # Inspect existing React dev refs without exposing chart internals in product code.
    evaluate("""window.__chartForTest=()=>{
      const node=document.querySelector('.stock-chart');
      let fiber=node[Object.keys(node).find(k=>k.startsWith('__reactFiber$'))];
      while(fiber){
        let hook=fiber.memoizedState;
        while(hook){if(hook.memoizedState?.current?.chart?.timeScale)return hook.memoizedState.current;hook=hook.next;}
        fiber=fiber.return;
      }
      throw Error('Chart ref not found');
    }""")
    style = evaluate("""(()=>{const c=window.__chartForTest();return {
      version:'5.3.0',line:c.area.options().lineColor,top:c.area.options().topColor,bottom:c.area.options().bottomColor,
      marker:c.area.options().crosshairMarkerRadius,priceLine:c.area.options().priceLineVisible,
      background:c.chart.options().layout.background.color,logo:c.chart.options().layout.attributionLogo,
      panes:c.chart.panes().length,minimumSpacing:c.chart.timeScale().options().minBarSpacing};})()""")
    assert style['line'] == '#35B9FF' and style['top'] == '#35B9FF52' and style['bottom'] == '#35B9FF00', style
    assert style['marker'] == 4 and style['priceLine'] and style['logo'] and style['panes'] == 2, style
    checks.append({'name':'brand_area_gradient_marker_and_volume_pane','status':'PASS','detail':style})

    for index in range(8):
        before=evaluate("Array.from(document.querySelectorAll('.metrics-grid dd')).map(e=>e.textContent)")
        evaluate(f"document.querySelectorAll('.metric-select')[{index}].click()")
        wait(f"document.querySelectorAll('.metric-select')[{index}].getAttribute('aria-pressed')==='true'")
        assert evaluate("document.querySelectorAll('.metric-select[aria-pressed=true]').length") == 1
        assert evaluate("Array.from(document.querySelectorAll('.metrics-grid dd')).map(e=>e.textContent)") == before
        assert evaluate("document.querySelector('.metric-description').textContent.length") > 20
    evaluate("document.querySelector('.metrics-entry').click()")
    wait("location.hash==='#market-metrics'")
    checks.append({'name':'eight_metric_selection_and_toolbar_entry','status':'PASS'})
    evaluate("document.querySelector('.metric-select').focus()")
    outline=evaluate("getComputedStyle(document.querySelector('.metric-select')).outlineStyle")
    # Programmatic focus is followed by a real Tab key to check keyboard navigation.
    command('Input.dispatchKeyEvent', {'type':'keyDown','key':'Tab','code':'Tab','windowsVirtualKeyCode':9})
    command('Input.dispatchKeyEvent', {'type':'keyUp','key':'Tab','code':'Tab','windowsVirtualKeyCode':9})
    assert evaluate("document.activeElement.matches('.metric-select')")
    assert evaluate("getComputedStyle(document.activeElement).outlineStyle") == 'solid'
    checks.append({'name':'metric_keyboard_focus','status':'PASS'})

    for label, count in [('分时',48),('5日',5),('1月',20),('1年',240)]:
        evaluate(f"Array.from(document.querySelectorAll('.periods button')).find(e=>e.textContent==={json.dumps(label)}).click()")
        wait(f"document.querySelector('.stock-chart').dataset.points==='{count}' && document.querySelector('.stock-chart').getAttribute('aria-busy')==='false'")
        for chart_type in ['area','candles']:
            evaluate(f"document.querySelector('.chart-types button:{'first' if chart_type=='area' else 'last'}-child').click()")
            time.sleep(.15)
            data=evaluate("""(async()=>{
              const c=window.__chartForTest(),node=document.querySelector('.stock-chart');
              const h=await(await fetch('http://127.0.0.1:8000/api/v1/stocks/SZ399001/history?range='+node.dataset.range)).json();
              return {area:c.area.data().map(p=>p.value),candles:c.candles.data().map(p=>[p.open,p.high,p.low,p.close]),
                volume:c.volume.data().map(p=>p.value),expected:h.points,
                areaVisible:c.area.options().visible,candlesVisible:c.candles.options().visible};
            })()""")
            assert len(data['expected'])==count
            assert data['area']==[p['close'] for p in data['expected']]
            assert data['candles']==[[p['open'],p['high'],p['low'],p['close']] for p in data['expected']]
            assert data['volume']==[p['volume'] for p in data['expected']]
            assert data['areaVisible']==(chart_type=='area') and data['candlesVisible']==(chart_type=='candles')
        checks.append({'name':f'API_ohlcv_both_types_{label}','status':'PASS','points':count})

    evaluate("window.__savedChart=window.__chartForTest().chart;window.__savedData=JSON.stringify(window.__chartForTest().candles.data())")
    for expected_up,expected_down in [('#19D995','#F04B55'),('#F04B55','#19D995')]:
        evaluate("document.querySelector('[aria-label=切换涨跌配色]').click()")
        time.sleep(.15)
        mapping=evaluate("""(()=>{const c=window.__chartForTest();return {
          up:c.candles.options().upColor,down:c.candles.options().downColor,wickUp:c.candles.options().wickUpColor,
          area:c.area.options().lineColor,sameChart:window.__savedChart===c.chart,
          sameData:window.__savedData===JSON.stringify(c.candles.data()),
          volume:c.volume.data().map((v,i)=>({color:v.color,delta:c.candles.data()[i].close-c.candles.data()[i].open}))};})()""")
        assert mapping['up']==mapping['wickUp']==expected_up and mapping['down']==expected_down, mapping
        assert mapping['area']=='#35B9FF' and mapping['sameChart'] and mapping['sameData'], mapping
        for bar in mapping['volume']:
            expected=expected_up if bar['delta']>0 else expected_down if bar['delta']<0 else '#91A0B5'
            assert bar['color']==expected+'A6', bar
    checks.append({'name':'both_color_modes_candles_volume_and_stable_blue_area','status':'PASS'})

    for width,height in [(1440,1300),(1024,1250),(390,1500)]:
        command('Emulation.setDeviceMetricsOverride', {'width':width,'height':height,'deviceScaleFactor':1,'mobile':width<600})
        for kind in ['area','candles']:
            evaluate(f"document.querySelector('.chart-types button:{'first' if kind=='area' else 'last'}-child').click()")
            evaluate("document.querySelector('.chart-section').scrollIntoView({block:'center'})")
            time.sleep(.25)
            layout=evaluate("""(()=>{const rect=s=>document.querySelector(s).getBoundingClientRect().toJSON();return {
              width:innerWidth,scroll:document.documentElement.scrollWidth,canvas:rect('.chart-canvas'),toolbar:rect('.chart-toolbar'),
              toolbarScroll:document.querySelector('.chart-toolbar').scrollWidth,
              barSpacing:window.__chartForTest().chart.timeScale().options().barSpacing};})()""")
            assert layout['scroll']<=width and layout['canvas']['width']>200,layout
            assert layout['toolbarScroll']<=layout['toolbar']['width'],layout
            assert layout['canvas']['height']==(310 if width<560 else 420),layout
            screenshot(f'{kind}-{width}.png')
        evaluate("document.querySelector('.chart-types button:first-child').click();document.querySelector('.periods button:first-child').click()")
        wait("document.querySelector('.stock-chart').dataset.range==='1D' && document.querySelector('.stock-chart').getAttribute('aria-busy')==='false'")
        evaluate('window.scrollTo(0,0)')
        time.sleep(.2)
        screenshot(f'final-{width}.png')
        checks.append({'name':f'responsive_chart_both_types_{width}','status':'PASS','detail':layout})
    report={'status':'PASS','checks':checks}
    print(json.dumps({'status':'PASS','checks':len(checks)}))
except Exception as error:
    report={'status':'FAIL','checks':checks,'error':str(error)}
    raise
finally:
    (artifacts/'chart-and-metrics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    ws.close()

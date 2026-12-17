import assert from 'node:assert/strict'
import {setTimeout as delay} from 'node:timers/promises'
const [origin, api, cdp] = process.argv.slice(2)
const page = (await (await fetch(cdp+'/json')).json()).find(x=>x.type==='page')
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((resolve,reject)=>{ws.onopen=resolve;ws.onerror=reject})
let id=0
const pending=new Map(),requests=[],errors=[]
ws.onmessage=event=>{
  const msg=JSON.parse(event.data)
  if(msg.id){pending.get(msg.id)?.(msg);pending.delete(msg.id)}
  if(msg.method==='Network.requestWillBeSent')requests.push(msg.params.request.url)
  if(msg.method==='Runtime.exceptionThrown')errors.push(msg.params.exceptionDetails.text)
  if(msg.method==='Fetch.requestPaused')void call('Fetch.failRequest',{requestId:msg.params.requestId,errorReason:'TimedOut'})
}
async function call(method,params={}){
  const key=++id
  const reply=new Promise(resolve=>pending.set(key,resolve))
  ws.send(JSON.stringify({id:key,method,params}))
  const msg=await reply
  if(msg.error)throw Error(msg.error.message)
  return msg.result
}
async function evaluate(expression){
  const result=await call('Runtime.evaluate',{expression,returnByValue:true})
  assert.equal(result.exceptionDetails,undefined)
  return result.result.value
}
async function wait(expression){
  for(let i=0;i<120;i++){
    const value=await evaluate(expression)
    if(value)return value
    await delay(100)
  }
  throw Error(expression)
}
const get=async path=>{const result=await fetch(api+'/api/v1/market'+path);assert.equal(result.status,200);return result.json()}
try{
  await call('Page.enable')
  await call('Network.enable')
  await call('Runtime.enable')
  await call('Page.addScriptToEvaluateOnNewDocument',{source:'localStorage.setItem("stockscope:selected-symbol","000001")'})
  await call('Page.navigate',{url:origin})
  const environment=await get('/environment')
  assert.equal(environment.status,'partial')
  const cards=await wait('document.querySelectorAll(".environment-index").length === 4 && [...document.querySelectorAll(".environment-index")].map(x=>x.innerText)')
  assert.ok(cards[1].includes('2026-12-10')&&cards[1].includes('10795.10')&&!cards[1].includes('%'))
  assert.ok(cards[3].includes('2026-12-11')&&cards[3].includes('2316.96')&&!cards[3].includes('%'))
  assert.ok(cards[0].includes('-0.65%'))
  assert.ok(await evaluate('document.querySelector(".market-environment [role=status]").innerText.includes("partial") || document.querySelector(".market-environment [role=status]").innerText.includes("\u6682\u4e0d\u5b8c\u6574")'))
  const daily=await get('/000001/events?interval=1d')
  assert.equal(daily.status,'available')
  const markers=await wait('window.__reliabilityMarkers?.length && window.__reliabilityMarkers')
  assert.ok(markers.length>0)
  const byDay=new Set(daily.events.map(e=>e.timestamp.slice(0,10)))
  assert.ok(markers.every(e=>byDay.has(e.time)))
  assert.ok(markers.every(e=>e.time!=='2026-08-13'))
  await evaluate('document.querySelectorAll(".periods button")[1].click()')
  await wait('!!document.querySelector(".stock-chart[data-interval=\\"5m\\"] canvas")')
  assert.deepEqual(await evaluate('window.__reliabilityMarkers'),[])
  const minute=await get('/000001/events?interval=5m')
  assert.deepEqual([minute.status,minute.events],['unavailable',[]])
  await call('Fetch.enable',{patterns:['*/api/v1/market/environment','*/api/v1/market/*/events*','*/api/v1/market/*/quote'].map(urlPattern=>({urlPattern}))})
  await call('Page.reload')
  await wait('!!document.querySelector(".market-environment [role=alert]") && !!document.querySelector(".stock-chart canvas")')
  assert.equal(await evaluate('document.querySelectorAll(".environment-index").length'),0)
  assert.deepEqual(await evaluate('window.__reliabilityMarkers'),[])
  assert.ok(requests.every(url=>!/\/stocks\/[^/]+\/quote/.test(url)))
  assert.deepEqual(errors,[])
  console.log(JSON.stringify({fixture:true,indexStatus:environment.status,indexCards:cards,verifiedDailyMarkers:markers.length,minuteStatus:minute.status,minuteMarkers:0,timeoutShowsError:true,timeoutMarkers:0,mockQuoteRequests:0}))
}finally{ws.close()}

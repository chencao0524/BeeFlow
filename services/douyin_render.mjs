// A fresh anonymous context per lookup. No existing tabs or browser storage are read.
import {once} from 'node:events'
import {readFileSync} from 'node:fs'

const key=readFileSync(0,'utf8')
if (!/^[1-9][0-9]{15,19}$/.test(key)) process.exit(2)
const url='https://www.douyin.com/video/'+key
const timer=setTimeout(()=>process.exit(1),12000)
let ws, context, seq=0
const waiting=new Map()
function send(method,params={},sessionId) {
  return new Promise((resolve,reject)=>{
    const id=++seq
    waiting.set(id,{resolve,reject})
    ws.send(JSON.stringify({id,method,params,sessionId}))
  })
}
async function lookup(){
  const res=await fetch('http://127.0.0.1:9222/json/version',{redirect:'error',signal:AbortSignal.timeout(900)})
  const endpoint=(await res.json()).webSocketDebuggerUrl
  if (!/^ws:\/\/127\.0\.0\.1:9222\/devtools\/browser\/[a-f0-9-]+$/.test(endpoint)) throw Error()
  ws=new WebSocket(endpoint)
  ws.addEventListener('message',event=>{
    const msg=JSON.parse(event.data)
    const job=waiting.get(msg.id)
    if (!job) return
    waiting.delete(msg.id)
    if(msg.error) job.reject(Error())
    else job.resolve(msg.result)
  })
  await once(ws,'open')
  context=(await send('Target.createBrowserContext',{disposeOnDetach:true})).browserContextId
  const {targetId}=await send('Target.createTarget',{url:'about:blank',browserContextId:context,background:true})
  const {sessionId}=await send('Target.attachToTarget',{targetId,flatten:true})
  const call=(m,p)=>send(m,p,sessionId)
  await call('Network.enable')
  await call('Network.setBlockedURLs',{urls:['*.mp4*','*.m3u8*','*douyinvod.com*','*douyinvod.cn*']})
  let blocked=false
  ws.addEventListener('message',event=>{
    const m=JSON.parse(event.data)
    if(m.sessionId!==sessionId||m.method!=='Network.responseReceived')return
    if(m.params.type==='Document'&&[403,429].includes(m.params.response.status))blocked=true
  })
  await call('Page.navigate',{url})
  for(let n=0;n<17;n++){
    await new Promise(resolve=>setTimeout(resolve,500))
    if(blocked)return {state:'verification'}
    const {result}=await call('Runtime.evaluate',{returnByValue:true,expression:`(()=>{
      if(/安全验证|请完成验证|访问受限|验证码登录/.test(document.body?.innerText||''))return {state:'verification'}
      if(location.origin+location.pathname!==${JSON.stringify(url)}||new URLSearchParams(location.search).has('modal_id'))return {state:'redirect'}
      const heading=document.querySelector('h1')?.innerText
      const title=document.title.replace(/ - 抖音$/,'').trim()
      const date=document.body?.innerText.match(/发布时间：([0-9-]+ [0-9:]+)/)?.[1]
      if(!date||!heading||title.length<3||!heading.replace(/\\s/g,'').includes(title.replace(/\\s/g,'')))return null
      const metrics=['video-player-digg','feed-comment-icon','video-player-collect','video-player-share'].map(k=>document.querySelector('[data-e2e="'+k+'"]')?.innerText)
      return {state:'title',title,date,metrics}
    })()`})
    if(result.value)return result.value
  }
  return {state:'no_metadata'}
}
try{console.log(JSON.stringify(await lookup()))}
catch{console.log('{"state":"browser_unavailable"}')}
finally{
  if(context)await send('Target.disposeBrowserContext',{browserContextId:context}).catch(()=>{})
  ws?.close()
  clearTimeout(timer)
}

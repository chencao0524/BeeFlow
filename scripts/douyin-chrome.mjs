// Read only the already selected favorites tab on the local BeeFlow Chrome.
import {once} from 'node:events'
import {readFileSync} from 'node:fs'
const timer=setTimeout(()=>process.exit(1),9000)
let socket
try {
  const response=await fetch('http://127.0.0.1:9222/json/list',{redirect:'error'})
  const matches=(await response.json()).filter(t=>{
    if(t.type!=='page')return false
    const u=new URL(t.url)
    return u.origin==='https://www.douyin.com' && u.pathname==='/user/self' &&
      u.searchParams.get('showTab')==='favorite_collection'
  })
  if(matches.length!==1)throw Error('open_favorites')
  const endpoint=matches[0].webSocketDebuggerUrl
  if(!/^ws:\/\/127\.0\.0\.1:9222\/devtools\/page\/[a-fA-F0-9-]+$/.test(endpoint))throw Error()
  socket=new WebSocket(endpoint)
  await once(socket,'open')
  const fn=readFileSync(new URL('../services/douyin_favorites.js',import.meta.url),'utf8')
  const message=once(socket,'message')
  socket.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:'('+fn+')()',returnByValue:true}}))
  const [event]=await message
  const data=JSON.parse(event.data).result.result.value
  if(!data?.state)throw Error()
  console.log(JSON.stringify(data))
} catch(e){
  console.log(JSON.stringify({state:e.message==='open_favorites'?'open_favorites':'unavailable'}))
} finally {
  socket?.close()
  clearTimeout(timer)
}

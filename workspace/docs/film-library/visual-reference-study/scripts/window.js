/* For a dedicated reference tab. Pass the visible HTMLVideoElement explicitly.
   Read-only study of frames drawn by the browser. No network requests or downloads.
   Output includes a temporary contact sheet. Persist timing and observations only. */
async function studyWindow(video, start, count=16, columns=4, rate=.5) {
  if (!(video instanceof HTMLVideoElement) || !video.videoWidth || !video.requestVideoFrameCallback)
    throw new Error("需已加载、支持展示帧回调的视频元素")
  if (!Number.isFinite(rate) || rate <= 0 || rate > 1) throw new Error("选择浏览器支持的慢放或原速")
  if (document.hidden || !Number.isFinite(start) || start < 0 || start >= video.duration ||
      !Number.isInteger(count) || count < 2 || count>96 || !Number.isInteger(columns) || columns<1 || columns>count)
    throw new Error("核对页面可见性、起点、帧数或列数")
  const previous={rate:video.playbackRate,muted:video.muted,time:video.currentTime,paused:video.paused,loop:video.loop}
  const w=Math.round(Math.min(208,320*video.videoWidth/video.videoHeight)), h=Math.round(w*video.videoHeight/video.videoWidth)
  const sheet=document.createElement("canvas")
  sheet.width=w*columns
  sheet.height=(h+20)*Math.ceil(count/columns)
  const g=sheet.getContext("2d"), frames=[]
  let timer,callback,seek,stop
  try{
    video.pause()
    video.loop=false
    video.muted=true
    video.playbackRate=rate
    if(Math.abs(video.currentTime-start)>.0001)await new Promise((resolve,reject)=>{
      seek=resolve
      video.addEventListener("seeked",seek,{once:true})
      timer=setTimeout(()=>reject(Error("定位超时，待验")),6000)
      video.currentTime=start
    })
    clearTimeout(timer)
    await new Promise((resolve,reject)=>{
      stop=resolve
      video.addEventListener("ended",stop,{once:true})
      timer=setTimeout(resolve,Math.min(60000,5000+count*115/rate))
      function view(now,meta){
        try{
          const i=frames.length, x=i%columns*w, y=Math.floor(i/columns)*(h+20)
          if(document.hidden || meta.mediaTime < start-.15 || (i&&meta.mediaTime<=frames[i-1].pts)){
            resolve()
            return
          }
          frames.push({pts:meta.mediaTime,display:meta.presentedFrames})
          g.drawImage(video,x,y,w,h)
          g.fillStyle="#241c16";g.fillRect(x,y+h,w,20)
          g.fillStyle="#ffffff";g.font="12px monospace";g.fillText(i+"  "+meta.mediaTime.toFixed(4),x+4,y+h+14)
          if(frames.length===count) resolve()
          else callback=video.requestVideoFrameCallback(view)
        }catch(e){reject(e)}
      }
      callback=video.requestVideoFrameCallback(view)
      video.play().catch(reject)
    })
    const breaks=frames.flatMap((f,i)=> i&&f.display!==frames[i-1].display+1?[i]:[])
    const intervals=frames.slice(1).map((f,i)=>f.pts-frames[i].pts)
    const sorted=intervals.slice().sort((a,b)=>a-b)
    const typical=sorted.length?sorted[Math.floor((sorted.length-1)/2)]:null
    const timeFlags=intervals.flatMap((dt,i)=>typical&&dt>typical*1.5+1e-5?[i+1]:[])
    return {frames,breaks,timeFlags,typical,rate:video.playbackRate,completeWindow:frames.length===count&&!breaks.length&&!timeFlags.length,
            note:"只核播放器回调。时间跳变也可能是可变帧率，复看后另记。源帧完整性另验。",contact:sheet.toDataURL("image/jpeg",.89)}
  }finally{
    clearTimeout(timer)
    if(callback!==undefined)video.cancelVideoFrameCallback(callback)
    if(seek)video.removeEventListener("seeked",seek)
    if(stop)video.removeEventListener("ended",stop)
    video.pause()
    video.loop=previous.loop
    video.playbackRate=previous.rate
    video.currentTime=previous.time
    video.muted=previous.muted
    if(!previous.paused)await video.play().catch(()=>{})
  }
}

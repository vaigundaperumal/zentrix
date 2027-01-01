const sky=document.getElementById('sky')
const header=document.querySelector('header')
const update=()=>header.classList.toggle('solid',scrollY>40)
addEventListener('scroll',update,{passive:true})
update()

function paint(){
 const w=sky.clientWidth,h=sky.clientHeight,dpr=Math.min(devicePixelRatio,2)
 sky.width=w*dpr
 sky.height=h*dpr
 const ctx=sky.getContext('2d')
 ctx.scale(dpr,dpr)
 const narrow=w/h<1.12
 const radius=w*(narrow?1.29:1.04),rise=h*(narrow?.85:1.56)
 const cx=-w*.025,cy=rise+h*(narrow?.17:.11)
 let seed=714
 function random(){
  seed=(Math.imul(seed,1664525)+1013904223)>>>0
  return seed/4294967296
 }
 ctx.fillStyle='#050506'
 ctx.fillRect(0,0,w,h)
 function light(x,y,rx,ry,angle,color){
  ctx.save()
  ctx.translate(x,y)
  ctx.rotate(angle)
  ctx.scale(rx,ry)
  const g=ctx.createRadialGradient(0,0,0,0,0,1)
  g.addColorStop(0,color)
  g.addColorStop(1,'rgba(0,0,0,0)')
  ctx.fillStyle=g
  ctx.fillRect(-1,-1,2,2)
  ctx.restore()
 }
 const point=a=>[cx+radius*Math.sin(a),cy-rise*Math.cos(a)]
 const focus=narrow?.69:.88
 const [fx,fy]=point(focus)
 const angle=Math.atan2(rise*Math.sin(focus),radius*Math.cos(focus))
 ctx.globalCompositeOperation='lighter'
 light(fx,fy,w*.9,h*.6,angle,'#83240d')
 light(w*.95,h*.38,w*.55,h*.56,0,'#6f1609')
 for(let i=0;i<160;i++){
  const a=random()*1.46
  const [x,y]=point(a)
  const size=0.008+random()*.12
  light(x,y,w*size*2,h*size,Math.atan2(rise*Math.sin(a),radius*Math.cos(a)),'rgba(237,46,8,.075)')
 }
 light(fx,fy,w*.22,h*.105,angle,'#ff7e22')
 light(fx,fy,w*.09,h*.024,angle,'#fff49e')
 ctx.globalCompositeOperation='source-over'
 ctx.beginPath()
 ctx.ellipse(cx,cy,radius,rise,0,0,Math.PI*2)
 ctx.fillStyle='#050506'
 ctx.fill()
 ctx.save()
 ctx.clip()
 light(fx,fy,w*.5,h*.26,angle,'#571209')
 light(w*.26,h*.08,w*.5,h*.25,0,'#361018')
 ctx.restore()
 const edge=ctx.createLinearGradient(0,0,w,0)
 ;['#431115','#b4301c','#ff8850','#fff1bf','#fffce9','#ff5921'].forEach((color,i)=>edge.addColorStop(i/5,color))
 ctx.globalCompositeOperation='lighter'
 for(const [width,alpha] of [[28,.055],[12,.1],[5,.22],[1.6,.95]]){
  ctx.beginPath()
  ctx.ellipse(cx,cy,radius,rise,0,-Math.PI/2,0)
  ctx.strokeStyle=edge
  ctx.globalAlpha=alpha
  ctx.lineWidth=width
  ctx.stroke()
 }
 ctx.globalAlpha=1
 for(let i=0;i<2800;i++){
  const a=random()*1.5
  const [x,y]=point(a)
  const offset=(random()-.57)*random()**2*h*.28
  ctx.fillStyle='rgba(255,156,95,'+random()*.38+')'
  ctx.fillRect(x,y+offset,random()*1.8,.9)
 }
 ctx.font='10px Consolas, monospace'
 for(let x=0;x<w;x+=44){
  for(let y=65;y<h;y+=20){
   const v=Math.sin(x*.017+y*.009)+Math.cos(y*.035-x*.008)
   if(v<.3||random()<.27)continue
   ctx.fillStyle='rgba(238,209,187,'+(v*random()*.072)+')'
   ctx.fillText(['CE','PE','ATM','09:15','15:14','0DTE','+','−'][Math.floor(random()*8)],x,y)
  }
 }
 ctx.globalCompositeOperation='source-over'
 const shade=ctx.createLinearGradient(0,0,0,h)
 shade.addColorStop(0,'#05050695')
 shade.addColorStop(.23,'#05050600')
 shade.addColorStop(.8,narrow?'#050506d0':'#05050610')
 shade.addColorStop(1,'#050506')
 ctx.fillStyle=shade
 ctx.fillRect(0,0,w,h)
}
new ResizeObserver(paint).observe(sky)
fetch('/api/days').then(r=>r.json()).then(days=>{
 if(!days.length)return
 const fmt=s=>new Date(s+'T00:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'})
 document.getElementById('coverage').textContent=days.length+' expiry sessions.'
 document.getElementById('range').textContent=fmt(days[0])+' – '+fmt(days.at(-1))+' · One-minute NIFTY spot and options data.'
}).catch(()=>{})

document.querySelectorAll('[data-idea]').forEach(button=>button.onclick=()=>{
 const field=document.getElementById('ideaText')
 field.value=button.dataset.idea
 field.focus()
})
const ideaForm=document.querySelector('.idea')
ideaForm.onsubmit=e=>{
 e.preventDefault()
 sessionStorage.setItem('z.idea',document.getElementById('ideaText').value)
 location.assign('strategy.html?draft=1')
}

const motionOff=matchMedia('(prefers-reduced-motion: reduce)')
const digits=document.querySelector('#digits')
const pen=digits.getContext('2d')
let frame=0, previous=null
const cells=new Map()
function resizeDigits(){
 const scale=Math.min(2,devicePixelRatio)
 digits.width=innerWidth*scale
 digits.height=innerHeight*scale
 pen.scale(scale,scale)
 pen.font='13px Consolas, monospace'
 pen.textAlign='center'
 cells.clear()
 previous=null
}
resizeDigits()
function fade(now){
 pen.clearRect(0,0,innerWidth,innerHeight)
 const dark=document.documentElement.dataset.theme==='dark'||scrollY<innerHeight*.55
 for(const [key,c] of cells){
  const age=Math.max(0,now-c.born)/c.life
  if(age>=1||motionOff.matches){cells.delete(key);continue}
  pen.globalAlpha=c.power*(1-age)**1.6
  pen.fillStyle=c.accent?'#ff7434':dark?'#ffdfba':'#87431e'
  pen.fillText(String((c.n+Math.floor(age*9))%10),c.x,c.y-age*9)
 }
 frame=cells.size?requestAnimationFrame(fade):0
}
function scatter(x,y){
 const born=performance.now()
 for(let i=-6;i<=6;i++)for(let j=-4;j<=4;j++){
  const d=Math.hypot(i*15,j*19)
  if(d>92||Math.random()<.18)continue
  const px=(Math.round(x/15)+i)*15,py=(Math.round(y/19)+j)*19
  const key=px+','+py
  cells.set(key,{x:px,y:py,born,n:Math.floor(Math.random()*10),power:(1-d/100)*.92,
   life:750+Math.random()*950,accent:Math.random()<.45})
 }
 if(!frame)frame=requestAnimationFrame(fade)
}
addEventListener('pointermove',e=>{
 if(motionOff.matches||e.pointerType==='touch')return
 const x=e.clientX,y=e.clientY
 const distance=previous?Math.hypot(x-previous.x,y-previous.y):0
 if(previous&&distance<9)return
 if(distance>35&&distance<500){
  for(let t=35/distance;t<1;t+=35/distance)scatter(previous.x+(x-previous.x)*t,previous.y+(y-previous.y)*t)
 }
 scatter(x,y)
 previous={x,y}
},{passive:true})
document.addEventListener('pointerleave',()=>{previous=null})

const flow=document.querySelector('#workflow')
const story=flow.querySelector('.story')
const panels=Array.from(flow.querySelectorAll('article'))
const scenes=Array.from(flow.querySelectorAll('.scene'))
const switches=Array.from(flow.querySelectorAll('button'))
const sticks=flow.querySelector('.candles')
for(let i=0;i<33;i++){
 const bar=document.createElement('i')
 bar.style.cssText='height:'+(13+i*17%36)+'%;bottom:'+(31+20*Math.sin(i/3)+i%8)+'%;animation-delay:'+i*18+'ms'
 sticks.append(bar)
}
let active=-1
function selectStep(index){
 if(active===index)return
 active=index
 switches.forEach((button,i)=>{
  button.setAttribute('aria-pressed',i===index)
  panels[i].hidden=scenes[i].hidden=i!==index
 })
 flow.dataset.step=index
}
function scrollStory(){
 const rect=flow.getBoundingClientRect()
 const distance=rect.height-story.offsetHeight
 if(distance>0&&!motionOff.matches){
  const fraction=(76-rect.top)/distance
  selectStep(Math.max(0,Math.min(2,Math.floor(fraction*3))))
 }
 const shift=Math.min(1,Math.max(0,scrollY/innerHeight))
 sky.style.transform=motionOff.matches?'none':'translateY('+shift*15+'%) scale('+(1+shift*.12)+')'
}
switches.forEach((button,i)=>button.onclick=()=>{
 const span=flow.offsetHeight-story.offsetHeight
 if(span>0&&!motionOff.matches){
  scrollTo({top:scrollY+flow.getBoundingClientRect().top-76+span*(i+.5)/3,behavior:'smooth'})
 }else selectStep(i)
})
selectStep(0)
addEventListener('resize',()=>{resizeDigits();scrollStory()})
addEventListener('scroll',scrollStory,{passive:true})
motionOff.addEventListener('change',scrollStory)
scrollStory()
const reveal=new IntersectionObserver(entries=>{
 for(const e of entries)e.target.classList.toggle('visible',e.isIntersecting)
},{threshold:.08})
document.querySelectorAll('#example,#data').forEach(el=>reveal.observe(el))

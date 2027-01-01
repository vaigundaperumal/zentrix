export function digits(){
 const canvas=document.querySelector('#sky'),ctx=canvas.getContext('2d')
 let frame
 function draw(x=-999,y=-999){
  canvas.width=canvas.clientWidth;canvas.height=canvas.clientHeight
  ctx.font='11px monospace'
  for(let j=10;j<canvas.height;j+=21)for(let i=10;i<canvas.width;i+=19){
   const d=Math.hypot(i-x,j-y)
   ctx.fillStyle='rgba(143,255,212,'+(.038+.045*Math.cos(i*j)+.74*Math.max(0,1-d/148))+')'
   ctx.fillText(Math.floor(Math.abs(Math.sin(i+j*13+(d<140?x:0)))*9.99),i,j)
  }
 }
 function move(e){cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>draw(e.clientX,e.clientY-canvas.getBoundingClientRect().top))}
 const reset=()=>draw()
 draw()
 window.addEventListener('resize',reset)
 canvas.parentElement.addEventListener('pointermove',move)
 canvas.parentElement.addEventListener('pointerleave',reset)
}

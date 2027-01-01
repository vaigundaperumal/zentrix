const themeKey='zentrix.appearance'
function setAppearance(mode){
 document.documentElement.dataset.theme=mode
 const button=document.getElementById('theme')
 if(button){
  button.title=button.ariaLabel='Switch to '+(mode==='dark'?'light':'dark')+' mode'
  button.innerHTML=mode==='dark'?'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/></svg>':'<svg viewBox="0 0 24 24"><path d="M21 14A9.3 9.3 0 0 1 10 3a9.3 9.3 0 1 0 11 11Z"/></svg>'
 }
}
setAppearance(localStorage.getItem(themeKey)||'dark')
addEventListener('DOMContentLoaded',()=>{
 setAppearance(document.documentElement.dataset.theme)
 document.getElementById('theme').onclick=()=>{
  const next=document.documentElement.dataset.theme==='dark'?'light':'dark'
  localStorage.setItem(themeKey,next)
  setAppearance(next)
 }
})
addEventListener('storage',e=>{if(e.key===themeKey)setAppearance(e.newValue||'dark')})

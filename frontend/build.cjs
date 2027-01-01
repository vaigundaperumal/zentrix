const fs = require('fs')
const esbuild = require('esbuild')
const tailwind = require('tailwindcss')
const postcss = require('postcss')
async function build(){
 await esbuild.build({entryPoints:['src/landing.jsx','src/workspace.jsx'],outdir:'builder/assets',
  bundle:true,minify:true,define:{'process.env.NODE_ENV':'"production"'},target:'es2020'})
 const result = await postcss([tailwind({content:['./src/landing.jsx'],theme:{extend:{
  colors:{mint:'#85efc6',base:'#060a09',fog:'#a0afa9',line:'#23302c'},
  fontFamily:{sans:['Manrope','system-ui','sans-serif']}}}})]).process(fs.readFileSync('src/site.css','utf8'),{from:'src/site.css'})
 fs.writeFileSync('builder/assets/site.css',result.css)
 fs.copyFileSync('node_modules/@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2','builder/assets/manrope.woff2')
 fs.copyFileSync('node_modules/@fontsource-variable/manrope/LICENSE','builder/assets/manrope-LICENSE.txt')
}
build().catch(e=>{console.error(e);process.exitCode=1})

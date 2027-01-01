// Check the actual sheet extracted from a signed APK on a Chromium host.
const {chromium}=require('playwright')
const path=require('node:path'),{pathToFileURL}=require('node:url')
const assert=require('node:assert/strict'),midi=require('./midi.cjs')
const [executablePath,asset]=process.argv.slice(2)
assert.ok(executablePath&&asset,'Supply a Chromium executable and the unpacked practice.html')
const url=pathToFileURL(path.resolve(asset)).href
async function checkNotation(page){
 assert.equal(await page.textContent('#barText'),'Bar 25')
 assert.equal(await page.textContent('#title'),'Invention in A minor')
 await page.evaluate(()=>document.fonts.ready)
 const sizes=await page.evaluate(()=>[...document.querySelectorAll('#music .digit')]
    .filter(e=>e.textContent==='1').map(e=>+e.getAttribute('font-size')))
 assert.deepEqual([...new Set(sizes)].sort((a,b)=>a-b),[46,81,107])
 await page.locator('#music [data-row="1"][data-onset="8"] .digit').tap()
 assert.match(await page.textContent('#tip'),/A2.+Degree 1.+half note/)
 await page.tap('#home')
 await page.tap('#previewTitle')
 assert.equal(await page.textContent('#barText'),'Bar 2')
 await page.tap('#prev')
 assert.equal(await page.textContent('#barText'),'Bar 1')
 await page.tap('#pre')
 assert.match(await page.textContent('#tip'),/1 3 · 5 1 3 · 5 1 3 twice/)
 await page.locator('#music [data-onset="2"] .octave').tap()
 assert.match(await page.textContent('#tip'),/G4.+Degree 5/)
 const issues=await page.evaluate(()=>{
  const errors=[]
  for(const score of [784,846]){
   switchWork(score)
   const centres=new Map()
   for(let b=1;b<=pieces[score].last;b++){
    for(const letters of [false,true]){
     $('letters').checked=letters
     $('contrast').value=100
     move(b)
     const digits=()=>[...document.querySelectorAll('#music .digit')]
     const expected=notes.filter(n=>n.work===score && n.bar===b)
     if(digits().length!==expected.length)throw Error('missing notes')
     const rows=[],area=$('music').getBoundingClientRect(),limits=[]
     digits().forEach((e,i)=>{
      const n=expected[i],box=e.getBoundingClientRect(),prior=rows[n.row]
      if(+e.parentNode.dataset.note!==n.id || e.textContent!==(letters?n.name[0]:String(n.deg))
       || getComputedStyle(e).fill!=='rgb(51, 51, 51)' || +e.getAttribute('x')!==110+36*n.t
       || (prior && prior.right>box.left+.01) || box.left<area.left || box.right>area.right)
       errors.push([score,b,n.name,letters])
      rows[n.row]=box
      const group=e.parentNode,octave=group.querySelector('.octave')
      if(!octave || octave.textContent!==n.name.slice(-1) || getComputedStyle(octave).fill!=='rgb(102, 102, 102)')
       errors.push([score,b,n.name,'octave'])
      const light=group.querySelector('.light').getBBox()
      const centre=light.y+light.height/2
      // A voice keeps a single pitch scale across bars and durations.
      // The closing chord of the Prelude uses five separate rows.
      const key=[n.row,letters,score===846&&b===35].join('/')
      const priorPitch=centres.get(key)
      if(priorPitch){
       const delta=centre-priorPitch.centre
       if(priorPitch.pitch===n.pitch ? Math.abs(delta)>.01 : delta*(n.pitch-priorPitch.pitch)>=0)
        errors.push([score,b,n.name,'pitch motion'])
      }
      centres.set(key,{pitch:n.pitch,centre})
      const hold=group.querySelector('line'),mark=group.querySelector('g')
      const top=mark?mark.getBoundingClientRect().top:group.querySelector('.light').getBoundingClientRect().top
      const bottom=octave.getBoundingClientRect().bottom
      if(hold && hold.getBoundingClientRect().top<bottom)errors.push([score,b,n.name,'hold line'])
      const limitsHere=limits[n.row]??=[Infinity,-Infinity]
      limitsHere[0]=Math.min(limitsHere[0],top)
      limitsHere[1]=Math.max(limitsHere[1],hold?hold.getBoundingClientRect().bottom:bottom)
     })
     limits.forEach(([top,bottom],row)=>{
      if((row&&limits[row-1][1]>=top)||top<area.top||bottom>area.bottom)errors.push([score,b,row,'voice overlap'])
     })
     $('contrast').value=0
     draw()
     digits().forEach((e,i)=>{
      if(+e.getAttribute('x')!==110+36*expected[i].t || +e.getAttribute('font-size')!==(letters?41:46))
       errors.push([score,b,'spacing changed'])
     })
    }
   }
  }
  $('letters').checked=false
  $('contrast').value=100
  switchWork(784)
  return errors
 })
 assert.deepEqual(issues,[])
 for(const [width,height] of [[320,545],[360,680],[390,770],[760,260],[768,990],[1280,800]]){
  await page.setViewportSize({width,height})
  for(const button of ['#inv','#pre']){
   await page.tap(button)
   if(await page.isEnabled('#home'))await page.tap('#home')
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width)
  }
 }
 console.log('Both notation modes, 60 bars, spacing, grayscale, pitch tap, preview and six screen sizes passed.')
}
async function checkPlayback(page){
 await page.setViewportSize({width:360,height:700})
 await page.tap('#inv')
 await page.evaluate(()=>move(24))
 await page.selectOption('#bpm','140')
 await page.check('#lead')
 await page.reload()
 assert.equal(await page.textContent('#barText'),'Bar 24')
 assert.equal(await page.inputValue('#bpm'),'140')
 assert.ok(await page.isChecked('#lead'))
 const y=await page.evaluate(()=>$('music').getBoundingClientRect().top+scrollY)
 await page.evaluate(()=>{
  window.clickTimes=[]
  const sound=countIn
  countIn=time=>{window.clickTimes.push(time);sound(time)}
 })
 await page.tap('#play')
 await page.waitForSelector('#counting:visible')
 const times=await page.evaluate(()=>window.clickTimes)
 assert.equal(times.length,4)
 times.slice(1).forEach((t,i)=>assert.ok(Math.abs(t-times[i]-60/140)<.0001))
 assert.equal(await page.evaluate(()=>$('music').getBoundingClientRect().top+scrollY),y)
 await page.waitForSelector('#music .lit')
 assert.equal(await page.evaluate(()=>context.state),'running')
 await page.waitForFunction(()=>$('barText').textContent==='Bar 25')
 await page.waitForFunction(()=>$('play').textContent==='Play')
 await page.uncheck('#lead')
 await page.check('#repeat')
 await page.tap('#play')
 await page.waitForSelector('#music .lit')
 await page.waitForTimeout(1900)
 assert.equal(await page.textContent('#play'),'Stop')
 assert.equal(await page.textContent('#barText'),'Bar 25')
 await page.tap('#play')
 assert.equal(await page.locator('#music .lit').count(),0)
 await page.uncheck('#repeat')
 await page.tap('#pre')
 assert.equal(await page.inputValue('#bpm'),'68')
 await page.tap('#play')
 await page.waitForFunction(()=>document.querySelectorAll('#music .lit').length===3)
 await page.tap('#inv')
 assert.equal(await page.textContent('#play'),'Play')
 console.log('Count-in, live audio clock, progression, end, stop, loop, switching and position restore passed.')
}
async function checkTimings(page){
 // Drain the scheduler with a controlled clock, observing each instrument call.
 for(const [id,file] of [[784,'inventions/bwv784-invention.mid'],[846,'wtc-1/bwv846-prelude.mid']]){
  const played=await page.evaluate(async id=>{
   $('repeat').checked=$('lead').checked=false
   switchWork(id)
   move(1)
   const played=[],pending=[],unit=15/pieces[id].bpm
   const timeout=window.setTimeout,frame=window.requestAnimationFrame,original=strike
   try{
    window.setTimeout=f=>pending.push(f)
    window.requestAnimationFrame=()=>0
    context={currentTime:0,resume:async()=>{},state:'running',
     createGain:()=>({connect(){},disconnect(){},gain:{setTargetAtTime(){}}}),createPeriodicWave:()=>({})}
    strike=(n,t,d)=>played.push([n.pitch,Math.round((t-.05)/unit),Math.round(d/unit)])
    await start()
    while(pending.length){
     if(played.length>1200)throw Error('scheduler did not stop')
     pending.shift()()
    }
    return played
   }finally{
    window.setTimeout=timeout
    window.requestAnimationFrame=frame
    strike=original
    stop()
   }
  },id)
  const source=midi(path.resolve(__dirname,'../../bach',file))
  assert.deepEqual(played,source.notes.map(n=>[n.k,n.start,n.d]))
  console.log(id,played.length,'scheduled pitches, attacks and durations agree with MIDI.')
 }
}
async function main(){
 const browser=await chromium.launch({executablePath})
 try{
  const page=await browser.newPage({viewport:{width:360,height:680},hasTouch:true,isMobile:true})
  page.setDefaultTimeout(7000)
  const errors=[]
  page.on('pageerror',e=>errors.push(String(e)))
  page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())})
  await page.goto(url)
  await checkNotation(page)
  await checkPlayback(page)
  await checkTimings(page)
  assert.deepEqual(errors,[])
 }finally{await browser.close()}
}
main().catch(error=>{console.error(error);process.exitCode=1})

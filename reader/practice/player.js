const $=id=>document.getElementById(id)
const notes=parseNotes($('score').textContent)
const chords=$('chords').textContent.trim().split('\n').map(s=>s.split('\t'))
const pieces={784:{last:25,title:'Invention in A minor',bar:25,bpm:100,spans:false},846:{last:35,title:'Prelude in C major',bar:1,bpm:68,spans:true}}
let work=784,current,context,bus,wave,playing=false,generation=0,frame,tick
const tempos=[30,40,50,60,68,72,80,90,100,110,120,140]
const switches=['register','letters','ahead','lead','repeat']
function remember(){
 const state=[work,$('contrast').value,...switches.map(id=>Number($(id).checked))]
 for(const p of Object.values(pieces))state.push(p.bar,p.bpm,Number(p.spans))
 try{localStorage.setItem('practice-v1',state.join(' '))}catch(e){}
}
function restore(){
 let saved
 try{saved=localStorage.getItem('practice-v1')}catch(e){}
 if(!saved)return
 const values=saved.split(' ').map(Number)
 if(values.length!==13||!values.every(Number.isInteger))return
 const [score,contrast]=values
 if(score!==784&&score!==846)return
 work=score
 if(contrast>=0&&contrast<=100)$('contrast').value=contrast
 switches.forEach((id,i)=>$(id).checked=values[i+2]===1)
 Object.values(pieces).forEach((p,i)=>{
  const [bar,bpm,spans]=values.slice(7+i*3)
  if(bar>=1&&bar<=p.last)p.bar=bar
  if(tempos.includes(bpm))p.bpm=bpm
  p.spans=spans===1
 })
}
const settings=()=>({amount:+$('contrast').value/100,register:$('register').checked,letters:$('letters').checked,spans:$('spans').checked})
function describe(b){
 if(work===784){
  if(b===25)return 'Hold low <strong>A</strong> from beat 3. Play A–E–C–E above it, then land on A an octave above the bass on beat 4.'
  if(b===24)return 'The right hand plays two sixteenths for every eighth in the left. Keep the bass moving into the last bar.'
  if(b===1||b===7||b===18)return 'The right hand starts just after the bass. The left picks up the sixteenths on beat 3.'
  if(b===19)return 'Both hands play sixteenths together for the whole bar.'
  if(b===20)return 'The right hand keeps moving in sixteenths. The left shifts to eighths.'
  return 'Follow the two voices together, or tap any note to see its pitch and length.'
 }
 if(b===35)return 'Play all five notes together and hold the chord for four beats.'
 if(b>=33)return 'Hold the bottom two notes through the bar. The upper run fills the remaining fourteen sixteenths.'
 if(b===1)return 'Play <strong>1 3 · 5 1 3 · 5 1 3</strong> twice. Hold the first C and E through both G–C–E groups. Start again on beat 3.'
 return 'Keep the lower pair down while the upper three notes repeat. Restart the figure on beat 3.'
}
function draw(){
 const p=pieces[work], b=p.bar, opt=settings()
 current=renderBar(notes,work,b,opt)
 $('music').innerHTML=current.svg
 const preview=$('ahead').checked&&b<p.last&&!$('repeat').checked
 $('preview').hidden=!preview
 $('nextTitle').textContent='Next · Bar '+(b+1)
 $('lookahead').innerHTML=preview?renderBar(notes,work,b+1,opt).svg:''
 $('home').disabled=b===1
 $('bar').value=b
 $('prev').disabled=b===1
 $('next').disabled=b===p.last
 $('barText').textContent='Bar '+b
 $('count').textContent='/ '+p.last
 $('about').textContent=work===784?'1 = A   ·   Natural minor   ·   4/4':'1 = C   ·   4/4   ·   Chord '+chords[b-1].join('   ')
 $('tip').innerHTML=describe(b)
 $('key').innerHTML=[1,2,4,8].map(d=>'<div><span style="font-size:'+durationSize(d,opt.amount,opt.letters)*.48+'px">'+(opt.letters?work===784?'A':'C':'1')+'</span>'+labelDuration(d)+'</div>').join('')
 current.elements=Array.from($('music').querySelectorAll('[data-note]'))
 current.cursor=$('music').querySelector('.cursor')
 remember()
}
function switchWork(number){
 stop()
 work=number
 const p=pieces[work]
 $('title').textContent=p.title
 $('bar').max=p.last
 $('inv').setAttribute('aria-pressed',work===784)
 $('pre').setAttribute('aria-pressed',work===846)
 $('spans').checked=p.spans
 $('bpm').value=p.bpm
 draw()
}
function move(b){
 const was=playing
 stop()
 const p=pieces[work]
 p.bar=Math.max(1,Math.min(b,p.last))
 draw()
 if(was)start()
}
function stop(){
 generation++
 playing=false
 clearTimeout(tick)
 cancelAnimationFrame(frame)
 if(bus){
  const prior=bus
  prior.gain.setTargetAtTime(0,context.currentTime,.006)
  setTimeout(()=>prior.disconnect(),60)
  bus=null
 }
 $('play').textContent='Play'
 $('counting').hidden=true
 if(current){
  current.elements.forEach(g=>g.classList.remove('lit'))
  current.cursor.setAttribute('opacity','0')
 }
}
function countIn(time){
 const length=Math.floor(.04*context.sampleRate)
 const click=context.createBuffer(1,length,context.sampleRate)
 const data=click.getChannelData(0)
 for(let i=0;i<length;i++)data[i]=(Math.random()-.5)*.55*Math.exp(-8*i/length)
 const source=context.createBufferSource()
 source.buffer=click
 source.connect(bus)
 source.onended=()=>source.disconnect()
 source.start(time)
}
function strike(n,time,length){
 const osc=context.createOscillator(),gain=context.createGain()
 osc.setPeriodicWave(wave)
 osc.frequency.value=440*Math.pow(2,(n.pitch-69)/12)
 const volume=.085
 gain.gain.setValueAtTime(0,time)
 gain.gain.linearRampToValueAtTime(volume,time+.007)
 gain.gain.exponentialRampToValueAtTime(volume*.67,time+Math.min(.12,length*.55))
 gain.gain.exponentialRampToValueAtTime(volume*Math.max(.09,.55*Math.exp(-length*.86)),time+length-.01)
 gain.gain.exponentialRampToValueAtTime(.0001,time+length+.035)
 osc.connect(gain);gain.connect(bus)
 osc.onended=()=>{osc.disconnect();gain.disconnect()}
 osc.start(time);osc.stop(time+length+.04)
}
async function start(){
 stop()
 const token=generation,p=pieces[work],firstBar=p.bar,loop=$('repeat').checked
 const unit=15/p.bpm,barTime=16*unit
 playing=true;$('play').textContent='Stop';$('failure').hidden=true
 try{
  if(!context)context=new (window.AudioContext||window.webkitAudioContext)()
  await context.resume()
  if(token!==generation)return
  if(context.state!=='running')throw Error()
  bus=context.createGain();bus.connect(context.destination)
  if(!wave)wave=context.createPeriodicWave(new Float32Array(6),Float32Array.from([0,1,.31,.15,.055,.025]))
  const lead=$('lead').checked
  const origin=context.currentTime+.05+(lead?barTime:0)
  if(lead)for(let beat=0;beat<4;beat++)countIn(origin-barTime+beat*4*unit)
  let queued=0
  function schedule(){
   if(token!==generation)return
   const b=loop?firstBar:firstBar+queued
   if(b>p.last)return
   const time=origin+queued*barTime
   for(const n of notes){
    if(n.work!==work)continue
    const t=(n.bar-b)*16+n.t
    if(t>=16||t+n.d<=0)continue
    if(t<0&&!loop&&queued>0)continue
    const start=Math.max(0,t),end=loop?Math.min(16,t+n.d):t+n.d
    strike(n,time+start*unit,(end-start)*unit)
   }
   queued++
   tick=setTimeout(schedule,Math.max(0,1000*(origin+queued*barTime-.22-context.currentTime)))
  }
  function cursor(){
   if(token!==generation)return
   const pos=(context.currentTime-origin)/unit
   if(pos<0){
    if(lead){
     $('counting').hidden=false
     const label='Count in  ·  '+Math.max(1,5+Math.floor(pos/4))+' / 4'
     if($('counting').textContent!==label)$('counting').textContent=label
    }
    frame=requestAnimationFrame(cursor)
    return
   }
   if(!$('counting').hidden)$('counting').hidden=true
   const b=loop?firstBar:firstBar+Math.floor(pos/16)
   if(b>p.last){stop();return}
   if(p.bar!==b){p.bar=b;draw()}
   const at=pos%16
   current.cursor.setAttribute('opacity','1')
   current.cursor.setAttribute('transform','translate('+(x(at)-step/2)+' 0)')
   for(const g of current.elements){
    const n=notes[g.dataset.note]
    g.classList.toggle('lit',n.t<=at && at<n.t+n.d)
   }
   frame=requestAnimationFrame(cursor)
  }
  schedule();cursor()
 }catch(e){if(token===generation){stop();$('failure').hidden=false}}
}
for(const v of tempos)$('bpm').add(new Option(v,v))
$('music').onclick=e=>{
 const group=e.target.closest('[data-note]')
 if(!group)return
 const n=notes[group.dataset.note]
 $('tip').textContent=n.name+'   ·   Degree '+n.mark+n.deg+'   ·   '+labelDuration(n.d)+(n.d>1&&!(n.d%2)?' note':'')+(work===784&&n.bar===25&&n.d>=4?'   ·   Fermata':'')
}
$('play').onclick=()=>playing?stop():start()
$('bpm').onchange=()=>{pieces[work].bpm=+$('bpm').value;remember();if(playing)start()}
$('repeat').onchange=()=>{draw();if(playing)start()}
$('lead').onchange=remember
$('home').onclick=()=>move(1)
$('preview').onclick=()=>move(pieces[work].bar+1)
$('preview').onkeydown=e=>{
 if(e.key==='Enter'||e.key===' '){e.preventDefault();$('preview').click()}
}
$('prev').onclick=()=>move(pieces[work].bar-1)
$('next').onclick=()=>move(pieces[work].bar+1)
$('bar').oninput=()=>move(+$('bar').value)
$('inv').onclick=()=>switchWork(784)
$('pre').onclick=()=>switchWork(846)
for(const id of ['letters','register','spans','contrast','ahead'])$(id).oninput=()=>{pieces[work].spans=$('spans').checked;draw()}
window.addEventListener('pagehide',stop)
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()})
document.addEventListener('keydown',e=>{if(e.key==='Escape')stop()})
restore()
switchWork(work)

const black='#333333', muted='#666666', rule='#cccccc'
const barWidth=576, step=barWidth/16, first=110, pageWidth=692
const x=t=>first+step*t
const textAt=(x,y,size,word,fill=black,weight=400,align='middle',attrs='')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+align+'" font-size="'+size+'" font-weight="'+weight+'" fill="'+fill+'" '+attrs+'>'+word+'</text>'
const line=(x1,y1,x2,y2,color,thickness=2,attrs='')=>'<line x1="'+x1+'" y1="'+y1+'" x2="'+x2+'" y2="'+y2+'" stroke="'+color+'" stroke-width="'+thickness+'" '+attrs+'/>'
const svg=(w,h,body,label)=>'<svg viewBox="0 0 '+w+' '+h+'" xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'" role="img" aria-label="'+label+'" font-family="DM Sans, sans-serif">'+body+'</svg>'
function parseNotes(raw){
 return raw.trim().split('\n').map((s,id)=>{
  const [work,bar,row,t,d,name]=s.split('\t')
  const deg=(work==='784'?'ABCDEFG':'CDEFGAB').indexOf(name[0])+1
  const pitch=(+name.slice(-1)+1)*12+[0,2,4,5,7,9,11]['CDEFGAB'.indexOf(name[0])]+name.includes('♯')-name.includes('♭')
  return {work:+work,bar:+bar,row:+row,t:+t,d:+d,name,deg,pitch,id,mark:name.slice(1,-1)}
 })
}
function accidental(mark,cx,y,color,scale){
 const shape=mark==='♯'?'<path d="M-3 -10L-4 11M4 -12L3 9" stroke-width="2.3"/><path d="M-8 -3L8 -6 M-8 6L8 3" stroke-width="3.6"/>':'<path d="M-4 -13V10Q9 3 5 -2Q2 -6 -4 1" stroke-width="2.7"/>'
 return '<g transform="translate('+cx+' '+y+') scale('+scale+')" fill="none" stroke="'+color+'">'+shape+'</g>'
}
function fermata(cx,cy){
 return '<g transform="translate('+cx+' '+cy+')"><path fill="none" stroke="'+black+'" stroke-width="3.4" d="M-14 4Q-12 -9 0 -9T14 4"/><circle cy="1" r="3.3" fill="'+black+'"/></g>'
}
function durationSize(d,amount,letters){
 return Math.round((letters?41:46)*Math.min(2.9,Math.pow(d,0.406*amount)))
}
function labelDuration(d){
 return ({1:'sixteenth',2:'eighth',3:'3/16 held',4:'quarter',7:'7/16 held',8:'half',15:'15/16 held',16:'whole'})[d]
}
function renderBar(all,work,bar,{letters=false,register=false,spans=false,amount=1,guides=true}={}){
 const invention=work===784, ending=!invention && bar===35
 const labels=invention?['Right','Left']:ending?['High','','','','Low']:['Run','Hold','Bass']
 const notes=all.filter(n=>n.work===work&&n.bar===bar)
 const carry=all.filter(n=>n.work===work&&n.bar===bar-1&&n.t+n.d>16)
 // Keep a pitch at the same height in each voice across bars. Position
 // the centre of the ink so a longer note grows above and below it.
 const pitchY=n=>-2.25*n.pitch
 const fermataNote=n=>invention&&n.bar===25&&n.d>=4
 const bounds=labels.map(()=>({top:Infinity,bottom:-Infinity}))
 for(const n of all){
  if(n.work!==work || (!invention && (n.bar===35)!==ending))continue
  const row=bounds[n.row],halfInk=durationSize(n.d,amount,letters)*.37
  row.top=Math.min(row.top,pitchY(n)-halfInk-(n.mark?32:0)-(fermataNote(n)?32:0))
  row.bottom=Math.max(row.bottom,pitchY(n)+halfInk)
 }
 const baseline=[],labelY=[]
 const after=register?33:11
 let height=guides?40:8
 for(const {top,bottom} of bounds){
  baseline.push(height-top)
  labelY.push(height+(bottom-top)/2+8)
  height+=Math.ceil(bottom-top)+after+(spans?13:0)+12
 }
 const edge=x(0)-step/2
 let body=''
 if(guides){
  for(let beat=0;beat<4;beat++){
   const a=x(beat*4)
   body+=line(a+16,15,a+step*4-32,15,rule,1.9)+textAt(a,22,21,String(beat+1),muted,400)
  }
 }
 labels.forEach((l,i)=>body+=textAt(1,labelY[i],22,l,muted,700,'start'))
 for(const c of carry){
  const cy=baseline[c.row]+pitchY(c)
  body+=line(edge,cy,edge+step*(c.t+c.d-16)-3,cy,black,4,'stroke-linecap="round"')
 }
 for(const n of notes){
  const size=durationSize(n.d,amount,letters),cx=x(n.t),centre=baseline[n.row]+pitchY(n)
  const cy=centre+size*.37
  const color=black, symbol=letters?n.name[0]:n.deg
  const squeezed=letters&&n.d>1&&notes.some(p=>p.row===n.row&&p.t===n.t-1)
  const fit=squeezed?' transform="translate('+cx+' 0) scale(.80 1) translate('+(-cx)+' 0)"':''
  const ft=fermataNote(n)
  const desc=n.name+' · '+labelDuration(n.d)+(ft?' · fermata':'')
  body+='<g data-note="'+n.id+'" data-onset="'+n.t+'" data-row="'+n.row+'"><title>'+desc+'</title>'
  if(spans&&n.d>1){
   const y=cy+after+2
   body+=line(edge+step*n.t+4,y,edge+step*Math.min(16,n.t+n.d)-4,y,color,4,'stroke-linecap="round"')
  }
  const hitHeight=size*.76+9
  body+='<rect class="light" x="'+(cx-Math.max(17,size*(squeezed ? .27 : .37)))+'" y="'+(centre-hitHeight/2)+'" width="'+Math.max(34,size*(squeezed ? .54 : .74))+'" height="'+hitHeight+'" rx="6" fill="transparent"/>'
  body+=textAt(cx,cy,size,symbol,color,700,'middle','class="digit"'+fit)
  if(n.mark)body+=accidental(n.mark,cx,cy-size*.73-15,color,Math.min(1.18,size/43))
  if(ft)body+=fermata(cx,cy-size*.72-16)
  if(register)body+=textAt(cx,cy+26,23,n.name.slice(-1),muted,400,'middle','class="octave"')
  body+='</g>'
 }
 body+='<line pointer-events="none" class="cursor" x1="0" x2="0" y1="31" y2="'+(height-4)+'" stroke="'+muted+'" opacity="0" stroke-width="2"/>'
 return {height,body,notes,carry,baseline,svg:svg(pageWidth,height,body,'BWV '+work+', bar '+bar+'. '+labels.map((l,j)=>l+' '+notes.filter(n=>n.row===j).map(n=>n.name+' '+labelDuration(n.d)).join(', ')).join('. '))}
}

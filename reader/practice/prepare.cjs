// Assemble the accepted local piano sheet from the two pinned public-domain scores.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict')
const digest=bytes=>require('node:crypto').createHash('sha256').update(bytes).digest('hex')
const read=require('./midi.cjs')
const content=file=>fs.readFileSync(path.resolve(__dirname,file),'utf8')
const map=content('../bach-bars.tsv').trim().split('\n').map(s=>s.split('\t'))
const number=s=>Number(s.slice(-1))
const pitch=s=>12*(number(s)+1)+[0,2,4,5,7,9,11]['CDEFGAB'.indexOf(s[0])]+s.includes('♯')-s.includes('♭')
const out=[]
for(const [bwv,file,len,count,sha] of [
 [784,'inventions/bwv784-invention.mid',25,564,'e5b4dd4790ee2f2fdadca75630790a373363e1f6cb4558838e34bbad907364f1'],
 [846,'wtc-1/bwv846-prelude.mid',35,549,'938d6dc3877cf9847a20b2b617fbd591d52ee225ae96d47e9c12c4ed789d24a4']
]){
 const score=path.resolve(__dirname,'../../bach',file)
 assert.equal(digest(fs.readFileSync(score)),sha)
 const {notes,ppq,meter}=read(score)
 assert.equal(ppq,384)
 assert.deepEqual(meter,[[0,0,4,4]])
 assert.equal(notes.length,count)
 const end=Array(5).fill(0)
 for(const n of notes){
  const b=Math.floor(n.start/16)+1,t=n.start%16
  let row,name
  if(bwv===784){
   row=n.track-1
   // Bar 15 spells the left hand's fourth eighth as A flat.
   name=(b===15&&n.k===56?'A♭':['C','C♯','D','D♯','E','F','F♯','G','G♯','A','B♭','B'][n.k%12])+(Math.floor(n.k/12)-1)
  }else{
   const chord=map[b-1][3].split(' ')
   name=chord.find(x=>pitch(x)===n.k)
   row=b===35?4-chord.indexOf(name):n.track===2?0:(t%8===0?2:1)
  }
  assert.equal(pitch(name),n.k)
  assert.ok(b<=len && Number.isInteger(t) && Number.isInteger(n.d) && n.d>0)
  assert.ok(end[row]<=n.start)
  end[row]=n.start+n.d
  out.push([bwv,b,row,t,n.d,name].join('\t'))
 }
 assert.equal(Math.max(...end),16*len)
}
const notes=out.join('\n')
assert.equal(digest(notes),'e90d4515a227c56b71337b05764f13ff06c07971f77af6e9758436531fdf28dc','Practice events differ from the reviewed sheet')
const fields={
 NOTES:notes, CHORDS:map.map(([,h,title])=>h+'\t'+title).join('\n'),
 FONT:content('font.css'),ENGRAVE:content('engrave.js'),PLAYER:content('player.js')
}
const html=content('sheet.htm').replace(/@(NOTES|CHORDS|FONT|ENGRAVE|PLAYER)@/g,(_,field)=>fields[field])
fs.writeFileSync(process.argv[2],html,{flag:'wx'})
console.log('Practice score matches all 1,113 original attacks, pitches, voices and holds.')

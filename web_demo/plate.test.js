import { test } from 'node:test'
import assert from 'node:assert/strict'
import { names, makeFiles, classify, parseSampleInfo, readSampleInfo, matrixValue,
  resolveDraft, remainingSamples, canBatchEmpty, requestPhoto, readPlate, readDemo } from './src/plate.js'
import { assess, jointPool, jointWells, draftAssignment, prepareAssignments,
  commitAssignments, comparePhotos, withSupplement } from './src/review.js'
import { defaultCorners, transformation, matchHits, resizeGrid, validCorners, templateFor } from './src/alignment.js'

const data = () => names.map(name=>({name,id:'S-'+name,original:'S-'+name,state:'decoded',empty:false}))

test('demo loads its own CSV through normal validation and never attaches it to an upload',async t=>{
  const photo=()=>({ok:true,json:async()=>({preview:'data:image/jpeg;base64,QQ==',wells:data()})})
  const stub=t.mock.method(globalThis,'fetch',async url=>url==='/assets/sample_info.csv' ?
    {ok:true,blob:async()=>new Blob(['sample_id,ecc200_id\nDEMO-001,S-A1'])} : photo())
  const demo=await readDemo()
  const real=await readPlate(new File(['input'],'simulation_real_1.jpg'))
  URL.revokeObjectURL(demo.preview)
  URL.revokeObjectURL(real.preview)
  assert.deepEqual(stub.mock.calls.map(c=>c.arguments[0]),['/assets/sample_info.csv','/api/example','/api/recognize'])
  assert.equal(demo.example,true)
  assert.equal(demo.demoTable.byCode.get('S-A1'),'DEMO-001')
  assert.equal(demo.demoTable.bySample.get('DEMO-001'),'S-A1')
  assert.equal(real.example,false)
  assert.equal(real.demoTable,undefined)
})

test('missing or malformed demo sheets do not start an example recognition', async t=>{
  const responses=[{ok:false},{ok:true,blob:async()=>new Blob(['id\n1'])}]
  const stub=t.mock.method(globalThis,'fetch',async()=>responses.shift())
  await assert.rejects(readDemo(),/示例样本表/)
  await assert.rejects(readDemo(),/ecc200_id/)
  assert.deepEqual(stub.mock.calls.map(c=>c.arguments[0]),['/assets/sample_info.csv','/assets/sample_info.csv'])
})

test('the perspective overlay and the 96 row-major coordinates agree',()=>{
  const corners=[[85,110],[910,135],[845,570],[135,590]]
  const transform=transformation(corners)
  const hits=names.map((id,i)=>{
    const [x,y]=transform.project(i%12,Math.floor(i/12))
    return {x,y,id}
  })
  for(const [i,index] of [0,11,95,84].entries()) {
    assert.ok(Math.hypot(hits[index].x-corners[i][0],hits[index].y-corners[i][1])<1e-6)
  }
  assert.ok(matchHits(hits,transform).every(hit=>hit.name===hit.id && !hit.issue))
})

test('alignment previews flag offset, conflict, duplicate and outside codes',()=>{
  const transform=transformation([[50,50],[1150,50],[1150,750],[50,750]])
  const hits=[50,51,190,250,350,1320,450].map((x,i)=>({x,y:50,id:i===4?'3':String(i)}))
  const result=matchHits(hits,transform)
  assert.deepEqual(result.map(m=>m.issue),['同孔多码','同孔多码','位置偏移','编号重复','编号重复','网格外',''])
  assert.equal(result[5].name,'')
  assert.equal(result[2].name,'A2')
})

test('fixed-camera templates require matching dimensions and well ordered corners',()=>{
  const size={w:4032,h:3024}
  const points=defaultCorners(size)
  assert.equal(templateFor({...size,points},size),points)
  assert.equal(templateFor({...size,points},{h:4032,w:3024}),null)
  assert.equal(templateFor({...size,points:[...points].reverse()},size),null)
  assert.equal(templateFor({...size,points:[[NaN,80],...points.slice(1)]},size),null)
  assert.ok(!validCorners(resizeGrid(points,2),size))
  assert.ok(validCorners(resizeGrid(points,.99),size))
})

test('a failed grid keeps the raw readings and retries only with the rotated original and four points',async t=>{
  const file=new File(['original'],'sparse.jpeg')
  const alignment={hits:[{id:'ABC',x:237,y:307}],corners:[[100,100],[870,100],[870,590],[100,590]]}
  const stub=t.mock.method(globalThis,'fetch',async url=>url.includes('corners=') ?
    {ok:true,json:async()=>({preview:'data:image/jpeg;base64,QQ==',wells:data()})} :
    {ok:false,json:async()=>({code:'grid',alignment})})
  await assert.rejects(readPlate(file,90),{code:'grid',alignment})
  const result=await readPlate(file,90,undefined,alignment.corners)
  URL.revokeObjectURL(result.preview)
  const [url,options]=stub.mock.calls[1].arguments
  assert.equal(options.body,file)
  const query=new URL(url,'http://localhost').searchParams
  assert.equal(query.get('rotation'),'90')
  assert.deepEqual(query.get('corners').split(',').map(Number),alignment.corners.flat())
  assert.ok(!url.includes('ABC'))
})

test('preview and rotation use the original phone file and never submit the thumbnail', async t => {
  const file = new File(['original'], 'phone.HEIF', {type:'image/heif'})
  const signal = new AbortController().signal
  const stub = t.mock.method(globalThis,'fetch', async url => ({
    ok:true, json:async()=>({preview:'data:image/jpeg;base64,QQ==',wells:url==='/api/preview'?undefined:data()})
  }))
  await assert.rejects(requestPhoto('preview',{size:0}),/为空/)
  await assert.rejects(requestPhoto('preview',{size:32*1024**2+1}),/32 MB/)
  const thumbnail = await requestPhoto('preview',file,signal)
  assert.equal(thumbnail.wells, undefined)
  const result = await readPlate(file,270,signal)
  URL.revokeObjectURL(result.preview)
  assert.equal(result.filename, file.name)
  assert.deepEqual(stub.mock.calls.map(c=>c.arguments[0]),['/api/preview','/api/recognize?rotation=270'])
  for(const {arguments:[,opts]} of stub.mock.calls) {
    assert.equal(opts.body,file)
    assert.equal(opts.signal,signal)
    assert.equal(opts.headers['Content-Type'],'application/octet-stream')
  }
})

test('preview errors report the detected format and reason instead of a generic transport error', async t => {
  const file = new File(['bad'], 'phone.jpeg')
  t.mock.method(globalThis,'fetch', async()=>({
    ok:false, json:async()=>({format:'JPEG',code:'incomplete',error:'文件不完整'})
  }))
  await assert.rejects(requestPhoto('preview',file),{format:'JPEG',code:'incomplete',message:'文件不完整'})
})

test('unresolved, duplicate, unsafe, missing or shifted wells cannot be exported', () => {
  const a=data()
  a[1].id=''
  assert.throws(()=>makeFiles(a))
  a[1].id=a[0].id
  assert.equal(classify(a).filter(w=>w.pending).length,2)
  assert.throws(()=>makeFiles(a))
  a[1].id='=BAD()'
  assert.throws(()=>makeFiles(a))
  assert.throws(()=>makeFiles(data().slice(1)))
  assert.throws(()=>makeFiles(data().reverse()))
})

test('both exported files use final values with empty positions retained', () => {
  const a=data()
  a[0].id='0012'
  a[1].empty=true
  a[1].id=''
  a[95].id='编号,"甲"'
  const files=makeFiles(a)
  assert.deepEqual(Object.keys(files),['plate.csv','plate_matrix.csv'])
  const rows=files['plate.csv'].trimEnd().split('\r\n')
  const matrix=files['plate_matrix.csv'].trimEnd().split('\r\n')
  assert.equal(rows.length,97)
  assert.equal(matrix.length,9)
  assert.equal(rows[0],'\uFEFFwell,row,column,ecc200_id')
  assert.equal(rows[2],'A2,A,2,')
  assert.ok(matrix[1].startsWith('A,0012,,S-A3,'))
  assert.equal(rows[96],'H12,H,12,"编号,""甲"""')
  assert.ok(matrix[8].endsWith(',"编号,""甲"""'))
})

const testMapping = () => ({
  name:'sample_info.csv',
  byCode:parseSampleInfo('sample_id,ecc200_id\n'+names.map((w,i)=>'Test_'+i+',S-'+w).reverse().join('\n'))
})

test('optional UTF-8 sample sheet preserves quoted identifiers, BOM, leading zeroes and reordered columns', async()=>{
  const bytes = new TextEncoder().encode('\uFEFF ECC200_ID,备注,Sample_ID\r\n 0012,甲,"编号,""甲"""\r\n\r\n0013,乙,00004\r\n')
  const sheet=await readSampleInfo({name:'sample_info.csv',size:bytes.length,arrayBuffer:async()=>bytes})
  assert.equal(sheet.name,'sample_info.csv')
  assert.deepEqual([...sheet.byCode],[['0012','编号,"甲"'],['0013','00004']])
  assert.deepEqual([...sheet.bySample],[['编号,"甲"','0012'],['00004','0013']])
  await assert.rejects(readSampleInfo({size:1,arrayBuffer:async()=>new Uint8Array([255])}),/UTF-8/)
})

const sheetFrom = text=>readSampleInfo(new Blob(['sample_id,ecc200_id\n'+text]))

test('either field resolves a single exact pair while an unknown ID clears the other field',async()=>{
  const table=await sheetFrom('000A,010\n001B,020')
  const resolve=(field,value)=>resolveDraft(table,[], 'A1',field,value)
  const pair={id:'010',sampleId:'000A',issue:''}
  assert.deepEqual(resolve('sample',' 000A '),pair)
  assert.deepEqual(resolve('ecc200','010'),pair)
  assert.equal(resolve('sample','000a').id,'')
  assert.match(resolve('sample','000a').issue,/Sample ID/)
  assert.equal(resolve('ecc200','10').sampleId,'')
  assert.match(resolve('ecc200','10').issue,/ECC200 ID/)
  assert.deepEqual(resolve('sample',''),{id:'',sampleId:'',issue:''})
  assert.deepEqual(resolveDraft(null,[],'A1','ecc200',' 000 '),{id:'000',sampleId:'',issue:''})
  assert.ok(resolveDraft(null,[],'A1','ecc200','=1').issue)
})

test('unassigned list follows confirmed codes, not candidates, and duplicate entry identifies the other well',async()=>{
  const table=await sheetFrom('X,01\nY,02\nZ,03')
  const wells=[{name:'B1',id:'01'}, {name:'B2',id:'02',original:''}, {name:'B3',id:'',candidates:['03']}]
  assert.deepEqual(remainingSamples(table,wells),[['03','Z']])
  assert.match(resolveDraft(table,wells,'B3','sample','X').issue,/B1/)
  assert.match(resolveDraft(table,wells,'B3','ecc200','02').issue,/B2/)
  assert.equal(resolveDraft(table,wells,'B1','sample','X').issue,'')
  const draft=resolveDraft(table,wells,'B3','sample','Z')
  assert.equal(wells[2].id,'')
  wells[2].id=draft.id
  assert.deepEqual(remainingSamples(table,wells),[])
  wells[1].id=''
  assert.deepEqual(remainingSamples(table,wells),[['02','Y']])
  const replacement=await sheetFrom('W,03')
  assert.equal(resolveDraft(replacement,wells,'B3','ecc200',wells[2].id).sampleId,'W')
  assert.equal(classify(wells)[2].sampleId,'')
})

test('only plain unread positions are eligible for batch marking, even with an incomplete sheet',async()=>{
  const unread={state:'unread',hint:'unknown',id:'',candidates:[]}
  const wells=[{}, {hint:'possible_empty'}, {hint:'possible_label'}, {hint:'code'},
    {state:'single_hit',candidates:['x']}, {candidates:['x']}, {state:'conflict'},
    {state:'ambiguous'}, {state:'duplicate'}, {id:'missing'}, {empty:true}, {hint:'new_hint'}]
    .map((overrides,i)=>({...unread,name:names[i],...overrides}))
  for (const mapping of [null,await sheetFrom('Sample,x')]) {
    const classified=classify(wells,mapping)
    assert.deepEqual(classified.filter(canBatchEmpty).map(w=>w.name),['A1','A2'])
    assert.match(classified[2].issue,/疑似有标签/)
    assert.ok(classified.slice(2,9).every(w=>w.pending))
  }
})

test('invalid sheets do not silently overwrite entries or create unsafe exports',()=>{
  for (const invalid of ['','name,code\nA,1','sample_id,sample_id,ecc200_id\nx,y,z',
    ...['','a,b\nc,b','a,b\na,d','1,','1,2,3',',1','"unclosed,2','=1,2','1,@2'].map(s=>'sample_id,ecc200_id\n'+s)]) {
    assert.throws(()=>parseSampleInfo(invalid),/样本表/)
  }
})

test('the sheet matches by code, sample matrix comes first and both use the same 96 slots',()=>{
  const a=data(), mapping=testMapping()
  a[5].empty=true
  a[5].id=''
  const samples=makeFiles(a,mapping), codes=makeFiles(a,mapping,'ecc200')
  assert.equal(samples['plate.csv'],codes['plate.csv'])
  const detail=samples['plate.csv'].trimEnd().split('\r\n')
  assert.equal(detail[0],'\uFEFFwell,row,column,ecc200_id,sample_id')
  assert.equal(detail.length,97)
  assert.equal(detail[6],'A6,A,6,,')
  const wells=classify(a,mapping)
  for (const [view,files] of [['sample',samples],['ecc200',codes]]) {
    const matrix=files['plate_matrix.csv'].trimEnd().split('\r\n').slice(1).map(r=>r.split(',').slice(1))
    assert.equal(matrix.length,8)
    for (const [i,w] of wells.entries()) {
      const expect=i===5?'':view==='sample'?'Test_'+i:'S-'+w.name
      assert.equal(matrixValue(w,view),expect)
      assert.equal(matrix[Math.floor(i/12)][i%12],expect)
    }
  }
})

test('changes rematch live and removing a sheet retains manual codes, not old sample IDs',()=>{
  const a=data(), mapping=testMapping()
  a[0].id='corrected'
  const w=classify(a,mapping)[0]
  assert.equal(w.pending,true)
  assert.equal(w.sampleId,'')
  assert.equal(matrixValue(w,'sample'),'')
  assert.equal(matrixValue(w,'ecc200'),'corrected')
  assert.throws(()=>makeFiles(a,mapping))
  assert.throws(()=>makeFiles(a,mapping,'ecc200'))
  assert.throws(()=>makeFiles(a,null,'sample'))
  mapping.byCode.set('corrected','new_sample')
  const rematched=classify(a,mapping)
  assert.equal(rematched[0].sampleId,'new_sample')
  assert.equal(rematched[0].kind,'manual')
  assert.ok(makeFiles(rematched,mapping)['plate.csv'].includes('A1,A,1,corrected,new_sample'))
  assert.equal(classify(rematched)[0].sampleId,'')
  assert.ok(makeFiles(rematched)['plate_matrix.csv'].includes('A,corrected,S-A2'))
  a[0].id=a[1].id
  assert.throws(()=>makeFiles(a,mapping))
})

function unresolved() {
  const a=data()
  Object.assign(a[60],{original:'',id:'',state:'unread',hint:'possible_label',candidates:[]})
  Object.assign(a[93],{original:'',id:'',state:'single_hit',candidates:['S-H10']})
  return a
}
test('partial assignments remain available and conflicts require positive confirmation',()=>{
  const mapping=testMapping(), raw=unresolved(), ws=classify(raw,mapping)
  const draft=draftAssignment(ws,mapping,{},'F1','S-H10')
  const changes=prepareAssignments(ws,mapping,draft.edits)
  assert.match(changes[0].warning,/H10/)
  assert.throws(()=>commitAssignments(raw,changes,false),/核对/)
  const partial=commitAssignments(raw,changes,true)
  assert.throws(()=>makeFiles(partial,mapping))
  assert.deepEqual(jointPool(mapping,classify(partial,mapping)),jointPool(mapping,ws))
  assert.equal(raw[60].id,'')
  const move=draftAssignment(ws,mapping,draft.edits,'H10','S-H10')
  assert.match(move.prompt,/移至/)
  assert.equal(move.edits.F1.id,'')
  assert.equal(draft.edits.F1.id,'S-H10')
})
test('reverse two saved choices atomically, preserve provenance and keep group members editable',()=>{
  const mapping=testMapping(), raw=unresolved(), ws=classify(raw,mapping)
  const a=draftAssignment(ws,mapping,{},'F1','S-H10')
  const b=draftAssignment(ws,mapping,a.edits,'H10','S-F1')
  const wrong=prepareAssignments(ws,mapping,b.edits)
  assert.ok(wrong.every(w=>w.warning))
  const saved=commitAssignments(raw,wrong,true)
  const reopened=classify(saved,mapping)
  assert.equal(jointWells(reopened).length,2)
  const swap=draftAssignment(reopened,mapping,{},'F1','S-F1')
  assert.match(swap.prompt,/交换/)
  const fixed=prepareAssignments(reopened,mapping,swap.edits)
  assert.deepEqual(fixed.map(w=>w.source),['排除推断','候选匹配'])
  assert.ok(fixed.every(w=>!w.warning))
  assert.throws(()=>commitAssignments(saved,fixed,false))
  const result=commitAssignments(saved,fixed,true)
  assert.ok(makeFiles(result,mapping)['plate.csv'].includes('F1,F,1,S-F1,Test_60'))
  assert.equal(saved[60].id,'S-H10')
  const deferred=prepareAssignments(classify(result,mapping),mapping,{F1:{id:''}})
  assert.throws(()=>makeFiles(commitAssignments(result,deferred,false),mapping))
})
test('no guessed sample, cross-group move, unknown ID or duplicate can escape validation',()=>{
  const mapping=testMapping(), ws=classify(unresolved(),mapping)
  assert.deepEqual(prepareAssignments(ws,mapping,{}),[])
  assert.throws(()=>draftAssignment(ws,mapping,{},'F1','S-A1'))
  assert.throws(()=>prepareAssignments(ws,mapping,{A1:{id:''}}))
  assert.throws(()=>prepareAssignments(ws,mapping,{F1:{id:'?'}}))
  assert.throws(()=>prepareAssignments(ws,mapping,{F1:{id:'S-F1'},H10:{id:'S-F1'}}))
  const first=draftAssignment(ws,mapping,{},'H10','S-H10')
  const second=draftAssignment(ws,mapping,first.edits,'F1','S-F1')
  assert.equal(prepareAssignments(ws,mapping,second.edits)[0].source,'排除推断')
  assert.equal(assess(ws,ws[93],'S-H10').source,'候选匹配')
  assert.match(assess(ws,ws[93],'S-F1').warning,/原图/)
})
test('same direction and 180 degree supplements preserve original well coordinates and require review',()=>{
  const primary={wells:unresolved()}
  for(const flipped of [false,true]) {
    const extra={wells:data().map((w,i)=>({...w,name:names[flipped?95-i:i]}))}
    if(flipped) extra.wells.reverse()
    const aligned=comparePhotos(primary,extra)
    assert.equal(aligned.matches,94)
    assert.equal(aligned.flipped,flipped)
    assert.equal(aligned.wells[60].name,flipped?'C12':'F1')
    const photo=withSupplement(primary,aligned)
    assert.equal(photo.wells[60].name,'F1')
    assert.equal(photo.wells[60].id,'')
    assert.equal(photo.wells[60].extra.original,'S-F1')
    assert.throws(()=>makeFiles(photo.wells))
    const mapping=testMapping()
    const changes=prepareAssignments(classify(photo.wells,mapping),mapping,{F1:{id:'S-F1'},H10:{id:'S-H10'}})
    assert.ok(changes.every(w=>w.source==='补拍识别' && !w.warning))
    assert.deepEqual(makeFiles(commitAssignments(photo.wells,changes,false),mapping),makeFiles(data(),mapping))
    assert.equal(primary.wells[60].extra,undefined)
  }
})
test('reject sparse, concentrated, displaced, different or incomplete plates even after manual changes',()=>{
  const primary={wells:unresolved()}
  const sparse=data().map((w,i)=>({...w,original:i<7?w.original:''}))
  assert.throws(()=>comparePhotos(primary,{wells:sparse}),/太少/)
  const concentrated=data().map((w,i)=>({...w,original:i<24?w.original:''}))
  assert.throws(()=>comparePhotos(primary,{wells:concentrated}),/集中/)
  const shifted=data()
  shifted[1].original='S-A3'
  shifted[2].original='S-A2'
  assert.throws(()=>comparePhotos(primary,{wells:shifted}),/位置不一致/)
  const different=data()
  different[24].original='other'
  primary.wells[24].id='other'
  assert.throws(()=>comparePhotos(primary,{wells:different}),/C1/)
  assert.throws(()=>comparePhotos(primary,{wells:data().slice(1)}),/不完整/)
  assert.throws(()=>comparePhotos(primary,{wells:data().reverse()}),/顺序/)
})
test('supplemental evidence reopens a wrong manual ID and a confirmed empty without overwriting either',()=>{
  const primary={wells:unresolved()}
  Object.assign(primary.wells[60],{id:'S-H10'})
  Object.assign(primary.wells[93],{empty:true})
  const photo=withSupplement(primary,comparePhotos(primary,{wells:data()}))
  const rows=classify(photo.wells)
  assert.equal(rows[60].id,'S-H10')
  assert.equal(rows[93].empty,true)
  assert.equal(rows.filter(w=>w.pending).length,2)
  assert.throws(()=>makeFiles(rows))
  const keep=prepareAssignments(rows,testMapping(),{H10:{id:'',keep:true}})
  assert.throws(()=>commitAssignments(photo.wells,keep,false))
  const next=commitAssignments(photo.wells,keep,true)
  assert.equal(next[93].empty,true)
  assert.equal(classify(next)[93].pending,false)
  assert.throws(()=>makeFiles(next))
})
test('a new hint prevents batch empty and a code in another position reopens an existing choice',()=>{
  const primary={wells:unresolved()}
  Object.assign(primary.wells[60],{id:'S-H10'})
  const second=unresolved()
  Object.assign(second[60],{hint:'unknown'})
  second[93]=data()[93]
  const result=withSupplement(primary,comparePhotos(primary,{wells:second}))
  assert.match(result.wells[60].recheck,/H10/)
  const blank={state:'unread',hint:'unknown',pending:true,id:''}
  assert.ok(canBatchEmpty(blank))
  assert.ok(!canBatchEmpty({...blank,extra:{...blank,hint:'possible_label'}}))
  assert.ok(!canBatchEmpty({...blank,extra:second[93]}))
})

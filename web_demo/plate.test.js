import { test } from 'node:test'
import assert from 'node:assert/strict'
import { names, makeFiles, classify, parseSampleInfo, readSampleInfo, matrixValue } from './src/plate.js'

const data = () => names.map(name=>({name,id:'S-'+name,original:'S-'+name,state:'decoded',empty:false}))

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
  await assert.rejects(readSampleInfo({size:1,arrayBuffer:async()=>new Uint8Array([255])}),/UTF-8/)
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

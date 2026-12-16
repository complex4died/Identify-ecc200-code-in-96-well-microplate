import { parse } from 'csv-parse/browser/esm/sync'

export const rows = [...'ABCDEFGH']
export const names = rows.flatMap(row => Array.from({length:12},(_,i) => row + (i+1)))
export const labels = { decoded:'直接识别', recovered:'增强识别', pending:'待复核', manual:'已修改', empty:'空孔', conflict:'异常' }
export const issues = { ambiguous:'位置偏移', conflict:'同一孔位有多个候选', duplicate:'编号重复', single_hit:'仅一次读出', unread:'未读出编号' }

const unsafe = value => /^\s*[=+@-]|[\u0000-\u001f\u007f]/.test(value)

export function parseSampleInfo(text) {
  let records
  try {
    records = parse(text, { bom:true, trim:true, skip_empty_lines:true })
  } catch (e) {
    throw new Error('样本表第 ' + (e.lines || 1) + ' 行附近的 CSV 格式有误，请检查逗号、引号和列数。')
  }
  const headers = (records.shift() || []).map(h=>h.trim().toLowerCase())
  const [codeIndex,sampleIndex] = ['ecc200_id','sample_id'].map(key=>{
    if (!headers.includes(key) || headers.indexOf(key)!==headers.lastIndexOf(key))
      throw new Error('样本表必须含有 ecc200_id 和 sample_id 两列，列名不能重复。')
    return headers.indexOf(key)
  })
  const byCode = new Map(), samples = new Set()
  for (const [i,row] of records.entries()) {
    if (row.every(value=>!value.trim())) continue
    const code = row[codeIndex].trim(), sample = row[sampleIndex].trim()
    const location = '样本表第 ' + (i+1) + ' 条记录'
    if (!code || !sample) throw new Error(location + ' 缺少管码或样本编号。')
    if (unsafe(code) || unsafe(sample)) throw new Error(location + ' 的编号含不支持的起始符或控制字符。')
    if (byCode.has(code)) throw new Error(location + ' 的 ECC200 ID 重复了，请核对 ' + code + '。')
    if (samples.has(sample)) throw new Error(location + ' 的 Sample ID 重复了，请核对 ' + sample + '。')
    byCode.set(code,sample)
    samples.add(sample)
  }
  if (!byCode.size) throw new Error('样本表没有有效的对应记录。')
  return byCode
}

export async function readSampleInfo(file) {
  if (file.size > 5*1024*1024) throw new Error('样本表不能超过 5 MB。')
  const bytes = await file.arrayBuffer()
  let text
  try { text = new TextDecoder('utf-8',{fatal:true}).decode(bytes) }
  catch { throw new Error('请将样本表另存为 CSV UTF-8 后重新导入。') }
  const byCode = parseSampleInfo(text)
  const bySample = new Map()
  for (const [code,sample] of byCode) bySample.set(sample,code)
  return { name:file.name, byCode, bySample }
}

export const demoSheetUrl = '/assets/sample_info.csv'

export async function readDemo() {
  const response = await fetch(demoSheetUrl)
  if (!response.ok) throw new Error('示例样本表加载失败，请重试。')
  const table = await readSampleInfo(new File([await response.blob()], 'sample_info.csv'))
  const photo = await readPlate()
  return { ...photo, demoTable:table }
}

// Only the last field edited is a draft. Store the code alone on confirmation.
export function resolveDraft(mapping, wells, current, field, value) {
  const text = value.trim()
  const id = field==='sample' ? mapping?.bySample.get(text) || '' : text
  const sampleId = field==='sample' ? text : mapping?.byCode.get(id) || ''
  let issue = ''
  if (text && mapping && (!id || !sampleId)) {
    issue = '样本表中找不到此 '+(field==='sample'?'Sample ID':'ECC200 ID')+'，请核对编号。'
  } else if (id) {
    const owner = wells.find(w=>w.name!==current && !w.empty && w.id===id)
    if (owner) issue = '该编号已在 '+owner.name+' 使用，请先核对。'
    else if (unsafe(id)) issue = '编号含不支持的起始符或控制字符'
  }
  return {id,sampleId,issue}
}

export function remainingSamples(mapping,wells) {
  const used = new Set(wells.filter(w=>!w.empty && w.id).map(w=>w.id))
  return [...mapping.byCode].filter(([code])=>!used.has(code))
}

export function canBatchEmpty(w) {
  return w.pending && !w.id && !w.empty && w.state==='unread' &&
    (!w.extra || (w.extra.state==='unread' && ['unknown','possible_empty'].includes(w.extra.hint) &&
      !w.extra.original && !w.extra.candidates?.some(Boolean))) &&
    ['unknown','possible_empty'].includes(w.hint) && !w.candidates?.some(Boolean)
}

export function classify(wells, mapping=null) {
  const counts = new Map()
  for (const w of wells) {
    if (!w.empty && w.id) counts.set(w.id, (counts.get(w.id) || 0) + 1)
  }
  return wells.map(w => {
    let state, issue = ''
    const sampleId = !w.empty && w.id ? mapping?.byCode.get(w.id) || '' : ''
    if (w.empty) state = 'empty'
    else if (w.id) {
      if (counts.get(w.id) > 1) issue = '编号重复'
      else if (unsafe(w.id)) issue = '编号含不支持的起始符或控制字符'
      else if (mapping && !sampleId) issue = '样本表未匹配，请核对管码或更换样本表'
      state = issue ? 'conflict' : w.id === w.original ? w.state : 'manual'
    } else {
      state = ['conflict', 'duplicate', 'ambiguous'].includes(w.state) ? 'conflict' : 'pending'
      issue = issues[w.state] || '未填写编号'
      if (w.state==='unread' && w.hint==='possible_label') issue = '疑似有标签，未读出管码'
      if(w.extra?.original) issue='补拍读到管码，请确认'
      else if(w.extra?.candidates?.some(Boolean)) issue='补拍有候选管码，请核对'
      else if(w.extra?.hint==='possible_label' && w.state==='unread') issue='补拍疑似有标签，请核对'
    }
    if(w.recheck) {
      issue = [issue,w.recheck].filter(Boolean).join('。')
      state = 'conflict'
    }
    return { ...w, sampleId, kind:state, issue, pending:!!issue }
  })
}

function csvLine(values) {
  return values.map(value => {
    const s = String(value)
    return /[,"\n\r]/.test(s) ? '"' + s.replaceAll('"', '""') + '"' : s
  }).join(',')
}

export function matrixValue(well, view) {
  return view==='sample' ? well.sampleId : well.id
}

export function makeFiles(wells, mapping=null, view=mapping?'sample':'ecc200') {
  if (view!=='ecc200' && !(view==='sample' && mapping)) throw new Error('请先导入样本表。')
  const detail = [['well','row','column','ecc200_id']]
  if (mapping) detail[0].push('sample_id')
  const matrix = [['', ...Array.from({length:12}, (_,i) => i+1)]]
  if (wells.length !== 96) throw new Error('孔位数量不完整。')
  classify(wells,mapping).forEach((w,i) => {
    if (w.name !== names[i] || w.pending || (w.empty && w.id)) throw new Error('请先复核全部孔位。')
    const r = Math.floor(i / 12), c = i % 12 + 1
    detail.push(mapping ? [w.name, rows[r], c, w.id, w.sampleId] : [w.name, rows[r], c, w.id])
    if (c === 1) matrix.push([rows[r]])
    matrix[r+1].push(matrixValue(w,view))
  })
  const csv = table => '\uFEFF' + table.map(csvLine).join('\r\n') + '\r\n'
  return { 'plate.csv':csv(detail), 'plate_matrix.csv':csv(matrix) }
}

export async function requestPhoto(endpoint, file, signal) {
  if (file && file.size > 32 * 1024 * 1024) throw new Error('单张照片不能超过 32 MB。')
  if (file?.size === 0) throw new Error('照片内容为空，请下载原图后重新选择。')
  const response = await fetch('/api/'+endpoint,
    file ? {method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file, signal} : {signal})
  const data = await response.json()
  if (!response.ok) {
    const error = new Error(data.error || '读取失败，请检查图片。')
    error.format = data.format
    error.code = data.code
    if(data.code==='grid') error.alignment = data.alignment
    throw error
  }
  return data
}

export async function readPlate(file, rotation=0, signal, corners=null) {
  const params=new URLSearchParams()
  if(rotation) params.set('rotation',rotation)
  if(corners) params.set('corners',corners.flat().map(n=>n.toFixed(3)).join(','))
  const endpoint='recognize'+(params.toString()?'?'+params:'')
  const data = await requestPhoto(file ? endpoint : 'example', file, signal)
  if (data.wells.length !== 96 || data.wells.some((w,i)=>w.name!==names[i])) throw new Error('网格不完整，请重拍。')
  const binary = atob(data.preview.split(',')[1])
  const jpg = new Uint8Array(binary.length)
  for(let i=0;i<binary.length;i++) jpg[i]=binary.charCodeAt(i)
  const preview = URL.createObjectURL(new Blob([jpg],{type:'image/jpeg'}))
  return { ...data, preview, filename:file?.name || 'simulation_real_1.jpg', example:!file,
    wells: data.wells.map(w => ({...w, original:w.id, empty:false})) }
}

import { canBatchEmpty, names, remainingSamples, resolveDraft } from './plate.js'

export function clues(w) {
  return [...new Set([w.original, ...(w.candidates || [])].filter(Boolean))]
}

export function jointWells(wells) {
  return wells.filter(w=>w.pending || w.kind==='manual')
    .sort((a,b)=>Number(canBatchEmpty(a))-Number(canBatchEmpty(b)))
}

// Candidates for the group include already allocated manual entries. A reliable
// reading outside this group is never silently moved out of its well.
export function jointPool(mapping, wells) {
  const editable=new Set(jointWells(wells).map(w=>w.name))
  return remainingSamples(mapping,wells.filter(w=>!editable.has(w.name)))
}

export function assess(wells, well, id, inferred=false) {
  if(!id) return {source:'暂不分配',warning:''}
  const first=clues(well), second=well.extra ? clues(well.extra) : []
  const warnings=[]
  for(const [title,values] of [['原图',first],['补拍',second]]) {
    if(values.length && (!values.includes(id) || values.length>1))
      warnings.push(title+'线索为 '+values.join('、'))
  }
  const other=wells.filter(w=>w.name!==well.name &&
    (clues(w).includes(id) || (w.extra && clues(w.extra).includes(id))))
  if(other.length) warnings.push(other.map(w=>w.name).join('、')+' 也读到 '+id)
  const source=well.extra?.original===id ? '补拍识别' :
    first.includes(id) || second.includes(id) ? '候选匹配' :
    inferred ? '排除推断' : '人工指定'
  return {source,warning:warnings.join('。')}
}

export function draftAssignment(wells, mapping, edits, name, id) {
  const group=jointWells(wells)
  const target=group.find(w=>w.name===name)
  if(!target) throw new Error('此孔不在本次联合复核中。')
  const value=w=>edits[w.name]?.id ?? w.id
  const owner=id && group.find(w=>w.name!==name && value(w)===id)
  const current=value(target)
  if(current===id) return {edits,prompt:''}
  if(id && !jointPool(mapping,wells).some(([code])=>code===id))
    throw new Error('该编号无法在本组分配，请核对样本表和其他孔位。')
  const next={...edits}
  const free=remainingSamples(mapping,wells.map(w=>({...w,id:value(w),empty:false})))
  const inferred=w=>edits[w.name]?.inferred ?? w.source==='排除推断'
  next[name]={id,inferred:owner ? inferred(owner) : !current && free.length===1 && free[0][0]===id}
  if(owner) next[owner.name]={id:current,inferred:inferred(target)}
  const prompt=!owner ? '' : current ?
    '该样本已分配至 '+owner.name+'。确定交换 '+name+' 和 '+owner.name+' 的分配吗？' :
    '该样本已分配至 '+owner.name+'。确定移至 '+name+'，让 '+owner.name+' 暂不分配吗？'
  return {edits:next,prompt}
}

// Validate the whole proposal against its final positions, including swaps.
// The caller commits a new array only after the reviewer's confirmation.
export function prepareAssignments(wells, mapping, edits) {
  const editable=new Set(jointWells(wells).map(w=>w.name))
  const rows=wells.map(w=>{
    const edit=edits[w.name]
    if(!edit) return w
    if(!editable.has(w.name)) throw new Error('不能改动组外孔位 '+w.name)
    if(edit.id===w.id) {
      if(edit.keep && w.recheck) return {...w,warning:w.recheck,recheck:''}
      return w
    }
    const {source,warning}=assess(wells,w,edit.id,edit.inferred)
    return {...w,id:edit.id,empty:false,source,warning,recheck:''}
  })
  const changes=rows.filter((w,i)=>w!==wells[i])
  for(const w of changes) {
    if(!w.id) continue
    const {issue}=resolveDraft(mapping,rows,w.name,'ecc200',w.id)
    if(issue) throw new Error(w.name+' '+issue)
  }
  return changes
}

export function commitAssignments(raw, changes, acknowledged) {
  if(!acknowledged && changes.some(w=>w.warning || w.source==='排除推断'))
    throw new Error('请再次核对识别冲突或排除推断的孔位。')
  return raw.map(w=>{
    const update=changes.find(item=>item.name===w.name)
    if(!update) return w
    const {id,source,warning,empty}=update
    return {...w,id,source,warning,empty,recheck:''}
  })
}

// Align using only unique, unedited machine readings from the two photos.
// A shared tube in two different positions invalidates the entire alignment.
function anchors(wells) {
  const map=new Map()
  for(const [i,w] of wells.entries()) {
    if(w.original && ['decoded','recovered'].includes(w.state))
      map.set(w.original,map.has(w.original) ? null : i)
  }
  return map
}
export function comparePhotos(primary, extra) {
  if([primary,extra].some(p=>p.wells.length!==96 || p.wells.some((w,i)=>w.name!==names[i])))
    throw new Error('照片孔位不完整或顺序异常，无法比对。')
  const a=anchors(primary.wells), b=anchors(extra.wells)
  const common=[...a].filter(([id,i])=>i!=null && b.get(id)!=null)
  const rows=new Set(common.map(([,i])=>Math.floor(i/12)))
  const cols=new Set(common.map(([,i])=>i%12))
  if(common.length<8 || rows.size<3 || cols.size<4)
    throw new Error('两张照片中共同读出的管码太少或过于集中，无法确认方向。请补拍清晰的整板照片。')
  const flipped=common.every(([id,i])=>b.get(id)===95-i)
  if(!flipped && !common.every(([id,i])=>b.get(id)===i))
    throw new Error('同一管码在两张照片中的位置不一致。请检查孔板、方向和样本位置后重拍。')
  const aligned=flipped ? [...extra.wells].reverse() : extra.wells
  const conflicts=primary.wells.filter((w,i)=>w.original && aligned[i].original && w.original!==aligned[i].original)
  if(conflicts.length) throw new Error('两张照片在 '+conflicts.map(w=>w.name).join('、')+' 的识别结果冲突，已停止合并。请核对实物。')
  return {...extra,wells:aligned,flipped,matches:common.length}
}

export function withSupplement(primary, supplement) {
  const positions=new Map()
  for(const [i,w] of supplement.wells.entries()) {
    if(w.original) positions.set(w.original,i)
  }
  const wells=primary.wells.map((w,i)=>{
    const extra=supplement.wells[i]
    const codes=clues(extra)
    const conflict=w.empty ? codes.length || extra.hint==='possible_label' :
      w.id && codes.some(code=>code!==w.id)
    const elsewhere=w.id && positions.has(w.id) && positions.get(w.id)!==i
    let recheck=w.recheck || ''
    if(elsewhere) recheck='补拍在 '+names[positions.get(w.id)]+' 读到该编号，请再次核对'
    else if(conflict) recheck='补拍与原先'+(w.empty?'空孔判断':'编号')+'不符，请再次核对'
    return {...w,extra,recheck}
  })
  return {...primary,supplement,wells}
}

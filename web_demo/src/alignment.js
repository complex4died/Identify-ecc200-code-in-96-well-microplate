import { names } from './plate.js'

export const cornerNames = ['A1','A12','H12','H1']

export function defaultCorners({w,h}) {
  const x = Math.min(.40*w,.69*h)
  const y = x*.56
  return [[-x,-y],[x,-y],[x,y],[-x,y]].map(([dx,dy])=>[w/2+dx,h/2+dy])
}

export function validCorners(points,{w,h}) {
  if(!Array.isArray(points) || points.length!==4 || !points.every(p=>Array.isArray(p) && p.length===2 &&
    p.every(Number.isFinite) && p[0]>=0 && p[0]<w && p[1]>=0 && p[1]<h)) return false
  const pitch = []
  for(let i=0;i<4;i++) {
    const [x,y] = points[i], [u,v] = points[(i+1)%4]
    const along = (i<2 ? 1 : -1)*(i%2 ? v-y : u-x)
    if(along<=0 || Math.abs(i%2 ? u-x : v-y)>.65*along) return false
    pitch.push(Math.hypot(u-x,v-y)/(i%2 ? 7 : 11))
  }
  return Math.min(...pitch)>=8 && Math.max(...pitch)<=2*Math.min(...pitch)
}

// Unit square to the four corner well centres. The backend uses the same
// projective transform on the full-resolution, EXIF-corrected, rotated image.
export function transformation([[x0,y0],[x1,y1],[x2,y2],[x3,y3]]) {
  const dx=x0-x1+x2-x3, dy=y0-y1+y2-y3
  const det=(x1-x2)*(y3-y2)-(x3-x2)*(y1-y2)
  const g=(dx*(y3-y2)-dy*(x3-x2))/det
  const h=(dy*(x1-x2)-dx*(y1-y2))/det
  const a=x1*(1+g)-x0, b=x3*(1+h)-x0, c=y1*(1+g)-y0, d=y3*(1+h)-y0
  return {
    project(col,row) {
      const u=col/11,v=row/7,z=g*u+h*v+1
      return [(a*u+b*v+x0)/z,(c*u+d*v+y0)/z]
    },
    locate(x,y) {
      const p=a-g*x,q=b-h*x,r=c-g*y,s=d-h*y
      const z=p*s-q*r
      return [11*((x-x0)*s-(y-y0)*q)/z,7*((y-y0)*p-(x-x0)*r)/z]
    }
  }
}

export function matchHits(hits, transform) {
  const cells=new Map(), ids=new Map()
  const rows=hits.map(hit=>{
    const [x,y]=transform.locate(hit.x,hit.y)
    const col=Math.round(x), row=Math.round(y)
    const name=col>=0 && col<12 && row>=0 && row<8 ? names[row*12+col] : ''
    if(name) {
      cells.set(name,(cells.get(name)||0)+1)
      ids.set(hit.id,(ids.get(hit.id)||0)+1)
    }
    const issue=!name ? '网格外' : Math.max(Math.abs(x-col),Math.abs(y-row))>.35 ? '位置偏移' : ''
    return {...hit,name,issue}
  })
  for(const row of rows) {
    if(row.name && cells.get(row.name)>1) row.issue='同孔多码'
    else if(row.name && (!row.id || ids.get(row.id)>1)) row.issue=row.id?'编号重复':'无编号'
  }
  return rows
}

export function resizeGrid(points, scale) {
  const [cx,cy]=transformation(points).project(5.5,3.5)
  return points.map(([x,y])=>[cx+(x-cx)*scale,cy+(y-cy)*scale])
}

export function templateFor(value,size) {
  return value && value.w===size.w && value.h===size.h && validCorners(value.points,size) ? value.points : null
}

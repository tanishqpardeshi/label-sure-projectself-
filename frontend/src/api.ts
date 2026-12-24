export const CATEGORIES = ['Food', 'Beverages', 'Personal care', 'Household', 'Cosmetics', 'Electronics', 'Other', 'Unknown']
export const ORIGINS = ['domestic', 'imported', 'unknown']
export const DISCLAIMER = 'Preliminary screening of selected label declarations only. This report does not certify compliance, provide legal advice, impose penalties or replace an authorised review.'
export const DEMO = 'DEMO RULES — illustrative checks only'

export type Role = 'manufacturer' | 'inspector' | 'maintainer' | 'consumer'
export const roleNames:Record<Role,string>={
  manufacturer:'Manufacturer',inspector:'Legal Metrology Inspector',maintainer:'Administrator',consumer:'Consumer'
}
export const PERSPECTIVES = [
  'Manufacturer','MSME','Consumer','Legal Metrology Inspector','Administrator',
  'Importer','Packer','E-commerce seller','Grievance officer'
]
export interface User {
  id: string; email: string; name: string; role: Role
  prefs: Record<'assignment' | 'batch' | 'review' | 'rules', boolean>
}
export type Recovery = {method:string; reason:string; original_text:string; original_confidence:number|null; candidate_text:string; candidate_confidence:number|null; adopted:boolean; conflict?:boolean; agreement?:boolean}
export type Region = {id: string; image_id: string; text: string; box:[number,number,number,number]; confidence: number|null; raw_text?:string; script?:string; engine?:string; engine_version?:string; recovery?:Recovery}
export type Field = {key:string; label:string; raw:string; value:string; unit:string; confidence:number|null; region_ids:string[]; issue:string; source:'ocr'|'reviewer'; details?:Record<string,any>}
export type Context = {category:string; origin:string; jurisdiction:string; date:string; exception:string; region:string; [key: string]:any}
export type ImageAsset = {id:string; panel:string; filename:string; status:string; metadata:Record<string,any>}
export interface Analysis {
  id:string; owner_id:string; assigned_id:string|null; kind:string; name:string; context:Context
  created_at:string; updated_at:string; status:'draft'|'queued'|'processing'|'completed'|'failed'|'cancelled'
  error:string; version:number|null; needs_review:boolean; outcome:string; parent_id:string|null
  images:ImageAsset[]; stage:string; snapshot:any; [key: string]:any
}
export function go(page:string,id?:string) {
  location.hash = page.replace(/^#?\/?/,'') + (id ? '/' + encodeURIComponent(id) : '')
}
export class ApiError extends Error {
  status: number
  constructor(status:number, message:string) {super(message);this.status=status}
}
const rawApiBase = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '')
export const API_BASE = rawApiBase.replace(/\/api(?:\/v1)?$/, '')
export function apiUrl(path:string):string {
  if (/^https?:\/\//i.test(path)) return path
  const normalized = path.startsWith('/api/')
    ? path
    : path === '/api'
      ? '/api'
      : '/api/' + path.replace(/^\/+/, '')
  return API_BASE + normalized
}
export async function api<T=any>(path:string, options:RequestInit={}):Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type','application/json')
  headers.set('X-LabelSure','1')
  const endpoint = apiUrl(path)
  const isAuthPath = endpoint.endsWith('/api/login') || endpoint.endsWith('/api/demo')
  let response:Response
  try {
    response = await fetch(endpoint, {...options, headers, credentials:'same-origin',cache:'no-store'})
  } catch (error) {
    if(options.signal?.aborted) throw error
    throw new ApiError(0,'Connection lost. Check your network and retry.')
  }
  if (response.status===204) return undefined as T
  const payload = await response.json().catch(()=>null)
  if(!response.ok){
    if (response.status===401 && !isAuthPath) window.dispatchEvent(new Event('session-expired'))
    const detail = payload?.detail || payload?.message || payload?.error
    const message = typeof detail==='string' ? detail
      : Array.isArray(detail) ? detail.map(item=>item.msg).join(' · ')
      : detail?.message || 'Request failed ('+response.status+'). Please retry.'
    throw new ApiError(response.status, message)
  }
  if(payload===null) throw new ApiError(502,'The service did not return a result. Try again.')
  return payload as T
}
export function post<T=any>(path:string,data?:unknown) {
  return api<T>(path,{method:'POST',body: data instanceof FormData?data:JSON.stringify(data??{})})
}

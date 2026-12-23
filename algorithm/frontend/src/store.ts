import { computed, reactive, ref } from 'vue'

export interface Equipment {
  model: string; manufacturer: string; commissioned_on: string; remarks: string
  id: number
  version?: string
  equipment_no: string
  name: string
  highway: string
  equipment_type: string
  system_category: string
  location: string
  status: string
}
export interface HistoryRow {
  id: number
  version?: string
  equipment_id: number
  maintained_at: string
  operator: string
  kind: string
  content: string
  result: string
}
interface Signal<T extends unknown[]> {
  connect(callback: (...args: T) => void): void
}
interface Desktop {
  report: Signal<[string,string]>
  snapshot: Signal<[string]>
  status: Signal<[string, string]>
  completed: Signal<[string, number, number]>
  ready(): void
  sync(): void
  submit(command: string, payload: string): void
  reply: Signal<[string, string]>
}
declare global {
  interface Window {
    qt?: { webChannelTransport: object }
    QWebChannel: new (transport: object, ready: (c: {objects: {desktop: Desktop}}) => void) => void
  }
}

export interface Member {
  id:number;username:string;real_name:string;department:string;role:string;is_active:boolean;last_login:string;version:string
}
interface Entry {id:number;actor:string;action:string;target:string;description:string;created_at:string}
export const reports = reactive({users:[] as Member[],logs:[] as Entry[],total:0})
export const roles:Record<string,string>={admin:'管理员',maintainer:'维护人员',viewer:'普通用户'}
export const data = reactive({
  equipment: [] as Equipment[], history: [] as HistoryRow[],
  user: null as null | {id:number;username:string;real_name:string;role:string;department:string;email:string},
  remote: true, revision: 0, status: '正在连接', detail: '', notice: ''
})
export const filters = reactive({
  system:'', state:'', start:'', end:'', task:'', query: '', field: 'name', highway: '', kind: '', owner: 0, road: '', category: '',
  sort: 'equipment_no' as 'equipment_no' | 'name', desc: false, latest: true
})
export const byId = computed(() => new Map(data.equipment.map(d => [d.id, d])))
export const roads = computed(() => [...new Set(data.equipment.map(d => d.highway))].sort())
export const kinds = computed(() => [...new Set(data.equipment.map(d => d.equipment_type))].sort())
export const online = computed(() => data.status.startsWith('已同步') || !data.remote)
export const syncing = ref(false)
let desktop: Desktop | undefined
let timer = 0

export function notify(text: string) {
  data.notice = text
  clearTimeout(timer)
  timer = window.setTimeout(() => data.notice = '', 2200)
}
export function connect() {
  if (!window.qt) {
    data.status = '浏览器预览'
    data.detail = '从 Python 桌面入口启动以连接数据'
    return
  }
  const script = document.createElement('script')
  script.src = 'qrc:///qtwebchannel/qwebchannel.js'
  script.onload = () => new window.QWebChannel(window.qt!.webChannelTransport, channel => {
    desktop = channel.objects.desktop
    desktop.reply.connect((cmd,error) => {
      busy.value = false
      resolveReply?.(error)
      resolveReply = undefined
    })
    desktop.report.connect((cmd,raw)=>{
      if(data.user?.role!=='admin') return
      const report=JSON.parse(raw)
      if(cmd==='users') reports.users=report
      else {reports.logs=report.rows;reports.total=report.total}
    })
    desktop.snapshot.connect(raw => {
      const previous=data.user
      Object.assign(data, JSON.parse(raw))
      if(data.user?.role!=='admin') Object.assign(reports,{users:[],logs:[],total:0})
      if(previous && !data.user) {
        Object.assign(filters,{owner:0,road:'',category:'',field:'name',sort:'equipment_no',desc:false,latest:true})
        data.notice=''
      }
      if(previous && data.user && previous.role!==data.user.role) {
        drawer.value=null
        notify('当前权限已更新为'+roles[data.user.role])
      }
      if (!byId.value.has(filters.owner)) filters.owner = data.equipment[0]?.id ?? 0
      if (!roads.value.includes(filters.road)) filters.road = roads.value[0] ?? ''
      if (!kinds.value.includes(filters.category)) filters.category = ''
    })
    desktop.status.connect((status, detail) => { syncing.value=false; Object.assign(data, { status, detail }) })
    desktop.completed.connect((cmd, id, owner) => {
      if (!owner && cmd === 'edit') {
        reset()
        filters.owner = id
      }
      notify(cmd === 'delete' ? '记录已删除' : '已保存')
    })
    desktop.ready()
  })
  document.head.appendChild(script)
}
export function sync() {
  if(!desktop || syncing.value || busy.value)return
  syncing.value = true
  desktop?.sync()

}
export const busy = ref(false)
export const canEdit = computed(() => !data.remote || ['admin','maintainer'].includes(data.user?.role ?? ''))
export const canDelete = computed(() => !data.remote || data.user?.role === 'admin')
let resolveReply: ((message:string) => void) | undefined
export function submit(command:string, body:object):Promise<string> {
  const bridge=desktop
  if (!bridge || busy.value) return Promise.resolve('请等待连接或当前操作完成。')
  busy.value = true
  return new Promise(resolve => {
    resolveReply = resolve
    bridge.submit(command,JSON.stringify(body))
  })
}
export const drawer = ref<null | {cmd:string;id:number;owner:number;version?:string;revision:number}>(null)
export function action(cmd:string,id=0,owner=0) {
  if (cmd==='demo') {void submit('demo',{});return}
  const row=owner?data.history.find(r=>r.id===id):byId.value.get(id)
  drawer.value={cmd,id,owner,version:row?.version,revision:data.revision}
}
export function reset() {
  Object.assign(filters, { query: '', highway: '', kind: '', system:'',state:'' })
}
export function counts(values: string[]) {
  const map = new Map<string, number>()
  for (const v of values) map.set(v, (map.get(v) ?? 0) + 1)
  return [...map].sort((a, b) => b[1] - a[1])
}

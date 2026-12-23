<script setup lang="ts">
import Chart from './Chart.vue'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Plus, Trash2, ArrowUpDown, ArrowUp, ArrowDown, ArrowRight } from 'lucide-vue-next'
import { data, online, filters as f, roads, kinds, action, reset, counts, canEdit, canDelete } from './store'

const router = useRouter()
const props = defineProps<{ page: string }>()
const title = computed(() => router.resolve(props.page).meta.title)
const devices = computed(() => {
  const term = f.query.trim()
  const result = data.equipment.filter(d =>
    (!term || (f.field === 'name' ? d.name.includes(term) : d.equipment_no === term.toUpperCase())) &&
    (!f.state || d.status===f.state) && (!f.system || d.system_category===f.system) &&
    (!f.highway || d.highway === f.highway) && (!f.kind || d.equipment_type === f.kind))
  const sign = f.desc ? -1 : 1
  return result.sort((a,b) => a[f.sort] === b[f.sort] ? a.id-b.id : a[f.sort] > b[f.sort] ? sign : -sign)
})
const index=ref(1)
const timeline=ref(false)
const chart=ref('types')
const pages=computed(()=>Math.max(1,Math.ceil(devices.value.length/12)))
watch(()=>[f.query,f.field,f.highway,f.kind,f.state,f.system],()=>index.value=1)
watch(pages,()=>index.value=Math.min(index.value,pages.value))
const records = computed(() => {
  const rows = data.history.filter(r => r.equipment_id === f.owner &&
    (!f.task||r.kind===f.task) && (!f.start||r.maintained_at.slice(0,10)>=f.start) &&
    (!f.end||r.maintained_at.slice(0,10)<=f.end))
  return f.latest ? rows : rows.reverse()
})
const groups = computed(() => {
  const values = data.equipment.filter(d => d.highway === f.road).map(d => d.equipment_type)
  const items: [string,number][] = f.category ? [[f.category, values.filter(v => v===f.category).length]] : counts(values)
  return items
})
const count = computed(() => groups.value.reduce((sum,item) => sum+item[1],0))
const columns = ['equipment_no','name'] as const
function sort(field:typeof columns[number]) {
  f.desc = f.sort===field ? !f.desc : false
  f.sort = field
}
function showDetails(kind:string) {
  reset()
  f.highway=f.road
  f.kind=kind
  router.push('/devices')
}
</script>

<template>
  <section>
    <div class="heading"><h1>{{ title }}</h1>
      <button v-if="page==='/devices'" v-show="canEdit" class="primary" :disabled="!online" @click="action('edit')"><Plus :size="16"/>新增设备</button>
      <button v-if="page==='/history'" v-show="canEdit" class="primary" :disabled="!online || !f.owner" @click="action('edit',0,f.owner)"><Plus :size="16"/>新增养护</button>
    </div>
    <article class="panel sheet" v-if="page==='/devices'">
      <div class="toolbar">
        <select v-model="f.field" aria-label="查询字段"><option value="name">设备名称</option><option value="number">设备编号</option></select>
        <input type="search" v-model="f.query" :placeholder="f.field==='name'?'输入名称搜索':'输入完整编号'">
        <select v-model="f.highway" aria-label="所属高速"><option value="">全部高速</option><option v-for="r in roads" :key="r">{{ r }}</option></select>
        <select v-model="f.kind" aria-label="设备类型"><option value="">全部类型</option><option v-for="k in kinds" :key="k">{{ k }}</option></select>
        <select v-model="f.system" aria-label="所属系统"><option value="">全部系统</option><option>监控</option><option>通信</option><option>收费</option></select>
        <select v-model="f.state" aria-label="运行状态"><option value="">全部状态</option><option v-for="s in new Set(data.equipment.map(d=>d.status).filter(Boolean))" :key="s">{{s}}</option></select>
        <button @click="reset">重置</button><span>共 {{devices.length}} 台</span>
      </div>
      <div class="overflow"><table>
        <thead><tr>
          <th v-for="(field,i) in columns" :key="field"><button class="link" @click="sort(field)">{{ i?'设备名称':'设备编号' }}<component :is="f.sort!==field ? ArrowUpDown : f.desc ? ArrowDown : ArrowUp" :size="14"/></button></th>
          <th>所属高速</th><th>系统</th><th>类型</th><th>安装位置</th><th>状态</th><th>操作</th>
        </tr></thead>
        <tbody><tr v-for="d in devices.slice((index-1)*12,index*12)" :key="d.id" @dblclick="action('edit',d.id)">
          <td>{{ d.equipment_no }}</td><td>{{ d.name }}</td><td>{{ d.highway }}</td><td>{{ d.system_category }}</td>
          <td>{{ d.equipment_type }}</td><td>{{ d.location }}</td><td><span class="tag" :data-state="d.status">{{ d.status || '其他' }}</span></td>
          <td><div class="actions" @dblclick.stop><button class="link" @click="action('edit',d.id)">详情</button>
            <button class="link" @click="f.owner=d.id;router.push('/history')">养护</button>
            <button v-if="canDelete" class="icon danger" title="删除设备" :disabled="!online" @click="action('delete',d.id)"><Trash2 :size="15"/></button></div></td>
        </tr></tbody>
      </table></div>
      <div class="toolbar" v-if="devices.length"><span>第 {{index}} / {{pages}} 页</span><button :disabled="index===1" @click="index--">上一页</button><button :disabled="index===pages" @click="index++">下一页</button></div>
      <p class="empty" v-if="!devices.length">当前没有匹配的设备</p>
    </article>
    <article class="panel sheet" v-else-if="page==='/history'">
      <div class="toolbar"><label for="owner">当前设备</label>
        <select id="owner" class="wide" v-model="f.owner"><option v-for="d in data.equipment" :key="d.id" :value="d.id">{{ d.equipment_no }} · {{ d.name }} / {{ d.highway }}</option></select>
        <button @click="timeline=!timeline">{{timeline?'切换列表':'切换时间轴'}}</button>
        <span>共 {{ records.length }} 条</span>
      </div>
      <div class="toolbar">
        <label>从<input type="date" v-model="f.start"></label><label>至<input type="date" v-model="f.end"></label>
        <select v-model="f.task" aria-label="养护类别"><option value="">全部类别</option><option v-for="k in new Set(data.history.map(r=>r.kind))" :key="k">{{k}}</option></select>
        <button @click="f.task=f.start=f.end=''">重置</button>
        <button v-if="timeline" @click="f.latest=!f.latest">{{f.latest?'最新在前':'最早在前'}}</button>
      </div>
      <div class="timeline" v-if="timeline">
        <section v-for="r in records" :key="r.id"><time>{{r.maintained_at}}</time>
          <h3>{{r.kind}} · {{r.operator || '未填写负责人'}}</h3>
          <p>{{r.content}}</p><p>{{r.result}}</p><button class="link" @click="action('edit',r.id,f.owner)">查看详情</button>
        </section>
      </div>
      <div class="overflow" v-else><table>
        <thead><tr><th><button class="link" @click="f.latest=!f.latest">养护时间<component :is="f.latest?ArrowDown:ArrowUp" :size="14"/></button></th>
          <th>类别</th><th>养护内容</th><th>负责人</th><th>处理结果</th><th>操作</th></tr></thead>
        <tbody><tr v-for="r in records" :key="r.id" @dblclick="action('edit',r.id,f.owner)">
          <td>{{ r.maintained_at }}</td><td>{{ r.kind }}</td><td>{{ r.content }}</td><td>{{ r.operator }}</td><td>{{ r.result }}</td>
          <td><div class="actions" @dblclick.stop><button class="link" @click="action('edit',r.id,f.owner)">详情</button>
          <button v-if="canDelete" class="icon danger" title="删除记录" :disabled="!online" @click="action('delete',r.id,f.owner)"><Trash2 :size="15"/></button></div></td>
        </tr></tbody>
      </table></div>
      <p v-if="!records.length" class="empty">当前设备暂无养护记录</p>
    </article>
    <article v-else class="panel sheet">
      <div class="toolbar">
        <label for="road">所属高速</label><select id="road" v-model="f.road"><option v-for="r in roads" :key="r">{{ r }}</option></select>
        <label for="category">设备类型</label><select id="category" v-model="f.category"><option value="">全部类型</option><option v-for="k in kinds" :key="k">{{ k }}</option></select>
        <span>合计 {{ count }} 台 · {{ groups.filter(g => g[1]>0).length }} 类</span>
      </div>
      <div class="toolbar">
        <select v-model="chart" aria-label="统计图"><option value="types">当前高速 · 全部类型占比</option><option value="roads">全路网 · 高速排名</option><option value="systems">全路网 · 系统分布</option><option value="trend">全路网 · 有记录月份养护次数</option></select>
        <span>下表按高速与类型筛选</span>
      </div>
      <Chart :mode="chart"/>
      <table><thead><tr><th>设备类型</th><th>设备数量</th><th>数量占比</th><th>操作</th></tr></thead>
        <tbody><tr v-for="[name,n] in groups" :key="name" @dblclick="showDetails(name)">
          <td>{{ name }}</td><td>{{ n }} 台</td><td>{{ count ? (n/count*100).toFixed(1)+'%' : '—' }}</td>
          <td><button class="link" @click="showDetails(name)">查看明细 <ArrowRight :size="14"/></button></td>
        </tr></tbody>
      </table>
      <p v-if="!groups.length" class="empty">暂无统计数据</p>
    </article>
  </section>
</template>

<style scoped>
.timeline section{position:relative;padding:0 20px 28px 24px;border-left:1px solid var(--line);margin-left:32px;overflow-wrap:anywhere}
.timeline section:before{content:'';position:absolute;left:-5px;top:5px;width:9px;height:9px;background:var(--green);border-radius:50%}
.timeline h3,.timeline p{margin:8px 0}
.toolbar select[aria-label="统计图"]{max-width:320px}
table th{resize:horizontal;overflow:auto;min-width:74px}
td:last-child,th:last-child{position:sticky;right:0;background:white}
th:last-child{z-index:2}
</style>

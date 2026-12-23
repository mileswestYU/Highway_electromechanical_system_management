<script setup lang="ts">
import Chart from './Chart.vue'
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { Monitor, CircleCheck, Wrench, Route, ArrowUpRight, CalendarDays } from 'lucide-vue-next'
import { data, counts, filters, byId, action, canEdit, online } from './store'

const router = useRouter()
const today = new Intl.DateTimeFormat('zh-CN', {dateStyle:'full'}).format(new Date())
const total = computed(() => data.equipment.length)
const ranks = computed(() => counts(data.equipment.map(d => d.highway)))
const colors = ['#227768','#d9a050','#94a4af','#b77570','#c8cfca']
const states = computed(() => {
  const labels = ['在用','维修中','停用','报废']
  const result = [...labels,'其他'].map((name,i) => ({
    name, color: colors[i],
    count: data.equipment.filter(d => i === 4 ? !labels.includes(d.status) : d.status === name).length
  }))
  return result.filter((x,i) => i < 4 || x.count)
})
const ring = computed(() => {
  if (!total.value) return '#e8ecea'
  let n = 0
  return 'conic-gradient(' + states.value.map(s => {
    const from = n
    n += s.count / total.value * 360
    return s.color+' '+from+'deg '+n+'deg'
  }).join(',') + ')'
})
const metrics = computed(() => [
  {icon:Monitor,label:'设备总数',value:total.value},
  {icon:CircleCheck,label:'在用设备',value:states.value[0].count},
  {icon:Wrench,label:'维修中',value:states.value[1].count},
  {icon:Route,label:'覆盖高速',value:ranks.value.length}
])
const systems = computed(() => ['监控','通信','收费'].map((name,i) => ({
  name, count:data.equipment.filter(d => d.system_category === name).length,
  color:['#227768','#6d98a7','#d6ad70'][i]
})))
function showRoad(name:string) {
  filters.road=name
  filters.category=''
  router.push('/stats')
}
</script>

<template>
  <section>
    <div class="heading"><h1>路网总览</h1><button class="primary" style="margin-left:auto" v-if="canEdit" :disabled="!online" @click="action('edit')">新增设备</button><span><CalendarDays :size="15"/>{{ today }}</span></div>
    <div class="panel metrics">
      <div v-for="(m,i) in metrics" :key="m.label">
        <label><component :is="m.icon" :size="17"/>{{ m.label }}</label>
        <strong>{{ data.revision && (total || !data.remote || data.status.startsWith('已同步')) ? m.value : '—' }}</strong>{{ i===3 ? '条' : '台' }}
      </div>
    </div>
    <div class="charts">
      <article class="panel">
        <div class="row"><h2>高速设备分布</h2><button class="link" @click="router.push('/stats')">全部统计 <ArrowUpRight :size="15"/></button></div>
        <div class="ranking">
          <button v-for="([name,n]) in ranks.slice(0,5)" :key="name" :title="name+' · '+n+' 台'" @click="showRoad(name)">
            <span>{{ name }}</span><div class="track"><div :style="{width:n/ranks[0][1]*100+'%'}"/></div><b>{{ n }}</b>
          </button>
          <p v-if="!total" class="empty">暂无设备数据</p>
        </div>
      </article>
      <article class="panel">
        <h2>设备运行状态</h2>
        <div class="state">
          <div class="ring" :style="{background:ring}"><div><strong>{{ total ? Math.round(states[0].count/total*100)+'%' : '—' }}</strong>在用率</div></div>
          <div class="legend"><div v-for="s in states" :key="s.name"><i :style="{background:s.color}"/>{{ s.name }}<b>{{ s.count }} 台</b></div></div>
        </div>
      </article>
    </div>
    <div class="charts bottom">
      <article class="panel">
        <div class="row"><h2>近期养护</h2><button class="link" @click="router.push('/history')">查看记录 <ArrowUpRight :size="15"/></button></div>
        <button class="recent" v-for="r in data.history.slice(0,5)" :key="r.id"
          @click="filters.owner=r.equipment_id;router.push('/history')">
          <b>{{ byId.get(r.equipment_id)?.equipment_no }}</b>
          <span :title="r.content">{{ r.content }}</span>
          <time>{{ r.maintained_at.slice(5,16) }}</time>
        </button>
        <p v-if="!data.history.length" class="empty">暂无养护记录</p>
      </article>
      <article class="panel">
        <h2>机电系统分布</h2>
        <div class="segments"><span v-for="s in systems" :key="s.name" :style="{flex:s.count,background:s.color}"/></div>
        <div class="legend"><div v-for="s in systems" :key="s.name">
          <i :style="{background:s.color}"/>{{ s.name }}系统 <b>{{ s.count }} 台</b>
          <time>{{ total ? (s.count/total*100).toFixed(1)+'%' : '—' }}</time>
        </div></div>
      </article>
    </div>
    <div class="charts">
      <article class="panel"><h2>全路网养护次数 · 有记录月份</h2><Chart mode="trend"/></article>
      <article class="panel"><h2>维修中设备</h2>
        <button v-for="d in data.equipment.filter(d=>d.status==='维修中')" :key="d.id" class="recent" @click="action('edit',d.id)">
          <b>{{d.equipment_no}}</b><span>{{d.name}}</span><time>{{d.highway}}</time>
        </button>
        <p v-if="!states[1].count" class="empty">当前没有维修中的设备</p>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { init, use, type ECharts } from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { TooltipComponent, GridComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { data, roads, counts, filters, reset } from './store'
import { useRouter } from 'vue-router'

use([BarChart,LineChart,PieChart,TooltipComponent,GridComponent,LegendComponent,CanvasRenderer])
const props=defineProps<{mode:string}>()
const router=useRouter()
const host=ref<HTMLDivElement>()
let chart:ECharts
let observer:ResizeObserver
const systems=['监控','通信','收费']
function render(){
  const mode=props.mode
  const monthly=counts(data.history.map(r=>r.maintained_at.slice(0,7))).sort(([a],[b])=>a.localeCompare(b))
  const groups=counts(data.equipment.filter(r=>r.highway===filters.road).map(d=>d.equipment_type))
  const ranked=counts(data.equipment.map(d=>d.highway)).reverse()
  const series=mode==='trend' ? [{type:'line',symbolSize:9,areaStyle:{opacity:.08},data:monthly.map(x=>x[1])}] :
    mode==='types' ? [{type:'pie',radius:['35%','68%'],data:groups.map(([name,value])=>({name,value})),label:{formatter:'{b}  {c}',width:112,overflow:'truncate'}}] :
    mode==='roads' ? [{type:'bar',barMaxWidth:15,data:ranked.map(x=>x[1])}] :
    systems.map(name=>({type:'bar',stack:'all',name,barMaxWidth:24,data:roads.value.map(road=>data.equipment.filter(d=>d.highway===road&&d.system_category===name).length)}))
  const categories=mode==='trend'?monthly.map(x=>x[0]):roads.value
  const axes=mode==='types'?{}:mode==='roads'?{
    xAxis:{type:'value',minInterval:1},yAxis:{type:'category',data:ranked.map(x=>x[0]),axisLabel:{interval:0,width:102,overflow:'truncate'}}
  }:{
    xAxis:{type:'category',data:categories,axisLabel:{rotate:mode==='trend'?0:25,interval:'auto'}},
    yAxis:{type:'value',minInterval:1}
  }
  chart.setOption({color:['#207668','#7398ad','#dba855','#87977b','#96695e','#4d6d7f','#9c8fb2'],
    textStyle:{fontFamily:'Microsoft YaHei UI'},animationDuration:390,
    tooltip:{renderMode:'richText',trigger:mode==='types'?'item':'axis',confine:true},
    grid:{left:mode==='roads'?112:36,right:26,top:mode==='systems'?45:20,bottom:mode==='systems'?72:35},
    legend:{show:mode==='systems'},...axes,series},true)
}
onMounted(()=>{
  chart=init(host.value!)
  observer=new ResizeObserver(()=>chart.resize())
  observer.observe(host.value!)
  chart.on('click',point=>{
    if(props.mode==='trend')return
    const road=filters.road
    reset()
    if(props.mode==='types'){ filters.highway=road;filters.kind=point.name }
    else {filters.highway=point.name;if(props.mode==='systems')filters.system=point.seriesName??''}
    router.push('/devices')
  })
  render()
})
watch(()=>[props.mode,data.revision,filters.road],render)
onUnmounted(()=>{observer.disconnect();chart.dispose()})
</script>
<template>
  <div ref="host" :style="{height:mode==='trend'?'195px':'315px'}"/>
  <p v-if="mode==='trend'&&!data.history.length" class="empty">暂无养护记录</p>
</template>
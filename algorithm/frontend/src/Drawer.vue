<script setup lang="ts">
import { reactive, ref, onMounted, onUnmounted } from 'vue'
import { X } from 'lucide-vue-next'
import { useRouter } from 'vue-router'
import { drawer, data, filters, byId, roads, kinds, submit, busy, canEdit, online } from './store'
const router = useRouter()
const operation = drawer.value!
const {owner,id,cmd} = operation
const removing = cmd==='delete'
const row = owner ? data.history.find(r=>r.id===id) : byId.value.get(id)
const writable = canEdit.value && !removing
const error = ref('')
const pad = (n:number) => String(n).padStart(2,'0')
const date = new Date()
const now = [date.getFullYear(),pad(date.getMonth()+1),pad(date.getDate())].join('-')+'T'+[date.getHours(),date.getMinutes(),date.getSeconds()].map(pad).join(':')
const device = {equipment_no:'',name:'',highway:'',system_category:'监控',equipment_type:'',location:'',model:'',manufacturer:'',commissioned_on:'',status:'在用',remarks:''}
const record = {maintained_at:now,kind:'巡检',content:'',operator:data.user?.real_name??'',result:''}
const form = reactive({...device,...record,...row})
form.maintained_at=form.maintained_at.replace(' ','T')
const label = owner ? '养护记录' : '设备'
const previous = data.history.filter(r=>r.equipment_id===id)
const tab = ref(false)
function close() { if(!busy.value) drawer.value=null }
function escape(e: KeyboardEvent) { if(e.key==='Escape') close() }
onMounted(()=>window.addEventListener('keydown',escape))
onUnmounted(()=>window.removeEventListener('keydown',escape))
async function save(){
  if (busy.value || (!writable && !removing)) return
  const body:Record<string,string>={}
  for(const key of Object.keys(owner?record:device) as (keyof typeof device|keyof typeof record)[]) {
    body[key]=form[key]??''
  }
  if(owner) {
    body.maintained_at=body.maintained_at.replace('T',' ')
    if(body.maintained_at.length===16)body.maintained_at+=':00'
  }
  error.value=await submit(cmd,{...operation,body})
  if(!error.value)close()
}
</script>
<template>
  <div class="shade" @click.self="close">
    <form class="drawer" role="dialog" aria-modal="true" @submit.prevent="save">
      <div class="row"><h2>{{removing?'确认删除':id?'查看':'新增'}}{{label}}</h2><button type="button" class="icon" aria-label="关闭" @click="close"><X :size="19"/></button></div>
      <div class="fields">
        <p class="context" v-if="owner">{{byId.get(owner)?.equipment_no}} · {{byId.get(owner)?.name}}</p>
        <p v-if="removing">确认删除{{owner ? form.maintained_at.replace('T',' ')+' 的养护记录' : form.equipment_no+' · '+form.name}}？此操作无法撤销。</p>
        <template v-else>
          <div v-if="!owner && id" class="tabs">
            <button type="button" :class="{chosen:!tab}" @click="tab=false">基本信息</button>
            <button type="button" :class="{chosen:tab}" @click="tab=true">养护历史 ({{previous.length}})</button>
          </div>
          <div v-if="tab">
            <article v-for="r in previous" :key="r.id"><time>{{r.maintained_at}} · {{r.kind}}</time><p>{{r.content}}</p><small>{{r.operator}}　{{r.result}}</small></article>
            <p v-if="!previous.length" class="empty">暂无养护记录</p>
            <button type="button" @click="filters.owner=id;close();router.push('/history')">进入维修养护</button>
          </div>
          <fieldset v-else :disabled="!writable">
            <template v-if="owner">
              <label>养护时间 *<input v-model="form.maintained_at" required type="datetime-local" step="1"></label>
              <label>养护类别 *<input v-model="form.kind" required list="tasks"></label>
              <datalist id="tasks"><option v-for="k in ['巡检','保养','维修','更换']" :key="k">{{k}}</option></datalist>
              <label>负责人<input v-model="form.operator"></label>
              <label>养护内容 *<textarea v-model="form.content" required rows="4"/></label>
              <label>处理结果<textarea v-model="form.result" rows="3"/></label>
            </template>
            <template v-else>
              <label>设备编号 *<input v-model.trim="form.equipment_no" required></label>
              <label>设备名称 *<input v-model.trim="form.name" required></label>
              <label>所属高速 *<input v-model.trim="form.highway" required list="roads"></label>
              <datalist id="roads"><option v-for="r in roads" :key="r">{{r}}</option></datalist>
              <label>所属系统 *<select v-model="form.system_category"><option>监控</option><option>通信</option><option>收费</option></select></label>
              <label>设备类型 *<input v-model.trim="form.equipment_type" required list="kinds"></label>
              <datalist id="kinds"><option v-for="k in kinds" :key="k">{{k}}</option></datalist>
              <label>安装位置 *<input v-model.trim="form.location" required></label>
              <label>规格型号<input v-model="form.model"></label>
              <label>生产厂家<input v-model="form.manufacturer"></label>
              <label>投运日期<input type="date" v-model="form.commissioned_on"></label>
              <label>运行状态<input v-model="form.status" list="states"></label>
              <datalist id="states"><option v-for="s in ['在用','停用','维修中','报废']" :key="s">{{s}}</option></datalist>
              <label>备注<textarea v-model="form.remarks" rows="3"/></label>
            </template>
          </fieldset>
        </template>
      </div>
      <p class="error" role="alert" v-if="error">{{error}}</p>
      <footer><button type="button" @click="close">{{writable||removing?'取消':'关闭'}}</button>
        <button v-if="!tab && (writable || removing)" class="primary" :class="{remove:removing}" :disabled="busy || !online">{{busy?'提交中…':removing?'确认删除':'保存'}}</button>
      </footer>
    </form>
  </div>
</template>
<style scoped>
.shade{position:fixed;inset:0;z-index:8;background:#10242b52;display:flex;justify-content:end}
.drawer{display:flex;flex-direction:column;background:white;width:min(480px,92vw);box-shadow:-4px 0 28px #1737381a}
.row,footer{padding:17px 24px;border-bottom:1px solid var(--line);margin:0}
.fields{flex:1;overflow:auto;padding:24px}
.context,.tabs,article{padding-bottom:16px;margin-bottom:18px;border-bottom:1px solid var(--line)}
article p{margin:8px 0;overflow-wrap:anywhere}
fieldset{margin:0;border:0;padding:0;display:grid;gap:16px}
label{display:grid;gap:7px;font-size:13px}
textarea{font:inherit;resize:vertical;border-radius:6px;border:1px solid #d9dfe0;padding:10px}
footer,.tabs{display:flex;gap:10px}
footer{justify-content:end;border-top:1px solid var(--line)}
.chosen{color:var(--green);background:var(--tint);border-color:transparent}
.error{padding:14px 24px;color:#ab3636}
.remove{background:#ad3939}
</style>
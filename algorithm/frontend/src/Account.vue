<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { busy, data, notify, reports, roles, submit, type Member } from './store'
const props=defineProps<{page:string}>()
const me=data.user!
const profile=reactive({real_name:me.real_name,department:me.department||'',email:me.email||''})
const passwords=reactive({current:'',password:'',confirm:''})
const error=ref('')
const users=props.page==='/users'
const query=ref('')
const action=ref('')
const pageNo=ref(1)
const actions=['注册','登录','退出','权限调整','个人资料','修改密码','新增设备','修改设备','删除设备','新增养护','修改养护','删除养护']
const members=computed(()=>reports.users.filter(u=>[u.username,u.real_name,u.department,roles[u.role]].join(' ').toLowerCase().includes(query.value.trim().toLowerCase())))
const selected=ref<Member>()
const draft=reactive({role:'viewer',is_active:true})
const date=(t:string)=>t?new Date(t).toLocaleString('zh-CN',{hour12:false}):'尚未登录'
async function load(n=1){
  if(busy.value) return
  selected.value=undefined
  const msg=await submit(users?'users':'logs',{keyword:query.value.trim(),action:action.value,page:n})
  error.value=msg
  if(!msg) pageNo.value=n
}
function edit(u:Member){
  selected.value=u
  Object.assign(draft,{role:u.role,is_active:u.is_active})
  error.value=''
}
async function save(){
  const u=selected.value
  if(!u)return
  error.value=await submit('access',{id:u.id,version:u.version,...draft})
  if(!error.value){
    notify('账号权限已更新')
    await load()
  }
}
async function update(){
  error.value=await submit('profile',profile)
  if(!error.value)notify('个人资料已保存')
}
async function change(){
  const {current,password,confirm}=passwords
  if(password!==confirm){error.value='两次输入的新密码不一致。';return}
  error.value=await submit('password',{current,password})
}
onMounted(()=>{if(props.page!=='/profile')void load()})
</script>
<template>
<section class="account" v-if="data.user">
  <p v-if="error" role="alert">{{error}}</p>
  <template v-if="props.page==='/profile'">
    <h1>个人中心</h1>
    <div class="intro"><b>{{data.user.username}}</b> · {{roles[data.user.role]}}　{{data.user.role==='admin'?'管理账号、查询日志、维护及删除业务记录':data.user.role==='maintainer'?'查询、新增和修改设备及养护记录':'查询设备、养护记录与数量统计'}}</div>
    <div class="columns">
      <form class="panel" @submit.prevent="update">
        <h2>个人资料</h2>
        <label>姓名<input required v-model.trim="profile.real_name" maxlength="50"></label>
        <label>所属部门<input v-model.trim="profile.department" maxlength="80"></label>
        <label>电子邮箱<input type="email" v-model.trim="profile.email" maxlength="160"></label>
        <button class="primary" :disabled="busy">保存资料</button>
      </form>
      <form class="panel" @submit.prevent="change">
        <h2>修改密码</h2>
        <label>当前密码<input required type="password" autocomplete="current-password" v-model="passwords.current" maxlength="128"></label>
        <label>新密码<input required type="password" autocomplete="new-password" v-model="passwords.password" minlength="8" maxlength="128" placeholder="至少 8 位，包含字母和数字"></label>
        <label>再次输入新密码<input required type="password" autocomplete="new-password" v-model="passwords.confirm" maxlength="128"></label>
        <button :disabled="busy">修改密码并退出所有设备</button>
      </form>
    </div>
  </template>
  <template v-else-if="data.user.role==='admin'">
    <h1>{{users?'用户管理':'操作日志'}}</h1>
    <p class="intro" v-if="users">普通用户可查询，维护人员可新增和修改。管理员还可删除记录、分配权限和查看日志。</p>
    <form class="bar" @submit.prevent="load()">
      <input v-model="query" maxlength="80" :placeholder="users?'搜索账号、姓名、部门或角色':'搜索操作人、对象或说明'">
      <select v-if="!users" v-model="action" aria-label="操作类型"><option value="">全部操作</option><option v-for="a in actions" :key="a">{{a}}</option></select>
      <button :disabled="busy">{{users?'刷新列表':'查询'}}</button>
      <span>{{busy?'正在处理…':'共 '+(users?members.length:reports.total)+' 条'}}</span>
    </form>
    <form v-if="selected" class="panel adjust" @submit.prevent="save">
      <h2>调整权限 · {{selected.username}}</h2>
      <div class="bar">
        <select v-model="draft.role" aria-label="分配角色"><option v-for="(label,key) in roles" :key="key" :value="key">{{label}}</option></select>
        <select v-model="draft.is_active" aria-label="账号状态"><option :value="true">启用</option><option :value="false">停用</option></select>
        <button type="button" @click="selected=undefined" :disabled="busy">取消</button>
        <button class="primary" :disabled="busy||(selected.role===draft.role&&selected.is_active===draft.is_active)">确认变更</button>
      </div>
      <p v-if="!draft.is_active">停用后，该用户在所有设备上的会话都会失效。</p>
      <p v-else-if="draft.role==='admin'">此账号将拥有删除记录及管理其他用户的权限。</p>
    </form>
    <div class="panel listing">
      <table v-if="users">
        <thead><tr><th>账号 / 姓名</th><th>部门</th><th>角色</th><th>状态</th><th>最近登录</th><th>操作</th></tr></thead>
        <tbody><tr v-for="u in members" :key="u.id">
          <td>{{u.username}}<br>{{u.real_name}}</td><td>{{u.department||'—'}}</td><td>{{roles[u.role]}}</td>
          <td :class="{inactive:!u.is_active}">{{u.is_active?'启用':'停用'}}</td><td>{{date(u.last_login)}}</td>
          <td><span v-if="me.id===u.id">当前账号</span><button v-else class="link" :disabled="busy" @click="edit(u)">调整权限</button></td>
        </tr></tbody>
      </table>
      <table v-else>
        <thead><tr><th>时间</th><th>操作人</th><th>操作类型</th><th>对象</th><th>说明</th></tr></thead>
        <tbody><tr v-for="r in reports.logs" :key="r.id"><td>{{date(r.created_at)}}</td><td>{{r.actor}}</td><td>{{r.action}}</td><td>{{r.target}}</td><td>{{r.description}}</td></tr></tbody>
      </table>
      <p v-if="!(users?members:reports.logs).length" class="blank">{{busy?'正在加载…':'未找到匹配记录'}}</p>
    </div>
    <div class="bar" v-if="!users">
      <button :disabled="busy||pageNo<=1" @click="load(pageNo-1)">上一页</button>
      第 {{pageNo}} 页
      <button :disabled="busy||pageNo*20>=reports.total" @click="load(pageNo+1)">下一页</button>
    </div>
  </template>
</section>
</template>
<style scoped>
.account{display:grid;gap:18px;min-width:0}
.intro,.bar span{color:#637074}
.columns{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:18px}
form.panel{display:grid;gap:18px;padding:24px;align-content:start}
label{display:grid;gap:8px;color:#475859}
form.panel button{justify-self:start}
.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.bar input{width:260px}.bar span{margin-left:auto}
.listing{overflow:auto}
.adjust{border-color:#7caea5}
.adjust p,.inactive,[role=alert]{color:#a33e27}
[role=alert]{border-radius:6px;padding:12px;background:#fff3ea}
.blank{padding:38px;text-align:center;color:#647177}
td:first-child{white-space:normal}
</style>

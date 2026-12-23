<script setup lang="ts">
import { reactive, ref, onMounted } from 'vue'
import { Eye, EyeOff, ArrowRight, LoaderCircle, ArrowLeft } from 'lucide-vue-next'
import { submit, busy, data } from './store'
const registering = ref(false)
const visible = ref(false)
const error = ref('')
const message = ref('')
const remember = ref(!!localStorage.getItem('traffic-name'))
const form = reactive({ username: localStorage.getItem('traffic-name') || '', password: '', real_name: '', department: '', email: '', invitation: '' })
const confirm = ref('')
const server = ref('正在检查连接')
onMounted(async () => {
  if (data.status === '浏览器预览') { server.value='请从桌面程序启动'; return }
  server.value = await submit('health', {}) ? '连接失败，请检查网络' : '服务器已连接'
})
function toggle() {
  registering.value = !registering.value
  confirm.value = form.password = form.invitation = message.value = error.value = ''
  visible.value = false
}
async function send() {
  if (busy.value) return
  error.value = message.value = ''
  const username = form.username.trim()
  if (!/^[a-zA-Z0-9_.-]{3,32}$/.test(username)) {
    error.value = '用户名为 3–32 位，可用英文字母、数字、点、下划线和短横线。'
    return
  }
  if (registering.value) {
    if (confirm.value !== form.password) {error.value = '两次输入的密码不一致。'; return}
    if (form.password.trim().length<8 || !/[a-zA-Z]/.test(form.password) || !/\d/.test(form.password)) {
      error.value = '密码至少 8 位，需包含字母和数字。'; return
    }
    error.value = await submit('register', {...form,username})
    if (!error.value) { toggle();message.value = '注册成功，请使用新账号登录。' }
  } else {
    error.value = await submit('login',{ username, password:form.password })
    if (!error.value) {
      if (remember.value) localStorage.setItem('traffic-name',username)
      else localStorage.removeItem('traffic-name')
      form.password=''
    }
  }
}
</script>
<template>
  <div class="auth">
    <div class="photo">
      <div class="brand"><svg width="32" height="32" viewBox="0 0 32 32" fill="none"><rect width="32" height="32" rx="9" fill="white"/><path fill="#145849" d="M5 24 13 7h1L10 24zm22 0L19 7h-1l4 17z"/><path stroke="#145849" stroke-width="1.6" d="M16 9v3m0 3v4m0 3v3"/></svg>高速机电</div>
      <div class="caption">高速公路机电设备<br>信息管理系统</div>
    </div>
    <div class="auth-body">
      <Transition name="signin" mode="out-in">
        <form :key="String(registering)" @submit.prevent="send">
          <button v-if="registering" type="button" class="link" :disabled="busy" @click="toggle"><ArrowLeft :size="15"/>返回登录</button>
          <h1>{{ registering?'创建账号':'欢迎登录' }}</h1>
          <div class="pair" :class="{single:!registering}">
            <label>用户名<input v-model="form.username" name="username" autocomplete="username" required maxlength="32" placeholder="请输入用户名"></label>
            <label v-if="registering">姓名<input v-model.trim="form.real_name" name="real_name" required maxlength="50" placeholder="请输入姓名"></label>
          </div>
          <label>密码<div class="pw">
            <input v-model="form.password" name="password" :type="visible?'text':'password'" :autocomplete="registering?'new-password':'current-password'" required maxlength="128" :placeholder="registering?'至少 8 位，包含字母和数字':'请输入密码'">
            <button type="button" class="icon" :aria-label="visible?'隐藏密码':'显示密码'" @click="visible=!visible"><component :is="visible?EyeOff:Eye" :size="18"/></button>
          </div></label>
          <template v-if="registering">
            <label>确认密码<input v-model="confirm" name="confirm" type="password" autocomplete="new-password" required placeholder="再次输入密码"></label>
            <div class="pair">
              <label>所属部门<input v-model.trim="form.department" maxlength="80" placeholder="选填"></label>
              <label>邮箱<input v-model.trim="form.email" maxlength="160" type="email" placeholder="选填"></label>
            </div>
            <label>初始管理员邀请码<input v-model.trim="form.invitation" name="invitation" type="password" autocomplete="off" placeholder="选填，留空注册为普通用户"></label>
          </template>
          <label v-else class="remember"><input type="checkbox" v-model="remember">记住用户名</label>
          <p v-if="error || message" role="alert" :class="error?'error':'success'">{{error || message}}</p>
          <button class="primary" :disabled="busy"><LoaderCircle v-if="busy" :size="17" class="spin"/>{{registering?'注册账号':'登录'}}<ArrowRight v-if="!busy" :size="17"/></button>
          <div v-if="!registering" class="register">还没有账号？<button type="button" class="link" :disabled="busy" @click="toggle">立即注册</button></div>
        </form>
      </Transition>
      <small><i :class="{on:server==='服务器已连接'}"/>{{ server }}</small>
    </div>
  </div>
</template>
<style scoped>
.auth{display:grid;grid-template-columns:51% 1fr;height:100vh;background:#fff}
.photo{background:linear-gradient(180deg,#08282280,transparent 36%,transparent 54%,#082720df),url('./highway.jpg') 48% center/cover;display:flex;flex-direction:column;justify-content:space-between;color:white;padding:clamp(30px,4vw,68px)}
.brand{padding:0;height:auto;font-weight:600}
.caption{font-size:clamp(27px,3vw,48px);font-weight:600;line-height:1.45;letter-spacing:.05em}
.auth-body{display:flex;flex-direction:column;align-items:center;padding:32px 9% 18px;overflow:auto}
form{width:100%;max-width:380px;margin:auto 0;display:grid;gap:19px;padding:16px 0 32px}
h1{font-size:29px;margin:0 0 10px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.pair.single{grid-template-columns:1fr}
label{display:grid;min-width:0;font-weight:500}
input{width:100%;height:43px;min-width:0;font-weight:400}
.pw{position:relative}
.pw input{padding-right:42px}
.pw button{position:absolute;right:5px;top:5px}
.remember,.register,small{display:flex;color:#677379;font-size:13px;align-items:center;gap:7px}
.remember input{width:15px;height:15px;accent-color:var(--green);margin:0}
.primary{height:44px;font-size:15px}
.register{justify-content:center}
.error,.success{font-size:13px;color:#ad3939}
.success{color:var(--green)}
.signin-enter-active,.signin-leave-active{transition:opacity .13s,transform .13s}
.signin-enter-from,.signin-leave-to{opacity:0;transform:translateX(8px)}
@media(max-height:720px){form{gap:12px}input{height:38px}h1{margin:0}}
</style>
<script setup lang="ts">
import { onMounted, ref, watch, nextTick } from 'vue'
import Auth from './Auth.vue'
import Drawer from './Drawer.vue'
import { useRoute, useRouter } from 'vue-router'
import { Users, UserRound, ScrollText, PanelLeft, ChartNoAxesCombined, LayoutDashboard, Monitor, Wrench, RefreshCw, ChevronRight, Database } from 'lucide-vue-next'
import { roles, data, online, connect, sync, syncing, action, drawer, submit, busy, reset, filters } from './store'

const links = [
  { path: '/', label: '路网总览', icon: LayoutDashboard },
  { path: '/devices', label: '设备台账', icon: Monitor },
  { path: '/history', label: '维修养护', icon: Wrench },
  { path: '/stats', label: '数量统计', icon: ChartNoAxesCombined }
]
const route = useRoute()
const slim = ref(innerWidth < 1050)
const scroll = ref<HTMLElement>()
const positions = new Map<string, number>()
watch(() => route.path, async (path, old) => {
  positions.set(old, scroll.value?.scrollTop ?? 0)
  await nextTick()
  if (scroll.value) scroll.value.scrollTop = positions.get(path) ?? 0
})
const router=useRouter()
watch(() => data.user?.username, () => {
  drawer.value=null
  reset()
  filters.task=filters.start=filters.end=''
  positions.clear()
  router.replace('/')
})
watch(()=>data.user?.role, role=>{
  if(role!=='admin' && ['/users','/logs'].includes(route.path)) router.replace('/')
})
onMounted(connect)
</script>

<template>
  <Transition name="session" mode="out-in">
  <Auth v-if="data.remote && !data.user && data.revision"/>
  <div v-else-if="data.revision" class="frame" :class="{slim}">
    <aside>
      <div class="brand" title="高速机电">
        <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <rect width="32" height="32" rx="9" fill="#176b60"/>
          <path fill="white" d="M5 24 13 7h1L10 24zm22 0L19 7h-1l4 17z"/>
          <path stroke="white" stroke-width="1.6" d="M16 9v3m0 3v4m0 3v3"/>
        </svg>
        <strong>高速机电</strong>
      </div>
      <nav>
        <template v-for="(link,i) in links" :key="link.path">
          <small v-if="i < 2">{{ i ? '业务管理' : '工作台' }}</small>
          <RouterLink :to="link.path" :title="link.label">
            <component :is="link.icon" :size="18"/><span>{{ link.label }}</span>
          </RouterLink>
        </template>
        <template v-if="data.user">
          <small>账号与管理</small>
          <RouterLink to="/profile" title="个人中心"><UserRound :size="18"/><span>个人中心</span></RouterLink>
          <template v-if="data.user.role==='admin'">
            <RouterLink to="/users" title="用户管理"><Users :size="18"/><span>用户管理</span></RouterLink>
            <RouterLink to="/logs" title="操作日志"><ScrollText :size="18"/><span>操作日志</span></RouterLink>
          </template>
        </template>
      </nav>
      <div class="foot" :title="data.detail">
        <Database :size="17"/><span>{{ data.remote ? '远程数据库' : '本地数据库' }}</span>
      </div>
    </aside>
    <main>
      <header>
        <button class="icon" aria-label="折叠或展开导航" @click="slim = !slim"><PanelLeft :size="18"/></button>
        <span class="crumb">机电设备管理</span><ChevronRight :size="14"/>
        <b>{{ route.meta.title }}</b>
        <div class="connection" :title="data.detail"><i :class="{on:online}"/>{{ data.status }}</div>
        <button class="icon" aria-label="立即同步" title="立即同步" :disabled="busy||syncing" @click="sync">
          <RefreshCw :class="{spin:syncing}" :size="16"/>
        </button>
        <template v-if="data.user">
          <RouterLink to="/profile" class="identity">{{data.user.real_name}} · {{roles[data.user.role]}}</RouterLink>
          <button class="link" :disabled="busy" @click="submit('logout',{})">退出登录</button>
        </template>
      </header>
      <div ref="scroll" class="scroll">
        <div class="content">
          <div v-if="!data.remote && !data.equipment.length" class="empty">
            <button @click="action('demo')">加载演示数据</button>
          </div>
          <RouterView v-slot="{Component}">
            <Transition name="page"><component :is="Component" :key="route.path" :page="route.path"/></Transition>
          </RouterView>
        </div>
      </div>
    </main>
    <Transition name="slide"><Drawer v-if="drawer" :key="drawer.id"/></Transition>
    <Transition name="toast"><div v-if="data.notice" class="notice" role="status">{{ data.notice }}</div></Transition>
  </div>
  <div class="empty" v-else>正在启动…</div>
  </Transition>
</template>

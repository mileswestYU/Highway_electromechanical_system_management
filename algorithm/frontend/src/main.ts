import Account from './Account.vue'
import {data} from './store'
import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import Overview from './Overview.vue'
import Records from './Records.vue'
import './style.css'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Overview, meta: { title: '路网总览' } },
    { path: '/devices', component: Records, meta: { title: '设备台账' } },
    { path: '/history', component: Records, meta: { title: '维修养护' } },
    { path: '/stats', component: Records, meta: { title: '数量统计' } },
    { path: '/profile', component: Account, meta: { title: '个人中心' } },
    { path: '/users', component: Account, meta: { title: '用户管理' } },
    { path: '/logs', component: Account, meta: { title: '操作日志' } },
    { path: '/:pathMatch(.*)*', redirect: '/' }
  ]
})
router.beforeEach(to=>{
  if(to.path==='/profile'&&!data.user)return '/'
  if(['/users','/logs'].includes(to.path)&&data.user?.role!=='admin')return '/'
})
createApp(App).use(router).mount('#app')

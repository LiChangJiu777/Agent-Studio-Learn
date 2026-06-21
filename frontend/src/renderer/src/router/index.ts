import { createRouter, createWebHashHistory } from 'vue-router'
import type { RouteRecordRaw } from 'vue-router'
import AgentGraph from '@/views/AgentGraph.vue'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'AgentGraph',
    component: AgentGraph
  },
  {
    path: '/agents',
    name: 'AgentList',
    component: () => import('@/views/AgentList.vue')
  },
  {
    path: '/tools',
    name: 'Tools',
    component: () => import('@/views/Tools.vue')
  }
]

const router = createRouter({
  history: createWebHashHistory(),
  routes
})

export default router

<script setup lang="ts">
import Sidebar from '@/components/ui/Sidebar.vue'

const navigation = [
  { name: 'Agent 画布', path: '/', icon: 'GitGraph' },
  { name: 'Agent 节点', path: '/agents', icon: 'Bot' },
  { name: '工具管理', path: '/tools', icon: 'Wrench' }
]
</script>

<template>
  <div class="flex h-screen overflow-hidden">
    <Sidebar :items="navigation" />
    <main class="flex-1 overflow-auto">
      <router-view />
    </main>
  </div>
</template>

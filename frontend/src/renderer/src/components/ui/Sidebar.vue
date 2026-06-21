<script setup lang="ts">
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { cn } from '@/lib/utils'

interface NavItem {
  name: string
  path: string
  icon: string
}

const props = defineProps<{ items: NavItem[] }>()
const router = useRouter()
const route = useRoute()
const collapsed = ref(false)

const iconMap: Record<string, string> = {
  GitGraph: '⚡',
  Bot: '🤖',
  Wrench: '🔧',
}

function navigate(path: string): void {
  router.push(path)
}
</script>

<template>
  <aside
    class="bg-sidebar border-r border-sidebar-border flex flex-col shrink-0 transition-all duration-200"
    :class="collapsed ? 'w-14' : 'w-56'"
  >
    <!-- Logo / Toggle -->
    <div class="flex items-center px-3 py-4 border-b border-sidebar-border" :class="collapsed ? 'justify-center' : 'justify-between'">
      <div v-if="!collapsed">
        <div class="font-bold text-sm leading-tight">Agent Studio</div>
      </div>
      <button
        class="text-muted-foreground hover:text-foreground transition-colors text-sm p-1 rounded hover:bg-sidebar-accent leading-none"
        :title="collapsed ? '展开侧栏' : '折叠侧栏'"
        @click="collapsed = !collapsed"
      >
        <span v-if="collapsed">☰</span>
        <span v-else>✕</span>
      </button>
    </div>

    <!-- Navigation -->
    <nav class="flex-1 p-2 space-y-1">
      <button
        v-for="item in items"
        :key="item.path"
        class="w-full flex items-center rounded-lg text-sm transition-colors"
        :class="[
          collapsed ? 'justify-center px-2 py-2.5' : 'gap-3 px-3 py-2.5',
          route.path === item.path
            ? 'bg-sidebar-accent text-sidebar-accent-foreground font-medium'
            : 'text-sidebar-foreground hover:bg-sidebar-accent/50'
        ]"
        :title="collapsed ? item.name : ''"
        @click="navigate(item.path)"
      >
        <span class="text-base shrink-0">{{ iconMap[item.icon] || '📦' }}</span>
        <span v-if="!collapsed">{{ item.name }}</span>
      </button>
    </nav>

    <!-- Version -->
    <div v-if="!collapsed" class="px-4 py-3 border-t border-sidebar-border text-xs text-sidebar-foreground">
      v0.1.0
    </div>
  </aside>
</template>

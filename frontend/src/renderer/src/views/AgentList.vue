<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useAgentStore } from '@/stores/agent'

const API_BASE = 'http://localhost:8000/api/v1'
const store = useAgentStore()

onMounted(() => {
  loadDefinitions()
})

const loading = ref(false)

async function loadDefinitions(): Promise<void> {
  loading.value = true
  try {
    const res = await fetch(`${API_BASE}/agent-definitions`)
    if (res.ok) {
      const data = await res.json()
      // API 返回 snake_case → 转换为 camelCase
      store.agentDefinitions = data.map((d: any) => ({
        id: d.id,
        name: d.name,
        description: d.description,
        task: d.task,
        inputSchema: d.input_schema,
        outputSchema: d.output_schema,
        tools: d.tools || [],
        createdAt: d.created_at,
        updatedAt: d.updated_at,
      }))
    }
  } finally {
    loading.value = false
  }
}

const showForm = ref(false)
const editingId = ref<string | null>(null)

const form = ref({
  name: '',
  description: '',
  task: '',
  inputExample: '',
  outputExample: '',
  tools: [] as string[],
})

const availableTools = ref<{ name: string; type: string }[]>([])
async function loadAvailTools(): Promise<void> {
  try {
    const res = await fetch('http://localhost:8000/api/v1/tools')
    if (res.ok) availableTools.value = await res.json()
  } catch {}
}
loadAvailTools()

function resetForm(): void {
  form.value = {
    name: '',
    description: '',
    task: '',
    inputExample: '',
    outputExample: '',
    tools: [],
  }
  editingId.value = null
}

const toolsOpen = ref(false)
function toggleTool(t: string): void {
  const idx = form.value.tools.indexOf(t)
  if (idx >= 0) form.value.tools.splice(idx, 1)
  else form.value.tools.push(t)
}

function openNew(): void {
  resetForm()
  showForm.value = true
}

function openEdit(id: string): void {
  const def = store.agentDefinitions.find((a) => a.id === id)
  if (!def) return
  editingId.value = id
  form.value = {
    name: def.name,
    description: def.description,
    task: def.task,
    inputExample: def.inputSchema.example,
    outputExample: def.outputSchema.example,
    tools: [...def.tools],
  }
  showForm.value = true
}

const saving = ref(false)

async function save(): Promise<void> {
  saving.value = true
  try {
    const body = {
      name: form.value.name,
      description: form.value.description,
      task: form.value.task,
      input_schema: { type: 'str', example: form.value.inputExample },
      output_schema: { type: 'str', example: form.value.outputExample },
      tools: form.value.tools,
    }

    if (editingId.value) {
      // Update via API
      const res = await fetch(`${API_BASE}/agent-definitions/${editingId.value}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (res.ok) {
        const d = await res.json()
        store.updateAgentDefinition(editingId.value, {
          id: d.id,
          name: d.name,
          description: d.description,
          task: d.task,
          inputSchema: d.input_schema,
          outputSchema: d.output_schema,
          tools: d.tools || [],
          createdAt: d.created_at,
          updatedAt: d.updated_at,
        })
      }
    } else {
      // Create via API
      const res = await fetch(`${API_BASE}/agent-definitions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (res.ok) {
        const d = await res.json()
        store.addAgentDefinition({
          id: d.id,
          name: d.name,
          description: d.description,
          task: d.task,
          inputSchema: d.input_schema,
          outputSchema: d.output_schema,
          tools: d.tools || [],
          createdAt: d.created_at,
          updatedAt: d.updated_at,
        })
      }
    }
    showForm.value = false
    resetForm()
  } finally {
    saving.value = false
  }
}

async function remove(id: string): Promise<void> {
  try {
    const res = await fetch(`${API_BASE}/agent-definitions/${id}`, { method: 'DELETE' })
    if (res.ok) {
      store.removeAgentDefinition(id)
    }
  } catch {}
}
</script>

<template>
  <div class="p-6">
    <div class="flex items-center justify-between mb-6">
      <h1 class="text-2xl font-bold">Agent 节点管理</h1>
      <button
        class="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90"
        @click="openNew"
      >
        + 新建 Agent
      </button>
    </div>

    <!-- 定义列表 -->
    <div v-if="store.agentDefinitions.length === 0" class="text-center py-12 text-muted-foreground">
      暂无 Agent 定义，点击上方按钮创建第一个 Agent
    </div>

    <div v-else class="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      <div
        v-for="def in store.agentDefinitions"
        :key="def.id"
        class="border rounded-lg p-4 hover:shadow-sm transition-shadow"
      >
        <h3 class="font-semibold">{{ def.name }}</h3>
        <p class="text-sm text-muted-foreground mt-1">{{ def.description }}</p>
        <div class="mt-3 text-xs text-muted-foreground">
          <div><strong>任务：</strong>{{ def.task }}</div>
          <div class="mt-1"><strong>工具：</strong>{{ def.tools.length || '默认' }}</div>
        </div>
        <div class="flex gap-2 mt-3">
          <button class="text-xs text-primary hover:underline" @click="openEdit(def.id)">编辑</button>
          <button class="text-xs text-destructive hover:underline" @click="remove(def.id)">删除</button>
        </div>
      </div>
    </div>

    <!-- 创建/编辑对话框（简易版） -->
    <Teleport to="body">
      <div
        v-if="showForm"
        class="fixed inset-0 bg-black/40 flex items-center justify-center z-50"
        @click.self="showForm = false"
      >
        <div class="bg-card rounded-xl shadow-xl w-full max-w-lg p-6 mx-4">
          <h2 class="text-lg font-semibold mb-4">
            {{ editingId ? '编辑 Agent' : '新建 Agent' }}
          </h2>
          <div class="space-y-3">
            <div>
              <label class="text-sm font-medium">名称</label>
              <input v-model="form.name" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm" />
            </div>
            <div>
              <label class="text-sm font-medium">简介</label>
              <input v-model="form.description" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm" />
            </div>
            <div>
              <label class="text-sm font-medium">任务描述</label>
              <textarea
                v-model="form.task"
                class="w-full mt-1 px-3 py-2 rounded-lg border text-sm"
                rows="3"
              />
            </div>
            <div class="grid grid-cols-2 gap-3">
              <div>
                <label class="text-sm font-medium">输入示例</label>
                <textarea v-model="form.inputExample" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm" rows="2" />
              </div>
              <div>
                <label class="text-sm font-medium">输出示例</label>
                <textarea v-model="form.outputExample" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm" rows="2" />
              </div>
            </div>
            <div class="relative">
              <label class="text-sm font-medium">工具</label>
              <button type="button" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm text-left flex items-center justify-between hover:bg-muted/30" @click="toolsOpen=!toolsOpen">
                <span v-if="form.tools.length===0" class="text-muted-foreground">选择工具…</span>
                <span v-else>已选 {{ form.tools.length }} 个</span>
                <span class="text-xs text-muted-foreground">{{ toolsOpen ? '▲' : '▼' }}</span>
              </button>
              <div v-if="toolsOpen" class="absolute z-10 mt-1 w-full border rounded-lg bg-card shadow-lg p-2 max-h-48 overflow-y-auto">
                <div v-if="availableTools.length===0" class="text-xs text-muted-foreground text-center py-4">暂无可用工具</div>
                <div v-for="t in availableTools" :key="t.name" class="flex items-center gap-2 px-2 py-1.5 rounded text-xs cursor-pointer hover:bg-muted/50" @click="toggleTool(t.name)">
                  <input type="checkbox" :checked="form.tools.includes(t.name)" class="rounded border-gray-300 pointer-events-none" />
                  <span>{{ t.name }}</span>
                  <span class="text-muted-foreground ml-auto text-[10px]">{{ t.type }}</span>
                </div>
              </div>
            </div>
          </div>
          <div class="flex justify-end gap-2 mt-6">
            <button
              class="px-4 py-2 rounded-lg border text-sm hover:bg-muted"
              @click="showForm = false"
            >
              取消
            </button>
            <button
              class="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90"
              @click="save"
            >
              保存
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

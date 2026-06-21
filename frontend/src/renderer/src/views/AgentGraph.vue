<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { VueFlow, useVueFlow, Handle, Position, type Node, type Edge, type Connection } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import { useAgentStore } from '@/stores/agent'
import { useRouter } from 'vue-router'
import { logger } from '@/lib/logger'

const router = useRouter()
const store = useAgentStore()
const vueFlow = useVueFlow({ id: 'agent-canvas' })

onMounted(() => {
  store.loadAgentDefinitions()
  loadSettings()
  loadCustomProviders()
  // 恢复画布状态（从其它页面返回时）
  if (store.currentGraph.nodes.length > 0) {
    vueFlow.setNodes(store.currentGraph.nodes as any[])
    vueFlow.setEdges(store.currentGraph.edges as any[])
  }
  // 监听 VueFlow 变化同步到 store
  vueFlow.onNodesChange(() => { syncToStore() })
  vueFlow.onEdgesChange(() => { syncToStore() })
})

onBeforeUnmount(() => {
  syncToStore()
})

function syncToStore(): void {
  store.currentGraph.nodes = vueFlow.getNodes.value as any
  store.currentGraph.edges = vueFlow.getEdges.value as any
}

// ===== 左侧面板选项卡 =====
const panelTab = ref<'nodes' | 'settings'>('nodes')

// ===== 设置 =====
const settings = ref<Record<string, string>>({})
const settingsLoading = ref(false)
const settingsSaving = ref(false)
const settingsMsg = ref('')

// ===== 自定义提供商 =====
const customProviders = ref<any[]>([])
const showProviderForm = ref(false)
const editingProviderId = ref<string | null>(null)
const providerForm = ref({ name: '', model: '', base_url: '', api_key: '' })
const savingProvider = ref(false)

async function loadCustomProviders(): Promise<void> {
  try {
    const res = await fetch('http://localhost:8000/api/v1/settings/custom-providers?_t=' + Date.now())
    if (res.ok) {
      const data = await res.json()
      customProviders.value = data.providers || []
    }
  } catch {}
}

function openNewProvider(): void {
  editingProviderId.value = null
  providerForm.value = { name: '', model: '', base_url: '', api_key: '' }
  showProviderForm.value = true
}

function openEditProvider(p: any): void {
  editingProviderId.value = p.id
  providerForm.value = { name: p.name, model: p.model, base_url: p.base_url, api_key: p.api_key }
  showProviderForm.value = true
}

async function saveProvider(): Promise<void> {
  savingProvider.value = true
  try {
    const body = { name: providerForm.value.name, model: providerForm.value.model, base_url: providerForm.value.base_url, api_key: providerForm.value.api_key }
    const url = editingProviderId.value
      ? `http://localhost:8000/api/v1/settings/custom-providers/${editingProviderId.value}`
      : 'http://localhost:8000/api/v1/settings/custom-providers'
    const res = await fetch(url, {
      method: editingProviderId.value ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (res.ok) {
      showProviderForm.value = false
      await loadCustomProviders()
    }
  } finally { savingProvider.value = false }
}

async function deleteProvider(id: string): Promise<void> {
  if (!confirm('确定删除此提供商？')) return
  const r = await fetch(`http://localhost:8000/api/v1/settings/custom-providers/${id}`, { method: 'DELETE' })
  if (r.ok) {
    await loadCustomProviders()
  } else {
    const text = await r.text().catch(() => '未知错误')
    alert('删除失败: ' + text)
  }
}

// ===== 提供商下拉选项（内置 + 自定义）=====
function allProviderOptions(): { value: string; label: string; type: string }[] {
  const builtin = [
    { value: 'deepseek', label: 'DeepSeek', type: 'builtin' },
    { value: 'openai', label: 'OpenAI', type: 'builtin' },
    { value: 'anthropic', label: 'Anthropic', type: 'builtin' },
    { value: 'gemini', label: 'Gemini', type: 'builtin' },
    { value: 'openai-compatible', label: '第三方 (OpenAI 兼容)', type: 'builtin' },
  ]
  const custom = customProviders.value.map((p: any) => ({
    value: p.id,
    label: `${p.name} ⚡`,
    type: 'custom',
  }))
  return [...builtin, ...custom]
}

async function loadSettings(): Promise<void> {
  settingsLoading.value = true
  try {
    const res = await fetch('http://localhost:8000/api/v1/settings?_t=' + Date.now())
    if (res.ok) {
      const data = await res.json()
      settings.value = data.settings || {}
    }
  } catch { /* ignore */ }
  finally {
    settingsLoading.value = false
    onProviderChange()
  }
}

const modelPlaceholder = ref('deepseek-chat')

function onProviderChange(): void {
  const p = settings.value['default_llm_provider']
  // Check if it's a custom provider
  const cp = customProviders.value.find((c: any) => c.id === p)
  if (cp) {
    modelPlaceholder.value = cp.model || '模型名称'
    return
  }
  const placeholders: Record<string, string> = {
    deepseek: 'deepseek-chat',
    openai: 'gpt-4o',
    anthropic: 'claude-sonnet-4-20250514',
    gemini: 'gemini-2.5-flash',
    'openai-compatible': '自定义模型名',
  }
  modelPlaceholder.value = placeholders[p] || '模型名称'
}

async function saveSettings(): Promise<void> {
  settingsSaving.value = true
  settingsMsg.value = ''
  try {
    const res = await fetch('http://localhost:8000/api/v1/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ settings: settings.value }),
    })
    if (res.ok) {
      // 保存后重新加载确认（加时间戳防缓存）
      const r2 = await fetch('http://localhost:8000/api/v1/settings?_t=' + Date.now())
      if (r2.ok) {
        const d2 = await r2.json()
        console.log('[settings] 保存后加载:', JSON.stringify(d2.settings).slice(0, 300))
        settings.value = d2.settings || {}
      }
      settingsMsg.value = '已保存'
      setTimeout(() => { settingsMsg.value = '' }, 2000)
    } else {
      settingsMsg.value = '保存失败'
    }
  } catch {
    settingsMsg.value = '保存失败'
  }
  finally { settingsSaving.value = false }
}

// ===== 拖拽 =====
const isDraggingOver = ref(false)

function onDragStart(event: DragEvent, payload: string): void {
  event.dataTransfer!.setData('application/agent-node', payload)
  event.dataTransfer!.effectAllowed = 'move'
}

function onDragOver(event: DragEvent): void {
  event.preventDefault()
  isDraggingOver.value = true
}

function onDragLeave(): void { isDraggingOver.value = false }

function onDrop(event: DragEvent): void {
  event.preventDefault()
  isDraggingOver.value = false
  const raw = event.dataTransfer?.getData('application/agent-node')
  if (!raw) return
  const data = JSON.parse(raw)
  const pos = vueFlow.screenToFlowCoordinate({ x: event.clientX, y: event.clientY })
  const id = `n-${crypto.randomUUID().slice(0, 6)}`

  if (data.type === 'preset') {
    vueFlow.addNodes([{ id, type: 'custom', position: pos, label: data.nodeType === 'START' ? '开始' : '结束', data: { nodeType: data.nodeType, agentRef: null, config: {} } }])
  } else if (data.type === 'agent') {
    vueFlow.addNodes([{ id, type: 'custom', position: pos, label: data.name, data: { nodeType: 'NORMAL', agentRef: data.agentId, config: {} } }])
  }
  store.markDirty()
}

// ===== 节点选择 & 属性面板 =====
const selectedNode = ref<Node | null>(null)
const selectedEdge = ref<Edge | null>(null)
const editingLabel = ref('')
const editingCondition = ref('')
const nodeNotes = ref('')
const nodeProvider = ref('')
const nodeModel = ref('')
const nodeTools = ref<string[]>([])
const availableTools = ref<{name:string;type:string}[]>([])
const toolsDropdownOpen = ref(false)

async function loadAvailableTools(): Promise<void> {
  try {
    const res = await fetch('http://localhost:8000/api/v1/tools')
    if (res.ok) availableTools.value = await res.json()
  } catch {}
}

function toggleTool(toolName: string): void {
  const idx = nodeTools.value.indexOf(toolName)
  if (idx >= 0) nodeTools.value.splice(idx, 1)
  else nodeTools.value.push(toolName)
  updateNodeConfig()
}

function onNodeClick(event: { node: Node }): void {
  selectedNode.value = event.node
  selectedEdge.value = null
  editingLabel.value = event.node.label as string
  const cfg = (event.node.data as any)?.config || {}
  nodeNotes.value = cfg.notes || ''
  nodeProvider.value = cfg.provider || ''
  nodeModel.value = cfg.model || ''
  nodeTools.value = cfg.tools || []
  loadAvailableTools()
}

function onEdgeClick(event: { edge: Edge }): void {
  selectedEdge.value = event.edge
  selectedNode.value = null
  editingLabel.value = event.edge.label as string || ''
  const ed = (event.edge.data as any) || {}
  editingCondition.value = ed.condition || ''
}

function setEdgeType(type: string): void {
  if (!selectedEdge.value) return
  if (!selectedEdge.value.data) selectedEdge.value.data = {}
  if (type === 'normal') {
    (selectedEdge.value.data as any).edgeType = 'normal'
    ;(selectedEdge.value.data as any).condition = ''
    editingCondition.value = ''
  } else {
    (selectedEdge.value.data as any).edgeType = 'conditional'
  }
  store.markDirty()
}

function updateEdgeCondition(): void {
  if (!selectedEdge.value) return
  if (!selectedEdge.value.data) selectedEdge.value.data = {}
  ;(selectedEdge.value.data as any).condition = editingCondition.value
  store.markDirty()
}

function deselectAll(): void {
  selectedNode.value = null
  selectedEdge.value = null
  vueFlow.deselectAll()
}

function updateNodeLabel(): void {
  if (selectedNode.value) {
    vueFlow.updateNode(selectedNode.value.id, { label: editingLabel.value })
    store.markDirty()
  }
}

function updateNodeConfig(): void {
  if (!selectedNode.value) return
  const data = selectedNode.value.data as any
  if (!data.config) data.config = {}
  data.config.notes = nodeNotes.value
  data.config.provider = nodeProvider.value
  data.config.model = nodeModel.value
  data.config.tools = [...nodeTools.value]
  store.markDirty()
}

function updateEdgeLabel(): void {
  if (selectedEdge.value) {
    vueFlow.updateEdge(selectedEdge.value.id, { label: editingLabel.value })
    store.markDirty()
  }
}

function deleteSelectedNode(): void {
  if (selectedNode.value) {
    vueFlow.removeNodes([selectedNode.value])
    selectedNode.value = null
    store.markDirty()
  }
}

function deleteSelectedEdge(): void {
  if (selectedEdge.value) {
    vueFlow.removeEdges([selectedEdge.value])
    selectedEdge.value = null
    store.markDirty()
  }
}

// ===== 连线 =====
vueFlow.onConnect((connection: Connection) => {
  if (connection.source && connection.target) {
    vueFlow.addEdges([{
      id: `e-${connection.source}-${connection.target}`,
      source: connection.source,
      target: connection.target,
      animated: true,
      label: '',
      style: { stroke: '#6366f1', strokeWidth: 2 },
      data: { condition: '', edgeType: 'normal' },
    }])
    store.markDirty()
  }
})

// ===== 图管理（保存/加载/新建） =====
const showSaveDialog = ref(false)
const showLoadDialog = ref(false)
const graphName = ref('')
const graphDesc = ref('')
const saving = ref(false)
const loading = ref(false)
const loadError = ref('')

function openSaveDialog(): void {
  try {
    graphName.value = store.currentGraph.name || '未命名工作流'
    graphDesc.value = ''
    showSaveDialog.value = true
  } catch (e) {
    console.error('openSaveDialog error:', e)
    alert('打开保存对话框失败: ' + e)
  }
}

async function doSave(): Promise<void> {
  logger.info('doSave 开始', { name: graphName.value, nodeCount: vueFlow.getNodes.value.length })
  saving.value = true
  try {
    const vueNodes = vueFlow.getNodes.value
    const vueEdges = vueFlow.getEdges.value
    logger.info('VueFlow 节点/边数量', { nodes: vueNodes.length, edges: vueEdges.length })

    store.currentGraph.nodes = vueNodes as any
    store.currentGraph.edges = vueEdges as any

    if (vueNodes.length === 0) {
      logger.warn('画布为空')
      alert('画布为空，请先拖拽节点')
      return
    }

    const id = await store.saveGraph(graphName.value, graphDesc.value)
    logger.info('saveGraph 返回', { id })

    if (id) {
      showSaveDialog.value = false
    } else {
      logger.error('保存失败: saveGraph 返回 null')
      alert('保存失败，请查看 logs/frontend.log')
    }
  } catch (e: any) {
    logger.error('保存异常', { message: e.message, stack: e.stack?.slice(0, 300) })
    alert('保存出错: ' + e.message + '，请查看 logs/frontend.log')
  } finally {
    saving.value = false
    logger.info('doSave 结束')
  }
}

async function openLoadDialog(): Promise<void> {
  loadError.value = ''
  await store.loadGraphs()
  showLoadDialog.value = true
}

async function doLoad(id: string): Promise<void> {
  loading.value = true
  try {
    const ok = await store.loadGraph(id)
    if (ok) {
      // 替换 VueFlow 内容
      vueFlow.setNodes(store.currentGraph.nodes as any)
      vueFlow.setEdges(store.currentGraph.edges as any)
      showLoadDialog.value = false
    } else {
      loadError.value = '加载失败'
    }
  } finally {
    loading.value = false
  }
}

async function doDelete(id: string): Promise<void> {
  if (confirm('确定删除此工作流？')) {
    await store.deleteGraph(id)
  }
}

function doNew(): void {
  if (store.isDirty && !confirm('有未保存的修改，确定新建？')) return
  store.resetGraph()
  vueFlow.setNodes([])
  vueFlow.setEdges([])
}

// ===== 运行工作流 =====
const showRunDialog = ref(false)
const runInput = ref('')
const running = ref(false)
const runResult = ref<any>(null)
const runError = ref('')
const runTab = ref<'output' | 'debug'>('output')

async function openRunDialog(): Promise<void> {
  // 先确保已保存
  if (!store.currentGraph.id) {
    graphName.value = store.currentGraph.name
    graphDesc.value = ''
    const vueNodes = vueFlow.getNodes.value
    const vueEdges = vueFlow.getEdges.value
    store.currentGraph.nodes = vueNodes as any
    store.currentGraph.edges = vueEdges as any
    const id = await store.saveGraph(graphName.value, graphDesc.value)
    if (!id) { runError.value = '请先保存工作流'; return }
  }
  runInput.value = ''
  runResult.value = null
  runError.value = ''
  runTab.value = 'output'
  showRunDialog.value = true
}

async function doRun(): Promise<void> {
  running.value = true
  runResult.value = null
  runError.value = ''

  try {
    // 先保存最新状态（包括工具配置、备注等）到数据库
    store.currentGraph.nodes = vueFlow.getNodes.value as any
    store.currentGraph.edges = vueFlow.getEdges.value as any
    const savedId = await store.saveGraph(
      store.currentGraph.name || '未命名工作流', ''
    )
    if (!savedId) { runError.value = '保存失败'; return }
    const gid = store.currentGraph.id  // saveGraph 更新了 id

    const url = `http://localhost:8000/api/v1/graphs/${gid}/execute`
    console.log('[doRun] POST', url)

    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        graph_id: gid,
        inputs: { input: runInput.value },
      }),
    })

    if (!res.ok) {
      const text = await res.text()
      throw new Error(`执行失败 (${res.status}): ${text.slice(0, 300)}`)
    }

    runResult.value = await res.json()
    runError.value = ''
  } catch (e: any) {
    console.error('[doRun] error:', e)
    runError.value = e.message
    runResult.value = null
  } finally {
    running.value = false
  }
}

// ===== 样式辅助 =====
function nodeTypeColor(t: string): string {
  if (t === 'START') return 'border-emerald-400 bg-emerald-50'
  if (t === 'END') return 'border-red-400 bg-red-50'
  return 'border-blue-400 bg-white'
}
function nodeBadgeColor(t: string): string {
  if (t === 'START') return 'bg-emerald-500 text-white'
  if (t === 'END') return 'bg-red-500 text-white'
  return 'bg-blue-500 text-white'
}
function nodeIcon(t: string): string {
  if (t === 'START') return '▶'
  if (t === 'END') return '■'
  return '⚙'
}
</script>

<template>
  <div class="flex h-full flex-col overflow-hidden">
    <!-- ===== 顶部工具栏 ===== -->
    <div class="h-11 border-b bg-card flex items-center gap-2 px-3 shrink-0">
      <span class="font-semibold text-sm truncate max-w-[180px]" :title="store.currentGraph.name">
        {{ store.currentGraph.name }}
      </span>
      <span v-if="store.isDirty" class="text-[10px] text-amber-500 font-medium">● 未保存</span>
      <span v-else-if="store.currentGraph.id" class="text-[10px] text-green-500 font-medium">已保存</span>

      <div class="ml-auto flex items-center gap-1">
        <button class="px-2.5 py-1 rounded text-xs font-medium border hover:bg-muted transition-colors" @click="doNew">新建</button>
        <button class="px-2.5 py-1 rounded text-xs font-medium border hover:bg-muted transition-colors" @click="openSaveDialog">保存</button>
        <button class="px-2.5 py-1 rounded text-xs font-medium border hover:bg-muted transition-colors" @click="openLoadDialog">打开</button>
        <button class="px-3 py-1 rounded text-xs font-bold border border-emerald-400 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 transition-colors" @click="openRunDialog">▶ 运行</button>
        <button class="px-2.5 py-1 rounded text-xs font-medium border hover:bg-muted transition-colors" @click="() => vueFlow.fitView()">适应</button>
      </div>
    </div>

    <div class="flex flex-1 overflow-hidden">
      <!-- ===== 左侧：节点面板 / 设置 ===== -->
      <aside class="w-52 border-r bg-card flex flex-col shrink-0 overflow-y-auto">
        <!-- 选项卡 -->
        <div class="flex border-b">
          <button class="flex-1 py-2 text-xs font-medium text-center transition-colors" :class="panelTab==='nodes'?'bg-card border-b-2 border-primary text-foreground':'text-muted-foreground hover:text-foreground bg-muted/30'" @click="panelTab='nodes'">节点</button>
          <button class="flex-1 py-2 text-xs font-medium text-center transition-colors" :class="panelTab==='settings'?'bg-card border-b-2 border-primary text-foreground':'text-muted-foreground hover:text-foreground bg-muted/30'" @click="panelTab='settings';loadSettings();loadCustomProviders()">设置</button>
        </div>

        <!-- 节点面板 -->
        <template v-if="panelTab==='nodes'">
          <div class="px-3 py-2 border-b">
            <h4 class="text-[10px] font-medium text-muted-foreground mb-1.5 uppercase">基础</h4>
            <div class="space-y-1">
              <div draggable="true" class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border-2 border-emerald-400 bg-emerald-50 cursor-grab active:cursor-grabbing text-xs hover:shadow-sm" @dragstart="onDragStart($event, JSON.stringify({type:'preset',nodeType:'START'}))">
                <span class="text-emerald-600 font-bold text-[10px]">▶</span><span>开始</span>
              </div>
              <div draggable="true" class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border-2 border-red-400 bg-red-50 cursor-grab active:cursor-grabbing text-xs hover:shadow-sm" @dragstart="onDragStart($event, JSON.stringify({type:'preset',nodeType:'END'}))">
                <span class="text-red-600 font-bold text-[10px]">■</span><span>结束</span>
              </div>
            </div>
          </div>
          <div class="px-3 py-2 flex-1">
            <h4 class="text-[10px] font-medium text-muted-foreground mb-1.5 uppercase">节点</h4>
            <div v-if="store.agentDefinitions.length === 0" class="text-[10px] text-muted-foreground text-center py-4">
              暂无定义<br/><router-link to="/agents" class="text-primary hover:underline">去创建</router-link>
            </div>
            <div v-else class="space-y-1">
              <div v-for="def in store.agentDefinitions" :key="def.id" draggable="true" class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border-2 border-blue-400 bg-white cursor-grab active:cursor-grabbing text-xs hover:shadow-sm" @dragstart="onDragStart($event, JSON.stringify({type:'agent',agentId:def.id,name:def.name}))">
                <span class="text-blue-600 text-[10px]">⚙</span>
                <div class="min-w-0"><div class="truncate font-medium">{{ def.name }}</div></div>
              </div>
            </div>
          </div>
        </template>

        <!-- 设置面板 -->
        <template v-if="panelTab==='settings'">
          <div class="px-3 py-3 space-y-3 text-sm overflow-y-auto flex-1">
            <div v-if="settingsLoading" class="text-xs text-muted-foreground text-center py-4">加载中…</div>
            <template v-else>
              <div>
                <label class="text-[10px] font-medium text-muted-foreground block mb-0.5">默认 LLM 提供商</label>
                <select v-model="settings['default_llm_provider']" class="w-full px-2 py-1.5 rounded-lg border text-xs" @change="onProviderChange">
                  <optgroup label="内置提供商">
                    <option v-for="opt in allProviderOptions().filter(o=>o.type==='builtin')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
                  </optgroup>
                  <optgroup v-if="allProviderOptions().filter(o=>o.type==='custom').length" label="自定义提供商">
                    <option v-for="opt in allProviderOptions().filter(o=>o.type==='custom')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
                  </optgroup>
                </select>
              </div>
              <div>
                <label class="text-[10px] font-medium text-muted-foreground block mb-0.5">模型名称</label>
                <input v-model="settings['default_llm_model']" class="w-full px-2 py-1.5 rounded-lg border text-xs" :placeholder="modelPlaceholder" />
              </div>
              <!-- 第三方 API 时显示 Base URL -->
              <div v-if="settings['default_llm_provider']==='openai-compatible'" class="border border-amber-200 rounded-lg p-2.5 bg-amber-50">
                <label class="text-[10px] font-medium text-amber-700 block mb-0.5">API Base URL</label>
                <input v-model="settings['openai_base_url']" class="w-full px-2 py-1.5 rounded-lg border text-xs bg-white" placeholder="https://api.xxx.com/v1" />
                <p class="text-[9px] text-amber-600 mt-1">填写第三方服务的完整 API 地址，以 /v1 结尾</p>
              </div>
              <div>
                <label class="text-[10px] font-medium text-muted-foreground block mb-0.5">Temperature</label>
                <input v-model="settings['temperature']" type="number" step="0.1" min="0" max="2" class="w-full px-2 py-1.5 rounded-lg border text-xs" />
              </div>
              <div>
                <label class="text-[10px] font-medium text-muted-foreground block mb-0.5">Max Tokens</label>
                <input v-model="settings['max_tokens']" type="number" step="1" min="1" class="w-full px-2 py-1.5 rounded-lg border text-xs" />
              </div>

              <div class="border-t pt-3 mt-3">
                <h5 class="text-[10px] font-medium text-muted-foreground mb-2 uppercase">API 密钥</h5>
                <div class="space-y-2">
                  <div><label class="text-[10px] text-muted-foreground">DeepSeek</label><input v-model="settings['deepseek_api_key']" type="password" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="sk-..." /></div>
                  <div><label class="text-[10px] text-muted-foreground">OpenAI / 第三方</label><input v-model="settings['openai_api_key']" type="password" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="sk-..." /></div>
                  <div><label class="text-[10px] text-muted-foreground">Anthropic</label><input v-model="settings['anthropic_api_key']" type="password" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="sk-ant-..." /></div>
                  <div><label class="text-[10px] text-muted-foreground">Gemini</label><input v-model="settings['gemini_api_key']" type="password" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="..." /></div>
                </div>
              </div>

              <!-- 自定义提供商 -->
              <div class="border-t pt-3 mt-3">
                <div class="flex items-center justify-between mb-2">
                  <h5 class="text-[10px] font-medium text-muted-foreground uppercase">自定义提供商</h5>
                  <button class="text-[10px] text-primary hover:underline" @click="openNewProvider">+ 添加</button>
                </div>
                <div v-if="customProviders.length===0" class="text-[10px] text-muted-foreground text-center py-2">暂无自定义提供商</div>
                <div v-for="cp in customProviders" :key="cp.id" class="border rounded-lg p-2 mb-1.5 text-[10px]">
                  <div class="font-medium">{{ cp.name }}</div>
                  <div class="text-muted-foreground mt-0.5 truncate">{{ cp.model }} · {{ cp.base_url }}</div>
                  <div class="flex gap-2 mt-1">
                    <button class="text-primary hover:underline" @click="openEditProvider(cp)">编辑</button>
                    <button class="text-red-500 hover:underline" @click="deleteProvider(cp.id)">删除</button>
                  </div>
                </div>
              </div>

              <button class="w-full px-3 py-2 bg-primary text-primary-foreground rounded-lg text-xs font-medium hover:opacity-90 disabled:opacity-50 transition-opacity" :disabled="settingsSaving" @click="saveSettings">
                {{ settingsSaving ? '保存中…' : '保存设置' }}
              </button>
              <div v-if="settingsMsg" class="text-xs text-center" :class="settingsMsg==='已保存'?'text-emerald-600':'text-red-500'">{{ settingsMsg }}</div>
            </template>
          </div>
        </template>
      </aside>

    <!-- 自定义提供商对话框 -->
    <Teleport to="body">
      <div v-if="showProviderForm" class="fixed inset-0 bg-black/40 flex items-center justify-center z-50" @click.self="showProviderForm=false">
        <div class="bg-card rounded-xl shadow-xl w-full max-w-sm p-5 mx-4">
          <h2 class="text-sm font-semibold mb-3">{{ editingProviderId ? '编辑' : '添加' }}自定义提供商</h2>
          <div class="space-y-3 text-sm">
            <div><label class="text-[10px] font-medium">名称</label><input v-model="providerForm.name" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="如 硅基流动" /></div>
            <div><label class="text-[10px] font-medium">模型名称</label><input v-model="providerForm.model" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="如 Qwen/Qwen2.5-7B-Instruct" /></div>
            <div><label class="text-[10px] font-medium">API Base URL</label><input v-model="providerForm.base_url" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="https://api.xxx.com/v1" /></div>
            <div><label class="text-[10px] font-medium">API Key</label><input v-model="providerForm.api_key" type="password" class="w-full mt-0.5 px-2 py-1.5 rounded-lg border text-xs" placeholder="sk-..." /></div>
          </div>
          <div class="flex justify-end gap-2 mt-4">
            <button class="px-3 py-1.5 rounded-lg border text-xs hover:bg-muted" @click="showProviderForm=false">取消</button>
            <button class="px-3 py-1.5 bg-primary text-primary-foreground rounded-lg text-xs hover:opacity-90 disabled:opacity-50" :disabled="savingProvider||!providerForm.name||!providerForm.model||!providerForm.base_url" @click="saveProvider">{{ savingProvider ? '保存中…' : '保存' }}</button>
          </div>
        </div>
      </div>
    </Teleport>

      <!-- ===== 中间：画布 ===== -->
      <div class="flex-1 relative" :class="{'bg-blue-50/30':isDraggingOver}" @drop="onDrop" @dragover="onDragOver" @dragleave="onDragLeave">
        <VueFlow id="agent-canvas" class="h-full" :default-zoom="1" :min-zoom="0.2" :max-zoom="4" @node-click="onNodeClick" @edge-click="onEdgeClick" @pane-click="deselectAll">
          <Background :gap="20" :size="1" color="#e2e8f0" />
          <Controls />

          <!-- 自定义节点 -->
          <template #node-custom="p">
            <div class="px-3 py-2 rounded-xl border-2 shadow-sm min-w-[140px] cursor-pointer transition-shadow hover:shadow-md relative" :class="nodeTypeColor((p.data as any)?.nodeType||'NORMAL')">
              <!-- 输入端口（顶部），从上一个节点连线过来 -->
              <Handle type="target" :position="Position.Top" class="!w-3 !h-3 !border-2 !border-white !bg-blue-400" />
              <div class="flex items-center gap-1 mb-0.5">
                <span class="text-[10px] px-1 py-0.5 rounded font-bold" :class="nodeBadgeColor((p.data as any)?.nodeType||'NORMAL')">{{ nodeIcon((p.data as any)?.nodeType||'NORMAL') }} {{ (p.data as any)?.nodeType||'NORMAL' }}</span>
              </div>
              <div class="text-sm font-semibold leading-tight">{{ p.label }}</div>
              <div v-if="(p.data as any)?.agentRef" class="text-[10px] text-muted-foreground truncate mt-0.5">{{ store.agentDefinitions.find(d=>d.id===(p.data as any)?.agentRef)?.name||'未知' }}</div>
              <div v-if="(p.data as any)?.config?.notes" class="text-[9px] text-muted-foreground mt-0.5 italic border-t pt-0.5">{{ (p.data as any).config.notes.slice(0,30) }}</div>
              <!-- 输出端口（底部），连到下一个节点 -->
              <Handle type="source" :position="Position.Bottom" class="!w-3 !h-3 !border-2 !border-white !bg-blue-400" />
            </div>
          </template>

          <!-- 连线标签 -->
          <template #edge-label="p">
            <div v-if="(p.data as any)?.edgeType==='conditional' || p.label" class="text-[10px] px-1.5 py-0.5 rounded border shadow-sm whitespace-nowrap"
              :class="(p.data as any)?.edgeType==='conditional' ? 'bg-rose-50 border-rose-200 text-rose-600' : 'bg-white text-muted-foreground'"
            >
              {{ (p.data as any)?.edgeType==='conditional' ? '🔀 ' : '' }}{{ p.label || '条件' }}
            </div>
          </template>
        </VueFlow>

        <!-- 空状态 -->
        <div v-if="vueFlow.getNodes.value.length===0" class="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div class="text-center text-muted-foreground"><div class="text-3xl mb-2">⚡</div><p class="text-sm">从左侧拖拽节点到画布</p><p class="text-xs mt-1">连线定义执行顺序</p></div>
        </div>
      </div>

      <!-- ===== 右侧：属性面板 ===== -->
      <aside v-if="selectedNode" class="w-72 border-l bg-card overflow-y-auto shrink-0">
        <div class="px-4 py-3 border-b flex items-center justify-between"><h3 class="font-semibold text-sm">节点属性</h3><button class="text-xs text-muted-foreground hover:text-foreground" @click="deselectAll">✕</button></div>
        <div class="p-4 space-y-3 text-sm">
          <div><label class="text-xs text-muted-foreground block mb-0.5">类型</label><span class="inline-block px-2 py-0.5 rounded text-xs font-medium" :class="nodeBadgeColor((selectedNode.data as any)?.nodeType||'NORMAL')">{{ (selectedNode.data as any)?.nodeType||'NORMAL' }}</span></div>
          <div><label class="text-xs text-muted-foreground block mb-0.5">标签</label><input v-model="editingLabel" class="w-full px-2.5 py-1.5 rounded-lg border text-sm" @input="updateNodeLabel" @change="store.markDirty()" /></div>

          <!-- Agent 引用 -->
          <div v-if="(selectedNode.data as any)?.nodeType==='NORMAL'">
            <label class="text-xs text-muted-foreground block mb-0.5">关联 Agent</label>
            <select :value="(selectedNode.data as any)?.agentRef||''" class="w-full px-2.5 py-1.5 rounded-lg border text-sm" @change="(e)=>{const t=(e.target as HTMLSelectElement).value;(selectedNode.data as any).agentRef=t||null;store.markDirty()}">
              <option value="">— 未关联 —</option>
              <option v-for="d in store.agentDefinitions" :key="d.id" :value="d.id">{{ d.name }}</option>
            </select>
          </div>

          <!-- 备注 -->
          <div><label class="text-xs text-muted-foreground block mb-0.5">备注</label><textarea v-model="nodeNotes" class="w-full px-2.5 py-1.5 rounded-lg border text-sm min-h-[60px]" placeholder="节点说明…" @input="updateNodeConfig" /></div>

          <!-- LLM 配置（NORMAL 节点） -->
          <div v-if="(selectedNode.data as any)?.nodeType==='NORMAL'">
            <label class="text-xs text-muted-foreground block mb-1">LLM 配置</label>
            <div class="grid grid-cols-2 gap-2">
              <div><select v-model="nodeProvider" class="w-full px-2 py-1.5 rounded-lg border text-xs" @change="updateNodeConfig">
                <option value="">默认</option>
                <optgroup label="内置">
                  <option v-for="opt in allProviderOptions().filter(o=>o.type==='builtin')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
                </optgroup>
                <optgroup v-if="allProviderOptions().filter(o=>o.type==='custom').length" label="自定义">
                  <option v-for="opt in allProviderOptions().filter(o=>o.type==='custom')" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
                </optgroup>
              </select></div>
              <div><input v-model="nodeModel" class="w-full px-2 py-1.5 rounded-lg border text-xs" placeholder="模型名" @input="updateNodeConfig" /></div>
            </div>
          </div>

          <!-- 工具（下拉多选） -->
          <div v-if="(selectedNode.data as any)?.nodeType==='NORMAL'" class="relative">
            <label class="text-xs text-muted-foreground block mb-1">工具</label>
            <button type="button" class="w-full px-2.5 py-1.5 rounded-lg border text-xs text-left flex items-center justify-between hover:bg-muted/30" @click="toolsDropdownOpen=!toolsDropdownOpen">
              <span v-if="nodeTools.length===0" class="text-muted-foreground">选择工具…</span>
              <span v-else>已选 {{ nodeTools.length }} 个</span>
              <span class="text-muted-foreground">{{ toolsDropdownOpen ? '▲' : '▼' }}</span>
            </button>
            <div v-if="toolsDropdownOpen" class="absolute z-10 mt-1 w-full border rounded-lg bg-card shadow-lg p-1.5 max-h-40 overflow-y-auto">
              <div v-if="availableTools.length===0" class="text-[10px] text-muted-foreground text-center py-3">暂无可用工具</div>
              <div v-for="t in availableTools" :key="t.name" class="flex items-center gap-2 px-2 py-1.5 rounded text-[11px] cursor-pointer hover:bg-muted/50" @click="toggleTool(t.name)">
                <input type="checkbox" :checked="nodeTools.includes(t.name)" class="rounded border-gray-300 pointer-events-none" />
                <span>{{ t.name }}</span>
                <span class="text-muted-foreground ml-auto text-[10px]">{{ t.type }}</span>
              </div>
            </div>
          </div>

          <!-- 位置 -->
          <div><label class="text-xs text-muted-foreground block mb-0.5">位置</label><div class="grid grid-cols-2 gap-2"><div><span class="text-[10px] text-muted-foreground">X</span><input :value="Math.round(selectedNode.position.x)" class="w-full px-2 py-1 rounded border text-xs" readonly /></div><div><span class="text-[10px] text-muted-foreground">Y</span><input :value="Math.round(selectedNode.position.y)" class="w-full px-2 py-1 rounded border text-xs" readonly /></div></div></div>

          <button class="w-full px-3 py-1.5 rounded-lg border border-red-200 text-red-600 text-xs hover:bg-red-50" @click="deleteSelectedNode">删除节点</button>
        </div>
      </aside>

      <!-- ===== 右侧：连线属性面板 ===== -->
      <aside v-else-if="selectedEdge" class="w-72 border-l bg-card overflow-y-auto shrink-0">
        <div class="px-4 py-3 border-b flex items-center justify-between"><h3 class="font-semibold text-sm">连线属性</h3><button class="text-xs text-muted-foreground hover:text-foreground" @click="deselectAll">✕</button></div>
        <div class="p-4 space-y-3 text-sm">
          <div><label class="text-xs text-muted-foreground block mb-0.5">来源</label><div class="text-sm font-medium">{{ selectedEdge.source }}</div></div>
          <div><label class="text-xs text-muted-foreground block mb-0.5">目标</label><div class="text-sm font-medium">{{ selectedEdge.target }}</div></div>

          <!-- 边类型 -->
          <div>
            <label class="text-xs text-muted-foreground block mb-0.5">类型</label>
            <div class="flex gap-2">
              <button class="flex-1 px-2 py-1.5 rounded-lg border text-xs transition-colors" :class="(selectedEdge.data as any)?.edgeType==='conditional' ? 'border bg-card text-muted-foreground' : 'border-blue-400 bg-blue-50 text-blue-700'" @click="setEdgeType('normal')">普通</button>
              <button class="flex-1 px-2 py-1.5 rounded-lg border text-xs transition-colors" :class="(selectedEdge.data as any)?.edgeType==='conditional' ? 'border-blue-400 bg-blue-50 text-blue-700' : 'border bg-card text-muted-foreground'" @click="setEdgeType('conditional')">条件</button>
            </div>
          </div>

          <div><label class="text-xs text-muted-foreground block mb-0.5">标签</label><input v-model="editingLabel" class="w-full px-2.5 py-1.5 rounded-lg border text-sm" placeholder="边说明" @input="updateEdgeLabel" /></div>

          <!-- 条件输入 -->
          <div v-if="(selectedEdge.data as any)?.edgeType==='conditional'">
            <label class="text-xs text-muted-foreground block mb-0.5">路由条件</label>
            <textarea v-model="editingCondition" class="w-full px-2.5 py-1.5 rounded-lg border text-xs min-h-[50px]" placeholder="例如：输出包含错误信息时走此路径" @input="updateEdgeCondition" />
            <p class="text-[10px] text-muted-foreground mt-1">条件满足时走此边，不满足时走其他边</p>
          </div>

          <button class="w-full px-3 py-1.5 rounded-lg border border-red-200 text-red-600 text-xs hover:bg-red-50" @click="deleteSelectedEdge">删除连线</button>
        </div>
      </aside>
    </div>

    <!-- ===== 保存对话框 ===== -->
    <Teleport to="body">
      <div v-if="showSaveDialog" class="fixed inset-0 bg-black/40 flex items-center justify-center z-50" @click.self="showSaveDialog=false">
        <div class="bg-card rounded-xl shadow-xl w-full max-w-md p-5 mx-4">
          <h2 class="text-base font-semibold mb-3">保存工作流</h2>
          <div class="space-y-3">
            <div><label class="text-xs font-medium">名称</label><input v-model="graphName" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm" /></div>
            <div><label class="text-xs font-medium">描述</label><textarea v-model="graphDesc" class="w-full mt-1 px-3 py-2 rounded-lg border text-sm min-h-[60px]" /></div>
          </div>
          <div class="flex justify-end gap-2 mt-4">
            <button class="px-4 py-2 rounded-lg border text-sm hover:bg-muted" @click="showSaveDialog=false">取消</button>
            <button class="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90 disabled:opacity-50" :disabled="saving||!graphName.trim()" @click="doSave">{{saving?'保存中…':'保存'}}</button>
          </div>
        </div>
      </div>
    </Teleport>

    <!-- ===== 加载对话框 ===== -->
    <Teleport to="body">
      <div v-if="showLoadDialog" class="fixed inset-0 bg-black/40 flex items-start justify-center z-50 pt-12" @click.self="showLoadDialog=false">
        <div class="bg-card rounded-xl shadow-xl w-full max-w-xl mx-4 max-h-[70vh] flex flex-col">
          <div class="p-4 border-b shrink-0"><h2 class="text-base font-semibold">打开工作流</h2></div>
          <div v-if="loadError" class="px-4 pt-2 text-xs text-red-500">{{ loadError }}</div>
          <div class="p-4 overflow-y-auto flex-1 space-y-2">
            <div v-if="store.savedGraphs.length===0" class="text-center py-8 text-sm text-muted-foreground">暂无保存的工作流</div>
            <div v-for="g in store.savedGraphs" :key="g.id" class="flex items-center justify-between p-3 rounded-lg border hover:bg-muted/30 transition-colors">
              <div class="min-w-0 flex-1">
                <div class="font-medium text-sm truncate">{{ g.name }}</div>
                <div class="text-xs text-muted-foreground truncate">{{ g.description || '无描述' }} · {{ g.node_count || 0 }} 节点</div>
              </div>
              <div class="flex gap-1.5 shrink-0 ml-3">
                <button class="px-3 py-1.5 rounded text-xs font-medium border bg-primary text-primary-foreground hover:opacity-90" :disabled="loading" @click="doLoad(g.id)">{{ loading?'…':'打开' }}</button>
                <button class="px-2 py-1.5 rounded text-xs border hover:bg-red-50 hover:text-red-600" @click="doDelete(g.id)">删除</button>
              </div>
            </div>
          </div>
          <div class="p-3 border-t shrink-0 flex justify-end"><button class="px-4 py-2 rounded-lg border text-sm hover:bg-muted" @click="showLoadDialog=false">关闭</button></div>
        </div>
      </div>
    </Teleport>

    <!-- ===== 运行对话框 ===== -->
    <Teleport to="body">
      <div v-if="showRunDialog" class="fixed inset-0 bg-black/40 flex items-start justify-center z-50 pt-12" @click.self="showRunDialog = false">
        <div class="bg-card rounded-xl shadow-xl w-full max-w-2xl mx-4 max-h-[80vh] flex flex-col">
          <div class="p-4 border-b shrink-0 flex items-center justify-between">
            <h2 class="text-base font-semibold">▶ 运行工作流</h2>
            <span class="text-xs text-muted-foreground">{{ store.currentGraph.name }}</span>
          </div>

          <!-- 输入区域 -->
          <div class="p-4 border-b shrink-0">
            <label class="text-xs font-medium mb-1 block">输入文本</label>
            <div class="flex gap-2">
              <textarea v-model="runInput" class="flex-1 px-3 py-2 rounded-lg border text-sm min-h-[60px]" placeholder="输入要处理的内容…" />
              <button class="px-5 py-2 bg-emerald-500 text-white rounded-lg text-sm font-bold hover:bg-emerald-600 transition-colors disabled:opacity-50 shrink-0 self-end" :disabled="running" @click="doRun">
                {{ running ? '运行中…' : '▶ 运行' }}
              </button>
            </div>
            <div v-if="runError" class="mt-2 text-xs text-red-500 bg-red-50 border border-red-200 rounded-lg p-2">{{ runError }}</div>
          </div>

          <!-- 结果区域 + 调试 -->
          <div v-if="runResult" class="p-4 overflow-y-auto flex-1 space-y-3">
            <!-- 状态 -->
            <div class="flex items-center gap-2">
              <span class="text-xs font-medium">状态：</span>
              <span class="text-xs px-2 py-0.5 rounded-full font-medium" :class="runResult.status === 'success' ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'">
                {{ runResult.status === 'success' ? '✅ 成功' : '❌ 失败' }}
              </span>
              <span class="text-xs text-muted-foreground">执行节点：{{ (runResult.node_sequence || []).join(' → ') }}</span>
            </div>

            <!-- 选项卡：结果 / 调试 -->
            <div class="flex border-b">
              <button class="px-3 py-1.5 text-xs font-medium transition-colors" :class="runTab==='output'?'border-b-2 border-primary text-foreground':'text-muted-foreground'" @click="runTab='output'">结果</button>
              <button class="px-3 py-1.5 text-xs font-medium transition-colors" :class="runTab==='debug'?'border-b-2 border-primary text-foreground':'text-muted-foreground'" @click="runTab='debug'">调试</button>
            </div>

            <!-- 结果视图 -->
            <template v-if="runTab==='output'">
              <div v-for="(output, nodeId) in (runResult.outputs || {})" :key="nodeId" class="border rounded-lg overflow-hidden">
                <div class="bg-muted px-3 py-1.5 text-xs font-medium border-b flex items-center gap-2">
                  <span class="w-2 h-2 rounded-full bg-blue-400" /> {{ nodeId }}
                </div>
                <pre class="p-3 text-xs whitespace-pre-wrap bg-slate-50 max-h-48 overflow-y-auto">{{ output }}</pre>
              </div>
              <div v-if="runResult.final_output" class="border border-emerald-200 rounded-lg overflow-hidden">
                <div class="bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 border-b border-emerald-200">最终输出</div>
                <pre class="p-3 text-xs whitespace-pre-wrap bg-white max-h-64 overflow-y-auto">{{ runResult.final_output }}</pre>
              </div>
            </template>

            <!-- 调试视图 -->
            <template v-if="runTab==='debug'">
              <div v-for="(logs, nodeId) in (runResult.debug || {})" :key="nodeId" class="border rounded-lg overflow-hidden">
                <div class="bg-amber-50 px-3 py-1.5 text-xs font-medium border-b flex items-center gap-2 text-amber-800">
                  <span>🔍</span> {{ nodeId }} · {{ logs.length }} 条消息
                </div>
                <div class="p-2 space-y-1.5 max-h-80 overflow-y-auto bg-slate-50">
                  <div v-for="(msg, i) in logs" :key="i" class="text-[11px] rounded px-2 py-1.5 border"
                    :class="{
                      'bg-blue-50 border-blue-200': msg.type==='SystemMessage',
                      'bg-green-50 border-green-200': msg.type==='HumanMessage',
                      'bg-purple-50 border-purple-200': msg.type==='AIMessage',
                      'bg-amber-50 border-amber-200': msg.type==='ToolMessage',
                      'bg-rose-50 border-rose-300 text-rose-700': msg.type==='ForceTool' || msg.type==='RouteDecision',
                    }"
                  >
                    <div class="font-medium text-[10px] text-muted-foreground mb-0.5">
                      <span v-if="msg.type==='ForceTool'">⚡ 强制调用工具</span>
                      <span v-else-if="msg.type==='RouteDecision'">🔀 {{ msg.content }}</span>
                      <span v-else>{{ msg.type.replace('Message','') }}</span>
                      <span v-if="msg.tool_calls" class="ml-1 text-amber-600">→ 调用工具: {{ msg.tool_calls.map((t:any)=>t.name).join(', ') }}</span>
                    </div>
                    <div v-if="msg.type!=='RouteDecision'" class="whitespace-pre-wrap break-words leading-relaxed">{{ msg.content.slice(0,500) }}{{ msg.content.length>500 ? '…' : '' }}</div>
                    <div v-if="msg.tool_calls" class="mt-1 text-[10px] text-amber-700">
                      <div v-for="tc in msg.tool_calls" :key="tc.name" class="mt-0.5">
                        → {{ tc.name }}({{ JSON.stringify(tc.args) }})
                      </div>
                    </div>
                  </div>
                </div>
              </div>
              <div v-if="!runResult.debug || Object.keys(runResult.debug).length===0" class="text-xs text-muted-foreground text-center py-4">暂无调试信息</div>
            </template>
          </div>

          <!-- 关闭按钮 -->
          <div class="p-3 border-t shrink-0 flex justify-end">
            <button class="px-4 py-2 rounded-lg border text-sm hover:bg-muted" @click="showRunDialog = false">关闭</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

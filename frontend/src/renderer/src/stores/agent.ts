import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { AgentDefinition, AgentNode, AgentEdge, AgentGraph as AgentGraphType } from '@/types/agent'

const log = (msg: string, data?: any) => {
  const d = data ? ' | ' + JSON.stringify(data).slice(0, 300) : ''
  fetch('http://localhost:8000/api/v1/log', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ level: 'info', message: `[store] ${msg}`, data: d }),
  }).catch(() => {})
}

const API_BASE = 'http://localhost:8000/api/v1'

export interface GraphSummary {
  id: string
  name: string
  description: string
  node_count?: number
  created_at: string
  updated_at: string
}

export const useAgentStore = defineStore('agent', () => {
  // ===== Agent 定义 =====
  const agentDefinitions = ref<AgentDefinition[]>([])

  async function loadAgentDefinitions(): Promise<void> {
    try {
      const res = await fetch(`${API_BASE}/agent-definitions`)
      if (res.ok) {
        const data = await res.json()
        agentDefinitions.value = data.map((d: any) => ({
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
    } catch (e) {
      console.error('Failed to load agent definitions', e)
    }
  }

  function addAgentDefinition(def: AgentDefinition): void {
    agentDefinitions.value.push(def)
  }

  function updateAgentDefinition(id: string, updates: Partial<AgentDefinition>): void {
    const idx = agentDefinitions.value.findIndex((a) => a.id === id)
    if (idx !== -1) {
      agentDefinitions.value[idx] = { ...agentDefinitions.value[idx], ...updates }
    }
  }

  function removeAgentDefinition(id: string): void {
    agentDefinitions.value = agentDefinitions.value.filter((a) => a.id !== id)
  }

  // ===== 图状态 =====
  const currentGraph = ref<AgentGraphType>({
    id: '',
    name: '未命名工作流',
    nodes: [],
    edges: []
  })
  const isDirty = ref(false)   // 是否有未保存的修改
  const savedGraphs = ref<GraphSummary[]>([])

  function setGraphMeta(id: string, name: string): void {
    currentGraph.value.id = id
    currentGraph.value.name = name
  }

  function markDirty(): void {
    isDirty.value = true
  }

  function markClean(): void {
    isDirty.value = false
  }

  function resetGraph(): void {
    currentGraph.value = { id: '', name: '未命名工作流', nodes: [], edges: [] }
    isDirty.value = false
  }

  // ===== 图持久化（API） =====
  async function saveGraph(name: string, description: string = ''): Promise<string | null> {
    console.log('[saveGraph] started', { name, nodeCount: currentGraph.value.nodes.length })

    try {
      // 每次保存生成新 ID 避免 UNIQUE 冲突
      const idMap = new Map<string, string>()
      const newId = () => { const id = crypto.randomUUID().slice(0, 8); return `n-${id}` }

      const nodes = currentGraph.value.nodes.map((n) => {
        const oldId = n.id
        const newNid = newId()
        idMap.set(oldId, newNid)
        return {
          id: newNid,
          label: n.label,
          node_type: (n as any).data?.nodeType || 'NORMAL',
          agent_ref: (n as any).data?.agentRef || null,
          config: (n as any).data?.config || {},
          position_x: n.position?.x ?? 0,
          position_y: n.position?.y ?? 0,
        }
      })

      const edges = currentGraph.value.edges.map((e) => ({
        id: `e-${crypto.randomUUID().slice(0, 8)}`,
        source: idMap.get(e.source) || e.source,
        target: idMap.get(e.target) || e.target,
        label: (e as any).label || '',
        condition: (e as any).data?.condition || (e as any).condition || '',
      }))

      const body = { name, description, nodes, edges }

      // 如果有已有图 ID，先删掉旧数据再创建（避免 UNIQUE 冲突）
      if (currentGraph.value.id) {
        console.log('[saveGraph] deleting old graph:', currentGraph.value.id)
        await fetch(`${API_BASE}/graphs/${currentGraph.value.id}`, { method: 'DELETE' })
      }

      console.log('[saveGraph] creating new graph')
      const res = await fetch(`${API_BASE}/graphs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      console.log('[saveGraph] response', { status: res.status, ok: res.ok })

      if (!res.ok) {
        const text = await res.text().catch(() => 'no body')
        console.error('[saveGraph] error response', { status: res.status, body: text.slice(0, 500) })
        throw new Error(`Save failed: ${res.status}`)
      }

      const data = await res.json()
      console.log('[saveGraph] success', { id: data.id })
      currentGraph.value.id = data.id
      currentGraph.value.name = data.name
      isDirty.value = false
      return data.id
    } catch (e: any) {
      console.error('[saveGraph] caught', e)
      return null
    }
  }

  async function loadGraphs(): Promise<void> {
    try {
      const res = await fetch(`${API_BASE}/graphs`)
      if (res.ok) {
        const graphs = await res.json()
        savedGraphs.value = graphs.map((g: any) => ({
          id: g.id,
          name: g.name,
          description: g.description,
          node_count: g.nodes?.length || 0,
          created_at: g.created_at,
          updated_at: g.updated_at,
        }))
      }
    } catch (e) {
      console.error('Failed to load graphs', e)
    }
  }

  async function loadGraph(id: string): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/graphs/${id}`)
      if (!res.ok) throw new Error(`Load failed: ${res.status}`)
      const data = await res.json()

      // 转换 API 格式 → VueFlow 格式
      const vueNodes = (data.nodes || []).map((n: any) => {
        // 如果 agent_ref 为空，尝试按节点名自动匹配 Agent 定义
        let agentRef = n.agent_ref
        if (!agentRef && n.node_type === 'NORMAL') {
          const matched = agentDefinitions.value.find(
            (d) => d.name === n.label
          )
          if (matched) agentRef = matched.id
        }
        return {
          id: n.id,
          type: 'custom' as const,
          position: { x: n.position_x, y: n.position_y },
          label: n.label,
          data: {
            nodeType: n.node_type,
            agentRef,
            config: n.config || {},
            notes: n.config?.notes || '',
            provider: n.config?.provider || '',
            model: n.config?.model || '',
            tools: n.config?.tools || [],
          },
        }
      })
      const vueEdges = (data.edges || []).map((e: any) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label || '',
        animated: true,
        style: { stroke: '#6366f1', strokeWidth: 2 },
        data: {
          condition: e.condition || '',
          edgeType: e.condition ? 'conditional' : 'normal',
        },
      }))

      currentGraph.value = {
        id: data.id,
        name: data.name,
        nodes: vueNodes as any,
        edges: vueEdges as any,
      }
      isDirty.value = false
      return true
    } catch (e) {
      console.error('Load graph failed', e)
      return false
    }
  }

  async function deleteGraph(id: string): Promise<boolean> {
    try {
      const res = await fetch(`${API_BASE}/graphs/${id}`, { method: 'DELETE' })
      if (!res.ok) throw new Error(`Delete failed: ${res.status}`)
      savedGraphs.value = savedGraphs.value.filter((g) => g.id !== id)
      if (currentGraph.value.id === id) resetGraph()
      return true
    } catch (e) {
      console.error('Delete failed', e)
      return false
    }
  }

  return {
    agentDefinitions,
    loadAgentDefinitions,
    addAgentDefinition,
    updateAgentDefinition,
    removeAgentDefinition,
    currentGraph,
    isDirty,
    savedGraphs,
    setGraphMeta,
    markDirty,
    markClean,
    resetGraph,
    saveGraph,
    loadGraphs,
    loadGraph,
    deleteGraph,
  }
})

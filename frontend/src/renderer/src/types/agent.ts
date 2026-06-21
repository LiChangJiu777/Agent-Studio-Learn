// ===== Agent 定义（模板） =====
export interface AgentDefinition {
  id: string
  name: string
  description: string
  task: string
  inputSchema: {
    type: string
    example: string
  }
  outputSchema: {
    type: string
    example: string
  }
  tools: string[]
  createdAt: string
  updatedAt: string
}

// ===== Agent 图节点 =====
export type NodeType = 'START' | 'END' | 'NORMAL'

export interface AgentNode {
  id: string
  type: NodeType
  label: string
  agentRef: string // reference to AgentDefinition.id
  config: Record<string, unknown> // per-node configuration overrides
  position: { x: number; y: number }
}

// ===== Agent 图边 =====
export interface AgentEdge {
  id: string
  source: string
  target: string
  label?: string
  condition?: string
}

// ===== Agent 图 =====
export interface AgentGraph {
  id: string
  name: string
  nodes: AgentNode[]
  edges: AgentEdge[]
}

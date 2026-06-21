<script setup lang="ts">
import { ref, onMounted } from 'vue'

interface ToolItem {
  name: string
  description: string
  type: 'builtin' | 'custom'
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  enabled: boolean
  created_at: string | null
}

const API_BASE = 'http://localhost:8000/api/v1'
const tools = ref<ToolItem[]>([])
const loading = ref(false)

// ===== 加载工具列表 =====
async function loadTools(): Promise<void> {
  try {
    const res = await fetch(`${API_BASE}/tools`)
    if (res.ok) {
      tools.value = await res.json()
    }
  } catch (e) {
    console.error('Failed to load tools', e)
  }
}

onMounted(loadTools)

// ===== 创建工具 =====
const showCreateDialog = ref(false)
const toolDescription = ref('')
const toolNameHint = ref('')
const generating = ref(false)

// 生成结果
const generatedCode = ref('')
const generatedName = ref('')
const generatedDesc = ref('')
const generatedInputSchema = ref('')
const generatedOutputSchema = ref('')
const showResult = ref(false)

// 测试
const testArgs = ref('{}')
const testing = ref(false)
const testResult = ref('')
const testError = ref('')

// 安装
const installing = ref(false)
const installMessage = ref('')

// 根据 JSON Schema 生成示例输入
function makeSampleFromSchema(schema: any): Record<string, any> {
  if (!schema || !schema.properties) return {}
  const sample: Record<string, any> = {}
  for (const [key, prop] of Object.entries<any>(schema.properties)) {
    // 有默认值就用默认值
    if (prop.default !== undefined) { sample[key] = prop.default; continue }
    // 有示例就用示例
    if (prop.example !== undefined) { sample[key] = prop.example; continue }
    // 根据类型生成示例
    if (prop.type === 'string') sample[key] = '示例' + key
    else if (prop.type === 'integer' || prop.type === 'number') sample[key] = 1
    else if (prop.type === 'boolean') sample[key] = true
    else if (prop.type === 'array') sample[key] = []
    else if (prop.type === 'object') sample[key] = {}
    // required 字段放到前面
  }
  // 把 required 字段排前面
  const required = schema.required || []
  const ordered: Record<string, any> = {}
  for (const k of required) { if (k in sample) ordered[k] = sample[k] }
  for (const k of Object.keys(sample)) { if (!required.includes(k)) ordered[k] = sample[k] }
  return ordered
}

async function generateTool(): Promise<void> {
  if (!toolDescription.value.trim()) return

  generating.value = true
  showResult.value = false
  testResult.value = ''
  testError.value = ''
  installMessage.value = ''

  try {
    const res = await fetch(`${API_BASE}/tools/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        description: toolDescription.value,
        name_hint: toolNameHint.value || null,
      }),
    })

    if (!res.ok) {
      const err = await res.text()
      throw new Error(err)
    }

    const data = await res.json()
    generatedName.value = data.name
    generatedDesc.value = data.description
    generatedCode.value = data.source_code
    generatedInputSchema.value = JSON.stringify(data.input_schema, null, 2)
    generatedOutputSchema.value = JSON.stringify(data.output_schema, null, 2)
    // 根据 schema 生成示例输入参数
    testArgs.value = JSON.stringify(makeSampleFromSchema(data.input_schema), null, 2)
    showResult.value = true
  } catch (e: any) {
    testError.value = `生成失败: ${e.message}`
    showResult.value = true
  } finally {
    generating.value = false
  }
}

async function testTool(): Promise<void> {
  testing.value = true
  testResult.value = ''
  testError.value = ''

  let parsedArgs = {}
  try {
    parsedArgs = JSON.parse(testArgs.value || '{}')
  } catch {
    testError.value = '参数格式错误，请输入合法 JSON'
    testing.value = false
    return
  }

  try {
    const res = await fetch(`${API_BASE}/tools/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: generatedName.value,
        source_code: generatedCode.value,
        arguments: parsedArgs,
      }),
    })

    const data = await res.json()
    if (data.success) {
      testResult.value = JSON.stringify(data.result, null, 2)
    } else {
      testError.value = data.error || '测试执行失败'
    }
  } catch (e: any) {
    testError.value = `请求失败: ${e.message}`
  } finally {
    testing.value = false
  }
}

const fixing = ref(false)
const fixPrompt = ref('')

async function fixTool(): Promise<void> {
  fixing.value = true
  try {
    const res = await fetch(`${API_BASE}/tools/fix`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: generatedName.value,
        source_code: generatedCode.value,
        error: testError.value,
        prompt: fixPrompt.value,
      }),
    })
    if (!res.ok) throw new Error(await res.text())
    const data = await res.json()
    generatedCode.value = data.source_code
    if (data.name) generatedName.value = data.name
    if (data.description) generatedDesc.value = data.description
    if (data.input_schema) generatedInputSchema.value = JSON.stringify(data.input_schema, null, 2)
    if (data.output_schema) generatedOutputSchema.value = JSON.stringify(data.output_schema, null, 2)
    testError.value = ''
    testResult.value = ''
    fixPrompt.value = ''
    setTimeout(() => testTool(), 300)
  } catch (e: any) {
    testError.value = 'AI 修改失败: ' + e.message
  } finally {
    fixing.value = false
  }
}

async function installTool(): Promise<void> {
  installing.value = true
  installMessage.value = ''
  const isEdit = tools.value.some(t => t.name === generatedName.value && t.type === 'custom')
  const url = isEdit ? `${API_BASE}/tools/${generatedName.value}` : `${API_BASE}/tools/install`
  const method = isEdit ? 'PUT' : 'POST'

  try {
    const res = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        name: generatedName.value,
        description: generatedDesc.value,
        source_code: generatedCode.value,
      }),
    })

    const data = await res.json()
    if ((res.ok || res.status === 200) && data.success) {
      installMessage.value = '✅ ' + data.message
      await loadTools()
      setTimeout(() => {
        showCreateDialog.value = false
        showResult.value = false
        generatedCode.value = ''
        toolDescription.value = ''
        toolNameHint.value = ''
      }, 1500)
    } else {
      const detail = data.detail || data.message || '安装失败'
      installMessage.value = '❌ ' + detail
    }
  } catch (e: any) {
    installMessage.value = '❌ 安装失败: ' + e.message
  } finally {
    installing.value = false
  }
}

async function editTool(tool: ToolItem): Promise<void> {
  // Load source code from backend
  try {
    const res = await fetch(`${API_BASE}/tools/${tool.name}/source`)
    if (res.ok) {
      const data = await res.json()
      toolDescription.value = data.description || ''
      toolNameHint.value = tool.name
      generatedName.value = data.name
      generatedDesc.value = data.description
      generatedCode.value = data.source_code
      testArgs.value = '{}'
      testResult.value = ''
      testError.value = ''
      showResult.value = true  // 直接显示代码编辑界面
      showCreateDialog.value = true
    }
  } catch {}
}

async function deleteTool(name: string): Promise<void> {
  try {
    await fetch(`${API_BASE}/tools/${name}`, { method: 'DELETE' })
    await loadTools()
  } catch (e) {
    console.error('Delete failed', e)
  }
}
</script>

<template>
  <div class="p-6">
    <!-- 头部 -->
    <div class="flex items-center justify-between mb-6">
      <div>
        <h1 class="text-2xl font-bold">工具管理</h1>
        <p class="text-sm text-muted-foreground mt-1">
          管理和创建 Agent 可使用的工具
        </p>
      </div>
      <button
        class="px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90 transition-opacity"
        @click="showCreateDialog = true"
      >
        + 创建工具
      </button>
    </div>

    <!-- 工具列表 -->
    <div v-if="tools.length === 0" class="text-center py-12 text-muted-foreground">
      正在加载...
    </div>

    <div v-else class="border rounded-lg divide-y">
      <div
        v-for="tool in tools"
        :key="tool.name"
        class="flex items-center justify-between p-4 hover:bg-muted/30 transition-colors"
      >
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <span class="font-medium">{{ tool.name }}</span>
            <span
              class="text-xs px-2 py-0.5 rounded-full font-medium"
              :class="
                tool.type === 'builtin'
                  ? 'bg-blue-100 text-blue-700'
                  : 'bg-amber-100 text-amber-700'
              "
            >
              {{ tool.type === 'builtin' ? '内置' : '自定义' }}
            </span>
          </div>
          <p class="text-sm text-muted-foreground mt-0.5">{{ tool.description }}</p>
        </div>
        <button
          v-if="tool.type === 'custom'"
          class="text-xs text-primary hover:underline shrink-0 ml-4"
          @click="editTool(tool)"
        >
          编辑
        </button>
        <button
          v-if="tool.type === 'custom'"
          class="text-xs text-destructive hover:underline shrink-0 ml-4"
          @click="deleteTool(tool.name)"
        >
          删除
        </button>
      </div>
    </div>

    <!-- ===== 创建工具对话框 ===== -->
    <Teleport to="body">
      <div
        v-if="showCreateDialog"
        class="fixed inset-0 bg-black/40 flex items-start justify-center z-50 pt-10 pb-10"
        @click.self="showCreateDialog = false"
      >
        <div class="bg-card rounded-xl shadow-xl w-full max-w-3xl mx-4 flex flex-col max-h-[90vh]">
          <!-- 头部 -->
          <div class="p-6 border-b shrink-0">
            <h2 class="text-lg font-semibold">创建新工具</h2>
            <p class="text-sm text-muted-foreground mt-1">
              描述你需要的工具，AI 将自动生成 Python 代码
            </p>
          </div>

          <!-- 内容 -->
          <div class="p-6 overflow-y-auto flex-1 space-y-4">
            <!-- 输入区域（生成前显示） -->
            <div v-if="!showResult" class="space-y-3">
              <div>
                <label class="text-sm font-medium">工具功能描述</label>
                <div class="mt-1 mb-2 space-y-1 text-xs text-muted-foreground bg-muted/50 rounded-lg p-2.5">
                  <p>📝 详细描述工具的功能，包括：</p>
                  <p class="ml-2">• <strong>用途</strong> — 这个工具是干什么的</p>
                  <p class="ml-2">• <strong>输入</strong> — 需要什么参数（名称、类型、含义）</p>
                  <p class="ml-2">• <strong>返回</strong> — 返回什么结果（格式、字段含义）</p>
                </div>
                <textarea
                  v-model="toolDescription"
                  class="w-full mt-1 px-3 py-2 rounded-lg border text-sm min-h-[140px]"
                  placeholder="例如：获取指定城市的当前天气信息。
输入参数：city（城市名，必填）、unit（温度单位，可选，默认celsius）
返回结果：temperature（温度）、humidity（湿度）、condition（天气状况描述）"
                />
              </div>
              <div>
                <label class="text-sm font-medium">名称建议（可选）</label>
                <input
                  v-model="toolNameHint"
                  class="w-full mt-1 px-3 py-2 rounded-lg border text-sm"
                  placeholder="weather_getter"
                />
              </div>
              <button
                class="w-full px-4 py-2.5 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90 transition-opacity disabled:opacity-50"
                :disabled="generating || !toolDescription.trim()"
                @click="generateTool"
              >
                {{ generating ? 'AI 生成中...' : 'AI 生成工具代码' }}
              </button>
            </div>

            <!-- 生成结果 -->
            <div v-if="showResult" class="space-y-4">
              <!-- 工具信息 -->
              <div class="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <span class="text-muted-foreground">名称：</span>
                  <span class="font-medium">{{ generatedName }}</span>
                </div>
                <div>
                  <span class="text-muted-foreground">描述：</span>
                  <span>{{ generatedDesc }}</span>
                </div>
              </div>

              <!-- 代码预览 -->
              <div>
                <label class="text-sm font-medium mb-1 block">生成的代码</label>
                <pre class="bg-slate-900 text-slate-100 rounded-lg p-4 text-xs overflow-x-auto max-h-80 overflow-y-auto"><code>{{ generatedCode }}</code></pre>
              </div>

              <!-- 测试区域 -->
              <div class="border rounded-lg p-4 space-y-2">
                <h4 class="text-sm font-medium">测试工具</h4>
                <div class="grid grid-cols-2 gap-3">
                  <div>
                    <label class="text-xs text-muted-foreground">输入参数 (JSON)</label>
                    <input
                      v-model="testArgs"
                      class="w-full mt-1 px-2 py-1.5 rounded border text-xs font-mono"
                      placeholder='{"message": "hello"}'
                    />
                  </div>
                  <div class="flex items-end">
                    <button
                      class="px-3 py-1.5 rounded-lg border text-sm hover:bg-muted transition-colors disabled:opacity-50"
                      :disabled="testing"
                      @click="testTool"
                    >
                      {{ testing ? '执行中...' : '▶ 运行测试' }}
                    </button>
                  </div>
                </div>

                <!-- 测试结果 -->
                <div v-if="testResult" class="mt-2">
                  <label class="text-xs text-muted-foreground">测试通过 ✅</label>
                  <pre class="bg-green-50 border border-green-200 rounded-lg p-3 text-xs mt-1 overflow-x-auto"><code>{{ testResult }}</code></pre>
                </div>
                <div v-if="testError" class="mt-2">
                  <label class="text-xs text-red-500">测试失败 ❌</label>
                  <pre class="bg-red-50 border border-red-200 rounded-lg p-3 text-xs mt-1 overflow-x-auto whitespace-pre-wrap max-h-40"><code>{{ testError }}</code></pre>
                </div>

                <!-- AI 修改区（始终可用） -->
                <div class="border rounded-lg p-3 space-y-2 bg-amber-50/30">
                  <h4 class="text-xs font-medium">🤖 AI 修改代码</h4>
                  <textarea v-model="fixPrompt" class="w-full px-2.5 py-2 rounded-lg border text-xs min-h-[60px]" placeholder='例如: 成功返回success,失败返回error信息 | 把aiohttp换成httpx | 增加timeout参数默认30秒' />
                  <div class="flex gap-2">
                    <button class="px-3 py-1.5 rounded-lg border text-xs hover:bg-muted transition-colors disabled:opacity-50" :disabled="fixing || !fixPrompt.trim() && !testError" @click="fixTool">
                      {{ fixing ? '修改中…' : '🤖 执行修改' }}
                    </button>
                    <span v-if="fixPrompt && testError" class="text-[10px] text-muted-foreground self-center">将同时参考错误信息和修改要求</span>
                  </div>
                </div>
              </div>

              <!-- 操作按钮 -->
              <div class="flex gap-2">
                <button
                  class="flex-1 px-4 py-2 rounded-lg border text-sm hover:bg-muted transition-colors"
                  @click="showResult = false"
                >
                  重新描述
                </button>
                <button
                  class="flex-1 px-4 py-2 bg-primary text-primary-foreground rounded-lg text-sm hover:opacity-90 transition-opacity disabled:opacity-50"
                  :disabled="installing"
                  @click="installTool"
                >
                  {{ installing ? '安装中...' : '✓ 安装工具' }}
                </button>
              </div>

              <!-- 安装消息 -->
              <div
                v-if="installMessage"
                class="text-sm"
                :class="installMessage.startsWith('✅') ? 'text-emerald-600' : 'text-red-500'"
              >
                {{ installMessage }}
              </div>
            </div>
          </div>

          <!-- 底部关闭 -->
          <div class="p-4 border-t flex justify-end shrink-0">
            <button
              class="px-4 py-2 rounded-lg border text-sm hover:bg-muted transition-colors"
              @click="showCreateDialog = false"
            >
              关闭
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

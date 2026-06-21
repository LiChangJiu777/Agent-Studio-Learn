# Agent Studio

> 🧪 本项目用于学习 AI Agent 相关技术，是练手的实验性项目。
> 通过拖拽图编辑器可视化编排 LangGraph 工作流，深入理解 Agent、工具调用、多步推理等概念。

## 架构

```
agent-studio/
├── frontend/                    # Vue3 + TypeScript 前端
│   ├── vite.config.ts           # Vite 构建配置
│   ├── src/renderer/src/
│   │   ├── App.vue              # 可折叠侧边栏布局
│   │   ├── views/
│   │   │   ├── AgentGraph.vue   # 画布 + 面板 + 运行对话框
│   │   │   ├── AgentList.vue    # Agent 定义 CRUD
│   │   │   └── Tools.vue        # 工具管理 + AI 生成 + 测试
│   │   ├── stores/agent.ts      # Pinia 状态管理
│   │   ├── lib/logger.ts        # 前端日志系统
│   │   ├── components/ui/       # UI 组件
│   │   └── types/agent.ts       # 类型定义
│   └── electron/                # Electron 壳（可选）
│       ├── main/index.cjs
│       └── preload/index.cjs
│
├── backend/                     # FastAPI + LangGraph
│   ├── pyproject.toml           # uv 依赖管理
│   ├── app/
│   │   ├── main.py              # FastAPI 入口 + CORS
│   │   ├── config.py            # pydantic-settings
│   │   ├── database.py          # SQLAlchemy async + SQLite
│   │   ├── models/              # 数据模型（5 张表）
│   │   ├── schemas/             # Pydantic 序列化
│   │   ├── routes/              # API 路由
│   │   │   ├── agents.py        # Agent 定义 + 图 CRUD + 执行
│   │   │   ├── tools.py         # 工具生成/测试/安装/编辑
│   │   │   ├── settings.py      # 设置 + 自定义提供商
│   │   │   └── log.py           # 前端日志写入
│   │   ├── engine/
│   │   │   ├── langgraph.py     # StateGraph 编译执行
│   │   │   └── llm.py           # LLM 工厂（5 种提供商）
│   │   └── tools/
│   │       ├── base.py          # BaseTool + ToolRegistry
│   │       ├── builtin.py       # 内置工具（echo/web_search/code_executor）
│   │       ├── generator.py     # AI 代码生成器
│   │       ├── fixer.py         # AI 代码修复器
│   │       ├── loader.py        # 动态编译 + 自动安装依赖
│   │       └── registry.py      # 启动初始化
│   ├── logs/                    # 前端日志文件
│   └── .env.example
│
└── README.md
```

## 技术栈

| 层级       | 技术                                            |
| ---------- | ----------------------------------------------- |
| 前端框架   | Vue 3 + TypeScript                              |
| 图编辑器   | VueFlow                                         |
| 样式       | TailwindCSS + shadcn-vue                        |
| 状态管理   | Pinia                                           |
| 构建工具   | Vite                                            |
| 桌面壳     | Electron                                        |
| 后端框架   | FastAPI + uvicorn                               |
| 工作流引擎 | LangGraph + LangChain                           |
| ORM        | SQLAlchemy (async) + SQLite                     |
| LLM        | DeepSeek / OpenAI / Anthropic / Gemini / 自定义 |

## 快速开始

### 后端

```bash
cd backend
cp .env.example .env        # 编辑填入你的 API Key
uv sync
uv run uvicorn app.main:app --port 8000
```

API 文档：http://localhost:8000/docs

### 前端

```bash
cd frontend
npm install
npm run dev                 # 浏览器访问 http://localhost:5173
# 或带 Electron 壳
npm run electron
```

## 核心原理：可视化图 → LangGraph

前端 VueFlow 画布上的每个节点和连线，在执行时动态编译为一个 LangGraph `StateGraph`，**不是硬编码的工作流**。

```
前端 VueFlow 画布（拖拽、连线、配置）
       │
       ▼ 保存到 SQLite（节点、边、配置）
       │
       ▼ 执行时加载
       │
       ▼
backend/app/engine/langgraph.py :: execute_graph()
       │
       ├── 遍历 NORMAL 节点 → builder.add_node(id, agent_fn)
       ├── 遍历边
       │   ├── 单条出边 → builder.add_edge(source, target) 串行
       │   └── 多条出边 → 多个 add_edge 自动并行
       ├── START 节点 → _entry_ 透传节点 → 并行出边
       └── END 节点 → builder.add_edge(node, END)
       │
       ▼
app_graph.compile()
       │
       ▼
app_graph.ainvoke(state)  ← 每节点独立 LLM 对话
       │
       ▼
返回结果（各节点输出 + 完整调试消息）
```

**关键点：**

- 图结构完全由数据库里的节点和边决定，每次运行可以不同
- 串行：一个节点连一个下游 → 前一个输出作为后一个输入
- 并行：一个节点连多个下游 → 同时执行，汇聚时合并所有上游输出
- 每个 NORMAL 节点绑定一个 Agent 定义（任务描述作为系统提示词）
- 节点可配置工具 → 自动 `bind_tools()` 让 LLM 可调用
- 每个节点独立 LLM 对话，不共享上下文

### Agent 定义管理

每个 Agent 有一项专门任务，定义：

- **名称** — 如"翻译英文"
- **任务描述** — 作为 LLM 系统提示词
- **输入/输出示例** — 帮助 LLM 理解格式
- **工具列表** — 多选勾选可用工具

### 可视化工作流画布

- **拖拽创建** — 从左侧面板拖拽节点到画布
- **连线** — 拖拽节点端口建立关系
- **节点类型** — START（入口）、END（出口）、NORMAL（处理节点）
- **并行执行** — 一个节点连多个下游自动并行
- **串行执行** — 链式连接，节点输入=上游输出
- **属性面板** — 标签、Agent 关联、备注、LLM 覆盖、工具选择
- **保存/加载/新建** — 工作流持久化

### 执行引擎

- 编译为 LangGraph `StateGraph` 执行
- 每节点独立 LLM 对话
- 串行/并行/汇聚自动处理
- 工具绑定（`bind_tools`）+ 参数 schema
- 强制工具调用兜底
- 完整调试信息（每条 LLM 消息）

### 工具系统

| 工具              | 说明                   |
| ----------------- | ---------------------- |
| `echo`          | 回显输入，用于测试     |
| `web_search`    | 网络搜索（需 API Key） |
| `code_executor` | 沙箱执行 Python        |

**AI 生成工具：**

1. 描述工具功能 → AI 生成 Python 代码
2. 自动填充测试参数
3. ▶ 运行测试验证
4. 失败时 AI 自动修复代码
5. 安装到工具集

生成时自动解析 `import` → 缺失依赖自动 `uv add` 安装。

### LLM 提供商

| 提供商      | 类型     | 配置方式                    |
| ----------- | -------- | --------------------------- |
| DeepSeek    | 内置     | 环境变量 / 设置面板         |
| OpenAI      | 内置     | 环境变量 / 设置面板         |
| Anthropic   | 内置     | 环境变量 / 设置面板         |
| Gemini      | 内置     | 环境变量 + 手动装包         |
| OpenAI 兼容 | 内置     | Base URL + API Key          |
| 自定义      | 动态添加 | 名称 + 模型 + BaseURL + Key |

自定义提供商可在设置面板动态添加/删除。

### 调试功能

运行工作流后，在结果对话框切换到**调试**选项卡，可以查看每个节点的完整 LLM 对话：

```
System → 系统提示词（任务 + 备注 + 工具描述）
Human  → 节点输入
AI     → LLM 回复
ForceTool → 强制工具调用（兜底）
Tool   → 工具执行结果
```

## API 概览

| 端点                                                      | 说明            |
| --------------------------------------------------------- | --------------- |
| `GET/POST /api/v1/agent-definitions`                    | Agent 定义 CRUD |
| `GET/POST/PUT/DELETE /api/v1/graphs`                    | 工作流 CRUD     |
| `POST /api/v1/graphs/{id}/execute`                      | 执行工作流      |
| `POST /api/v1/tools/generate`                           | AI 生成工具代码 |
| `POST /api/v1/tools/test`                               | 测试工具        |
| `POST /api/v1/tools/fix`                                | AI 修复工具代码 |
| `POST /api/v1/tools/install`                            | 安装工具        |
| `PUT /api/v1/tools/{name}`                              | 更新工具        |
| `GET/DELETE /api/v1/tools/{name}/source`                | 查看/删除工具   |
| `GET/PUT /api/v1/settings`                              | 全局设置        |
| `GET/POST/PUT/DELETE /api/v1/settings/custom-providers` | 自定义提供商    |
| `POST /api/v1/log`                                      | 前端日志        |

## 数据持久化

| 数据               | 存储方式                     |
| ------------------ | ---------------------------- |
| Agent 定义         | SQLite                       |
| 工作流（节点+边）  | SQLite                       |
| 自定义工具（源码） | SQLite + 文件系统            |
| 全局设置           | SQLite                       |
| 自定义 LLM 提供商  | SQLite                       |
| 内置工具           | 内存注册                     |
| 日志               | 文件系统 (`backend/logs/`) |

重启后端后，自定义工具从数据库自动重新加载。

## 许可证

MIT

"""LangGraph execution engine for Agent Studio.

Converts a visual agent graph (nodes + edges) into a runnable LangGraph
StateGraph and executes it with proper LLM integration.
"""

import json
import copy, json, operator
from typing import Any, TypedDict, Callable, Annotated
from collections import defaultdict
from langgraph.graph import StateGraph, END
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage, message_to_dict
from langchain_core.tools import BaseTool as LangChainBaseTool

from app.models.agent import AgentGraph, GraphNode, GraphEdge, AgentDefinition
from app.engine.llm import get_llm
from app.config import settings
from app.tools.base import registry as tool_registry


# 合并器：多个节点并行写 state 时合并而不是覆盖
def _merge_dicts(a: dict, b: dict) -> dict:
    return {**a, **b}

class AgentState(TypedDict):
    """State passed through the LangGraph execution.

    Fields with Annotated reducers allow multiple parallel nodes
    to write to the same key concurrently.
    """
    input: str
    outputs: Annotated[dict[str, str], _merge_dicts]
    inputs: Annotated[dict[str, str], _merge_dicts]
    node_sequence: Annotated[list[str], operator.add]
    error: str | None
    debug: Annotated[dict[str, list[dict]], _merge_dicts]


async def execute_graph(
    graph: AgentGraph,
    nodes: list[GraphNode],
    edges: list[GraphEdge],
    definitions: dict[str, AgentDefinition],
    inputs: dict[str, Any],
    runtime_cfg: dict[str, str] | None = None,
    custom_providers: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Convert a visual agent graph to a LangGraph StateGraph and execute it.

    Args:
        graph: The agent graph metadata.
        nodes: All nodes in the graph (START, END, NORMAL).
        edges: All edges defining connections between nodes.
        definitions: Map of agent_ref -> AgentDefinition for agent lookup.
        inputs: Input data, expects {"input": "..."} or {"text": "..."}.
        runtime_cfg: Runtime settings overrides (from DB/app_settings UI).
        custom_providers: Custom provider definitions for LLM factory.

    Returns:
        Execution result with outputs from each node and the execution trace.
    """
    normal_nodes = [n for n in nodes if n.node_type.value == "NORMAL"]
    start_nodes = [n for n in nodes if n.node_type.value == "START"]
    end_nodes = [n for n in nodes if n.node_type.value == "END"]

    if not normal_nodes:
        return {"status": "error", "message": "图中没有 NORMAL 类型的节点"}

    # Build outgoing edge index: source_id -> [GraphEdge, ...]
    outgoing: dict[str, list[GraphEdge]] = defaultdict(list)
    for edge in edges:
        outgoing[edge.source].append(edge)

    # Nodes that are targets of any edge
    has_incoming = {e.target for e in edges}

    # ----- Build the StateGraph -----
    builder = StateGraph(AgentState)

    # ----- 收集入边信息（用于串行/汇聚输入）-----
    incoming: dict[str, list[GraphEdge]] = defaultdict(list)
    for edge in edges:
        incoming[edge.target].append(edge)

    # 标记哪些节点有多个 NORMAL 前驱（汇聚节点）
    fan_in_nodes: set[str] = set()
    for nid, in_edges in incoming.items():
        normal_pre = [e for e in in_edges if e.source in {x.id for x in normal_nodes}]
        if len(normal_pre) > 1:
            fan_in_nodes.add(nid)

    # ----- 收集条件边信息（给节点提示词用） -----
    node_conditions: dict[str, list[GraphEdge]] = {}
    for node in normal_nodes:
        node_outgoing = outgoing.get(node.id, [])
        if len(node_outgoing) > 1 and any(e.condition for e in node_outgoing):
            node_conditions[node.id] = [e for e in node_outgoing if e.condition]

    # Add each NORMAL node as a LangGraph node
    for node in normal_nodes:
        builder.add_node(node.id, _make_agent_node(
            node, definitions, runtime_cfg, custom_providers,
            node_conditions=node_conditions,
            fan_in_nodes=fan_in_nodes,
        ))

    # ----- 处理 START 节点 -----
    # 把 START 节点加入 LangGraph（只透传输入），其多条出边自动并行
    if start_nodes:
        sv = start_nodes[0]
        start_targets = [e.target for e in outgoing.get(sv.id, [])]
        if not start_targets:
            return {"status": "error", "message": "START 节点没有连接到任何其他节点"}

        async def _entry_pass(state: AgentState) -> dict:
            return {}

        builder.add_node("_entry_", _entry_pass)
        builder.set_entry_point("_entry_")
        for t in start_targets:
            builder.add_edge("_entry_", t)
    else:
        # No START node: find the first normal node with no incoming edges
        entry_candidates = [
            n for n in normal_nodes if n.id not in has_incoming
        ]
        if not entry_candidates:
            # Fallback: just use the first normal node
            entry_candidates = normal_nodes

        builder.set_entry_point(entry_candidates[0].id)

    # ----- Wire up edges (串行/并行/条件) -----
    for node in normal_nodes:
        node_outgoing = outgoing.get(node.id, [])

        if not node_outgoing:
            builder.add_edge(node.id, END)
            continue

        cond_edges = [e for e in node_outgoing if e.condition]
        normal_edges = [e for e in node_outgoing if not e.condition]

        # 普通边始终执行（并行）
        for e in normal_edges:
            target_is_end = any(n.id == e.target and n.node_type.value == "END" for n in end_nodes)
            builder.add_edge(node.id, END if target_is_end else e.target)

        # 条件边：根据 [ROUTE:xxx] 路由
        if cond_edges:
            route_labels = {}
            condition_map = {}
            for e in cond_edges:
                target_is_end = any(n.id == e.target and n.node_type.value == "END" for n in nodes)
                key = e.target if not target_is_end else END
                condition_map[key] = key
                route_labels[key] = e.condition

            def _make_cond_router(src_id, labels):
                def _router(state: AgentState) -> str:
                    output = state.get("outputs", {}).get(src_id, "")
                    import re
                    m = re.search(r'\[ROUTE:\s*(.+?)\]', output)
                    if m:
                        chosen = m.group(1).strip()
                        for key, label in labels.items():
                            if label == chosen or chosen.startswith(label):
                                return key
                    # 没匹配到 → 条件边都不走
                    return END
                return _router

            builder.add_conditional_edges(
                node.id,
                _make_cond_router(node.id, route_labels),
                condition_map,
            )

    # ----- Compile and execute -----
    app_graph = builder.compile()

    # Extract initial input
    initial_input = (
        inputs.get("input")
        or inputs.get("text")
        or inputs.get("message")
        or ""
    )

    result: AgentState = await app_graph.ainvoke({
        "input": initial_input,
        "outputs": {},
        "inputs": {},
        "node_sequence": [],
        "error": None,
        "debug": {},
    })

    # Build the final output：找到输出到 END 的节点，合并它们的输出
    outputs = result.get("outputs", {})
    sequence = result.get("node_sequence", [])
    end_node_ids = {e.source for e in edges if e.target in {n.id for n in end_nodes}}
    final_parts = [outputs[nid] for nid in sequence if nid in outputs and nid in end_node_ids]
    if not final_parts:
        # 没有节点显式连 END 时，用最后一个节点的输出
        final_parts = [outputs.get(sequence[-1], "")] if sequence else []

    return {
        "status": "error" if result.get("error") else "success",
        "graph_id": graph.id,
        "graph_name": graph.name,
        "node_count": len(normal_nodes),
        "edge_count": len(edges),
        "outputs": outputs,
        "node_sequence": sequence,
        "final_output": "\n\n---\n\n".join(final_parts) if len(final_parts) > 1 else (final_parts[0] if final_parts else ""),
        "error": result.get("error"),
        "debug": result.get("debug", {}),
    }


def _build_args_schema(spec: Any) -> Any:
    """Build a Pydantic model from the tool's input_schema for LangChain."""
    from pydantic import BaseModel, Field, create_model

    schema = spec.input_schema if hasattr(spec, 'input_schema') else {}
    props = schema.get("properties", {}) if isinstance(schema, dict) else {}
    required = set(schema.get("required", []) if isinstance(schema, dict) else [])

    fields = {}
    for pname, pinfo in props.items():
        ptype = pinfo.get("type", "string")
        pdesc = pinfo.get("description", "")
        default = ... if pname in required else None
        # Map JSON Schema types to Python types
        py_type = {"string": str, "integer": int, "number": float, "boolean": bool, "array": list, "object": dict}.get(ptype, str)
        fields[pname] = (py_type, Field(default=default, description=pdesc))

    return create_model(f"{spec.name}_args", **fields) if fields else None


def _load_node_tools(node: GraphNode) -> list[LangChainBaseTool]:
    """Load tools configured on a node from the global registry.

    Converts each tool into a LangChain-compatible BaseTool that the LLM
    can invoke during execution.
    """
    tool_names: list[str] = (node.config or {}).get("tools", [])
    if not tool_names:
        return []

    lc_tools = []
    for name in tool_names:
        bt = tool_registry.get(name)
        if bt is None:
            continue

        spec = bt.spec
        args_model = _build_args_schema(spec)

        class _WrappedTool(LangChainBaseTool):
            name: str = spec.name
            description: str = spec.description
            args_schema: Any = args_model

            async def _arun(self, **kwargs) -> Any:
                return await bt.run(**kwargs)

            def _run(self, **kwargs) -> Any:
                raise NotImplementedError("Sync not supported")

        lc_tools.append(_WrappedTool())
    return lc_tools


def _make_agent_node(
    node: GraphNode,
    definitions: dict[str, AgentDefinition],
    runtime_cfg: dict[str, str] | None = None,
    custom_providers: list[dict[str, Any]] | None = None,
    node_conditions: dict[str, list[GraphEdge]] | None = None,
    fan_in_nodes: set[str] | None = None,
) -> Callable[[AgentState], dict]:
    """Create a LangGraph node function for one agent node.

    The returned async function is what LangGraph calls during graph execution.
    It:
    1. Looks up the agent definition
    2. Builds a prompt from the definition's task description
    3. Calls the LLM
    4. Returns updated state with the output
    """
    async def agent_fn(state: AgentState) -> dict:
        try:
            agent_def = definitions.get(node.agent_ref or "")

            if not agent_def:
                msg = (
                    f"[{node.label}] 未找到 Agent 定义"
                    f"（ref: {node.agent_ref}）"
                )
                return _state_update(state, node.id, msg, is_fan_in)

            # ----- Build the system prompt -----
            system_parts = [
                agent_def.task
                or f"你是名为 '{agent_def.name}' 的 AI 助手。{agent_def.description}",
            ]

            input_example = agent_def.input_schema.get("example", "") if isinstance(agent_def.input_schema, dict) else ""
            if input_example:
                system_parts.append(f"\n输入格式参考：\n{input_example}")

            output_example = agent_def.output_schema.get("example", "") if isinstance(agent_def.output_schema, dict) else ""
            if output_example:
                system_parts.append(f"\n输出格式参考：\n{output_example}")

            system_content = "\n\n".join(system_parts)

            # ----- 追加节点备注到提示词 -----
            node_config = node.config or {}
            node_notes = node_config.get("notes", "")
            if node_notes:
                system_content += f"\n\n额外要求：{node_notes}"

            # ----- Get LLM (per-node config overrides global) -----
            provider = node_config.get("provider") or settings.default_llm_provider
            model = node_config.get("model") or settings.default_llm_model

            llm = get_llm(provider=provider, model=model, runtime_cfg=runtime_cfg, custom_providers=custom_providers)

            # ----- Load tools configured on this node -----
            lc_tools = _load_node_tools(node)
            if lc_tools:
                tool_desc = "\n\n你可以使用以下工具（注意：直接调用工具完成任务，不要只输出文字而不调用工具）：\n" + "\n".join(
                    f"- {t.name}: {t.description}" for t in lc_tools
                )
                system_content += tool_desc
                llm_with_tools = llm.bind_tools(lc_tools)
            else:
                llm_with_tools = llm

            # ----- 条件路由：告诉 LLM 有哪些路由可选 -----
            cond_edges = (node_conditions or {}).get(node.id, [])
            if cond_edges:
                route_labels_list = [ce.condition for ce in cond_edges if ce.condition]
                route_lines = ["\n\n根据处理结果选择以下路由，在输出末尾加上 [ROUTE:xxx]："]
                for ce in cond_edges:
                    if ce.condition:
                        route_lines.append(f"  - 如果{ce.condition}，输出 [ROUTE:{ce.condition}]")
                route_lines.append("  - 例如：输出内容末尾加上 [ROUTE:" + (route_labels_list[0] if route_labels_list else "xxx") + "]")
                system_content += "\n".join(route_lines)

            # ----- Capture all messages for debug -----
            def _snap_msg(m: Any) -> dict:
                """Convert a LangChain message to a serializable dict."""
                d = {"type": type(m).__name__, "content": str(m.content)[:2000]}
                if hasattr(m, "tool_calls") and m.tool_calls:
                    d["tool_calls"] = [
                        {"name": tc["name"], "args": tc.get("args", {})}
                        for tc in m.tool_calls
                    ]
                if hasattr(m, "tool_call_id"):
                    d["tool_call_id"] = m.tool_call_id
                if hasattr(m, "name") and m.name:
                    d["name"] = m.name
                return d

            debug_logs: list[dict] = []

            # 记录可选路由
            cond_edges_debug = (node_conditions or {}).get(node.id, [])
            route_labels_list_dbg = [ce.condition for ce in cond_edges_debug if ce.condition]
            if route_labels_list_dbg:
                debug_logs.append({
                    "type": "RouteDecision",
                    "content": "可选路由: " + ", ".join(route_labels_list_dbg),
                })

            # ----- Build message list（每个节点全新对话） -----
            messages = [SystemMessage(content=system_content)]
            debug_logs.append(_snap_msg(messages[0]))

            # 确定本节点输入：汇聚节点合并所有前驱输出，串行取最后一个
            node_outputs = state.get("outputs", {})
            is_fan_in = fan_in_nodes and node.id in fan_in_nodes
            if is_fan_in:
                # 汇聚：收集所有已执行 NORMAL 节点的输出
                parts = [v for v in node_outputs.values()]
                current_node_input = "\n\n".join(parts) if parts else state["input"]
            else:
                # 串行：取上一个执行节点的输出
                prev_seq = state.get("node_sequence", [])
                current_node_input = state["input"]
                for nid in reversed(prev_seq):
                    if nid in node_outputs:
                        current_node_input = node_outputs[nid]
                        break

            # 对工具有节点的输入包装明确指令（避免 LLM 误以为是对话）
            raw_input = current_node_input
            if lc_tools:
                wrapped = f"这是需要你处理的内容（请直接使用工具处理，不要询问用户确认）：\n\n{raw_input}"
            else:
                wrapped = raw_input
            user_msg = HumanMessage(content=wrapped)
            messages.append(user_msg)
            debug_logs.append(_snap_msg(user_msg))

            # ----- Call LLM -----
            response = await llm_with_tools.ainvoke(messages)
            debug_logs.append(_snap_msg(response))

            # ----- 检测路由标记 -----
            resp_text = str(response.content)
            route_match = __import__('re').search(r'\[ROUTE:\s*(.+?)\]', resp_text)
            if route_match:
                debug_logs.append({
                    "type": "RouteDecision",
                    "content": f"路由选择: [{route_match.group(1).strip()}]",
                })

            # ----- 如果 LLM 没调工具但有工具可用，强制追加指令 -----
            if lc_tools and not (hasattr(response, "tool_calls") and response.tool_calls):
                messages.append(response)
                messages.append(HumanMessage(content="直接调用工具处理上面的内容！不要问用户确认，不要对话，直接调用工具！"))
                response = await llm_with_tools.ainvoke(messages)
                debug_logs.append({"type": "ForceTool", "content": "强制要求使用工具"})
                debug_logs.append(_snap_msg(response))

            # ----- Handle tool calls -----
            if hasattr(response, "tool_calls") and response.tool_calls:
                tool_outputs = []
                for tc in response.tool_calls:
                    tool_name = tc["name"]
                    tool_args = tc.get("args", {})
                    tool_call_id = tc.get("id", "")

                    bt = tool_registry.get(tool_name)
                    if bt:
                        try:
                            tool_result = await bt.run(**tool_args)
                            tool_outputs.append(ToolMessage(
                                content=json.dumps(tool_result, ensure_ascii=False),
                                tool_call_id=tool_call_id,
                            ))
                        except Exception as te:
                            tool_outputs.append(ToolMessage(
                                content=f"工具执行错误: {te!s}", tool_call_id=tool_call_id,
                            ))
                    else:
                        tool_outputs.append(ToolMessage(
                            content=f"未知工具: {tool_name}", tool_call_id=tool_call_id,
                        ))

                messages.append(response)
                messages.extend(tool_outputs)
                for to in tool_outputs:
                    debug_logs.append(_snap_msg(to))
                final_response = await llm_with_tools.ainvoke(messages)
                debug_logs.append(_snap_msg(final_response))
                output = str(final_response.content)
            else:
                output = str(response.content)

            # Save debug logs to state
            debug_state = state.get("debug", {})
            debug_state[node.id] = debug_logs
            result = _state_update(state, node.id, output, is_fan_in)
            result["debug"] = debug_state
            return result

        except Exception as e:
            error_msg = f"[{node.label}] 执行出错: {type(e).__name__}: {e!s}"
            return {
                **state,
                "outputs": {**state.get("outputs", {}), node.id: error_msg},
                "inputs": {**state.get("inputs", {}), node.id: state.get("input", "")},
                "node_sequence": [*state.get("node_sequence", []), node.id],
                "error": str(e),
            }

    return agent_fn


def _state_update(
    state: AgentState,
    node_id: str,
    output: str,
    is_fan_in: bool = False,
) -> dict:
    """Convenience: build the state update dict after a node runs.
    Each node stores its own input/output for proper serial/parallel chaining.
    """
    node_outputs = state.get("outputs", {})
    if is_fan_in:
        parts = [v for v in node_outputs.values()]
        node_input = "\n\n".join(parts) if parts else state["input"]
    else:
        prev_nodes = state.get("node_sequence", [])
        node_input = state["input"]
        for nid in reversed(prev_nodes):
            if nid in node_outputs:
                node_input = node_outputs[nid]
                break

    return {
        "outputs": {**state.get("outputs", {}), node_id: output},
        "inputs": {**state.get("inputs", {}), node_id: node_input},
        "node_sequence": [*state.get("node_sequence", []), node_id],
    }


def _make_router(
    source_id: str,
    outgoing_edges: list[GraphEdge],
    normal_nodes: list[GraphNode],
) -> Callable[[AgentState], str]:
    """Create a routing function for a node with multiple outgoing edges.

    The router preferentially routes to unvisited normal nodes.
    If all have been visited, it falls back to the first available target.
    """
    normal_ids = {n.id for n in normal_nodes}
    # Prefer non-END targets
    preferred_order = [e.target for e in outgoing_edges if e.target in normal_ids]
    # Add END fallback
    all_targets = preferred_order + [
        e.target for e in outgoing_edges if e.target not in normal_ids
    ]

    def router_fn(state: AgentState) -> str:
        visited = set(state.get("node_sequence", []))
        for target in preferred_order:
            if target not in visited:
                return target
        return all_targets[-1] if all_targets else END

    return router_fn

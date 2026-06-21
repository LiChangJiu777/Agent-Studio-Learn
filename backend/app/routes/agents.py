from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.agent import (
    AgentDefinition,
    AgentGraph,
    GraphNode,
    GraphEdge,
    NodeType,
)
from app.schemas.agent import (
    AgentDefinitionCreate,
    AgentDefinitionRead,
    AgentDefinitionUpdate,
    AgentGraphCreate,
    AgentGraphRead,
    GraphNodeCreate,
    GraphNodeRead,
    GraphEdgeCreate,
    GraphEdgeRead,
    GraphExecuteRequest,
)
from app.engine.langgraph import execute_graph

router = APIRouter(prefix="/api/v1", tags=["agents"])


# ===== Agent Definitions =====
@router.get("/agent-definitions", response_model=list[AgentDefinitionRead])
async def list_definitions(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentDefinition).order_by(AgentDefinition.created_at.desc()))
    return result.scalars().all()


@router.post("/agent-definitions", response_model=AgentDefinitionRead, status_code=201)
async def create_definition(
    data: AgentDefinitionCreate, db: AsyncSession = Depends(get_db)
):
    definition = AgentDefinition(**data.model_dump())
    db.add(definition)
    await db.flush()
    await db.refresh(definition)
    return definition


@router.get("/agent-definitions/{definition_id}", response_model=AgentDefinitionRead)
async def get_definition(definition_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AgentDefinition).where(AgentDefinition.id == definition_id)
    )
    definition = result.scalar_one_or_none()
    if not definition:
        raise HTTPException(status_code=404, detail="Agent definition not found")
    return definition


@router.put("/agent-definitions/{definition_id}", response_model=AgentDefinitionRead)
async def update_definition(
    definition_id: str, data: AgentDefinitionUpdate, db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(AgentDefinition).where(AgentDefinition.id == definition_id)
    )
    definition = result.scalar_one_or_none()
    if not definition:
        raise HTTPException(status_code=404, detail="Agent definition not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(definition, key, value)

    await db.flush()
    await db.refresh(definition)
    return definition


@router.delete("/agent-definitions/{definition_id}", status_code=204)
async def delete_definition(definition_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        delete(AgentDefinition).where(AgentDefinition.id == definition_id)
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Agent definition not found")


# ===== Agent Graphs =====
@router.get("/graphs", response_model=list[AgentGraphRead])
async def list_graphs(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(AgentGraph)
        .options(
            selectinload(AgentGraph.nodes),
            selectinload(AgentGraph.edges),
        )
        .order_by(AgentGraph.created_at.desc())
    )
    return result.scalars().all()


@router.post("/graphs", response_model=AgentGraphRead, status_code=201)
async def create_graph(data: AgentGraphCreate, db: AsyncSession = Depends(get_db)):
    graph = AgentGraph(name=data.name, description=data.description)
    db.add(graph)
    await db.flush()

    nodes = []
    for n in data.nodes:
        node = GraphNode(
            id=n.id,
            graph_id=graph.id,
            label=n.label,
            node_type=NodeType(n.node_type),
            agent_ref=n.agent_ref,
            config=n.config,
            position_x=n.position_x,
            position_y=n.position_y,
        )
        db.add(node)
        nodes.append(node)

    edges = []
    for e in data.edges:
        edge = GraphEdge(
            id=e.id,
            graph_id=graph.id,
            source=e.source,
            target=e.target,
            label=e.label,
            condition=e.condition,
        )
        db.add(edge)
        edges.append(edge)

    await db.flush()
    await db.refresh(graph)
    return AgentGraphRead(
        id=graph.id,
        name=graph.name,
        description=graph.description,
        nodes=[GraphNodeRead.model_validate(n) for n in nodes],
        edges=[GraphEdgeRead.model_validate(e) for e in edges],
        created_at=graph.created_at,
        updated_at=graph.updated_at,
    )


@router.get("/graphs/{graph_id}", response_model=AgentGraphRead)
async def get_graph(graph_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AgentGraph).where(AgentGraph.id == graph_id))
    graph = result.scalar_one_or_none()
    if not graph:
        raise HTTPException(status_code=404, detail="Graph not found")

    # Load relationships
    nodes_result = await db.execute(
        select(GraphNode).where(GraphNode.graph_id == graph_id)
    )
    edges_result = await db.execute(
        select(GraphEdge).where(GraphEdge.graph_id == graph_id)
    )

    return AgentGraphRead(
        id=graph.id,
        name=graph.name,
        description=graph.description,
        nodes=[GraphNodeRead.model_validate(n) for n in nodes_result.scalars().all()],
        edges=[GraphEdgeRead.model_validate(e) for e in edges_result.scalars().all()],
        created_at=graph.created_at,
        updated_at=graph.updated_at,
    )


@router.delete("/graphs/{graph_id}", status_code=204)
async def delete_graph(graph_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(delete(AgentGraph).where(AgentGraph.id == graph_id))
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Graph not found")


# ===== Graph Execution =====
@router.post("/graphs/{graph_id}/execute")
async def run_graph(
    graph_id: str,
    request: GraphExecuteRequest,
    db: AsyncSession = Depends(get_db),
):
    # Load graph with nodes and edges
    result = await db.execute(
        select(AgentGraph).where(AgentGraph.id == graph_id)
    )
    graph = result.scalar_one_or_none()
    if not graph:
        raise HTTPException(status_code=404, detail="Graph not found")

    nodes_result = await db.execute(
        select(GraphNode).where(GraphNode.graph_id == graph_id)
    )
    edges_result = await db.execute(
        select(GraphEdge).where(GraphEdge.graph_id == graph_id)
    )

    nodes = nodes_result.scalars().all()
    edges = edges_result.scalars().all()

    # Load ALL agent definitions for auto-matching
    all_defs_result = await db.execute(select(AgentDefinition))
    all_defs = all_defs_result.scalars().all()
    all_defs_by_name = {d.name: d for d in all_defs}

    # Load agent definitions referenced by nodes + auto-match by label name
    agent_refs = {n.agent_ref for n in nodes if n.agent_ref}
    definitions: dict[str, AgentDefinition] = {}

    for n in nodes:
        ref = n.agent_ref
        if not ref and n.node_type.value == "NORMAL":
            # 按节点标签名自动匹配 Agent 定义
            matched = all_defs_by_name.get(n.label)
            if matched:
                ref = matched.id
        if ref and ref in {d.id for d in all_defs}:
            # Find the matching definition
            for d in all_defs:
                if d.id == ref:
                    definitions[ref] = d
                    break

    # Load runtime settings + custom providers for LLM factory
    from app.routes.settings import get_runtime_settings, PROVIDERS_KEY
    from app.models.setting import AppSetting
    runtime_cfg = get_runtime_settings()

    custom_providers: list[dict] = []
    cp_result = await db.execute(
        select(AppSetting).where(AppSetting.key == PROVIDERS_KEY)
    )
    cp_row = cp_result.scalar_one_or_none()
    if cp_row and cp_row.value:
        import json
        custom_providers = json.loads(cp_row.value)

    result = await execute_graph(
        graph=graph,
        nodes=nodes,
        edges=edges,
        definitions=definitions,
        inputs=request.inputs,
        runtime_cfg=runtime_cfg,
        custom_providers=custom_providers,
    )
    return result

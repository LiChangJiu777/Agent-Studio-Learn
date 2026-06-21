from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, Field


# ===== Agent Definition =====
class AgentDefinitionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    task: str = ""
    input_schema: dict[str, Any] = {"type": "str", "example": ""}
    output_schema: dict[str, Any] = {"type": "str", "example": ""}
    tools: list[str] = []


class AgentDefinitionUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    task: Optional[str] = None
    input_schema: Optional[dict[str, Any]] = None
    output_schema: Optional[dict[str, Any]] = None
    tools: Optional[list[str]] = None


class AgentDefinitionRead(BaseModel):
    id: str
    name: str
    description: str
    task: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    tools: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ===== Graph Node =====
class GraphNodeCreate(BaseModel):
    id: str
    label: str
    node_type: str = "NORMAL"
    agent_ref: Optional[str] = None
    config: dict[str, Any] = {}
    position_x: float = 0
    position_y: float = 0


class GraphNodeRead(BaseModel):
    id: str
    graph_id: str
    label: str
    node_type: str
    agent_ref: Optional[str]
    config: dict[str, Any]
    position_x: float
    position_y: float

    model_config = {"from_attributes": True}


# ===== Graph Edge =====
class GraphEdgeCreate(BaseModel):
    id: str
    source: str
    target: str
    label: Optional[str] = None
    condition: Optional[str] = None


class GraphEdgeRead(BaseModel):
    id: str
    graph_id: str
    source: str
    target: str
    label: Optional[str]
    condition: Optional[str]

    model_config = {"from_attributes": True}


# ===== Agent Graph =====
class AgentGraphCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    nodes: list[GraphNodeCreate] = []
    edges: list[GraphEdgeCreate] = []


class AgentGraphRead(BaseModel):
    id: str
    name: str
    description: str
    nodes: list[GraphNodeRead]
    edges: list[GraphEdgeRead]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ===== Graph Execution =====
class GraphExecuteRequest(BaseModel):
    graph_id: str
    inputs: dict[str, Any] = {}

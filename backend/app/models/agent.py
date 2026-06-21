import uuid
from datetime import datetime
from sqlalchemy import String, Text, JSON, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import enum


def _uuid():
    return str(uuid.uuid4())


def _now():
    return datetime.utcnow()


class NodeType(str, enum.Enum):
    START = "START"
    END = "END"
    NORMAL = "NORMAL"


class AgentDefinition(Base):
    __tablename__ = "agent_definitions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    task: Mapped[str] = mapped_column(Text, default="")
    input_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    output_schema: Mapped[dict] = mapped_column(JSON, default=dict)
    tools: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    def __repr__(self):
        return f"<AgentDefinition {self.name}>"


class AgentGraph(Base):
    __tablename__ = "agent_graphs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    nodes: Mapped[list["GraphNode"]] = relationship(
        "GraphNode", back_populates="graph", cascade="all, delete-orphan"
    )
    edges: Mapped[list["GraphEdge"]] = relationship(
        "GraphEdge", back_populates="graph", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<AgentGraph {self.name}>"


class GraphNode(Base):
    __tablename__ = "graph_nodes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    graph_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_graphs.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    node_type: Mapped[NodeType] = mapped_column(
        SAEnum(NodeType, name="node_type"), default=NodeType.NORMAL
    )
    agent_ref: Mapped[str] = mapped_column(String(36), nullable=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    position_x: Mapped[float] = mapped_column(default=0.0)
    position_y: Mapped[float] = mapped_column(default=0.0)

    graph: Mapped["AgentGraph"] = relationship("AgentGraph", back_populates="nodes")

    def __repr__(self):
        return f"<GraphNode {self.label}>"


class GraphEdge(Base):
    __tablename__ = "graph_edges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    graph_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("agent_graphs.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(
        String(36), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False
    )
    target: Mapped[str] = mapped_column(
        String(36), ForeignKey("graph_nodes.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(String(255), nullable=True)
    condition: Mapped[str] = mapped_column(Text, nullable=True)

    graph: Mapped["AgentGraph"] = relationship("AgentGraph", back_populates="edges")

    def __repr__(self):
        return f"<GraphEdge {self.source} -> {self.target}>"

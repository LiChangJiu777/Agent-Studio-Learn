"""Simple logging endpoint for frontend debug."""

import os
from datetime import datetime
from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1", tags=["debug"])

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "frontend.log")


class LogEntry(BaseModel):
    level: str = "info"
    message: str = ""
    data: str = ""


@router.post("/log")
async def write_log(entry: LogEntry):
    """Write a frontend log entry to the log file."""
    timestamp = datetime.now().isoformat()
    line = f"[{timestamp}] [{entry.level.upper()}] {entry.message}"
    if entry.data:
        line += f" | {entry.data}"
    line += "\n"
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line)
    return {"ok": True}

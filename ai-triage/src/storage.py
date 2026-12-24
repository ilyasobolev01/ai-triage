"""In-memory storage for alerts and investigations (MVP, replace with PostgreSQL later)."""
import uuid
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, field, asdict


@dataclass
class InvestigationStep:
    """Single step in agent's reasoning process."""
    tool_name: str
    arguments: dict
    result: str
    timestamp: str


@dataclass
class Investigation:
    """Investigation record with alert data and analysis results."""
    id: str
    alert_data: dict
    status: str  # "pending", "processing", "completed", "failed"
    created_at: str
    completed_at: Optional[str] = None
    report: Optional[str] = None
    steps: list[InvestigationStep] = field(default_factory=list)
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "alert_data": self.alert_data,
            "status": self.status,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "report": self.report,
            "steps": [asdict(s) for s in self.steps],
            "error": self.error
        }


class Storage:
    """Simple in-memory storage with max capacity."""

    def __init__(self, max_items: int = 100):
        self._investigations: dict[str, Investigation] = {}
        self._max_items = max_items

    def create_investigation(self, alert_data: dict) -> Investigation:
        """Create new investigation record."""
        inv = Investigation(
            id=str(uuid.uuid4()),
            alert_data=alert_data,
            status="pending",
            created_at=datetime.now().isoformat()
        )
        self._investigations[inv.id] = inv
        self._cleanup()
        return inv

    def get_investigation(self, inv_id: str) -> Optional[Investigation]:
        """Get investigation by ID."""
        return self._investigations.get(inv_id)

    def list_investigations(self, limit: int = 50) -> list[Investigation]:
        """Get recent investigations sorted by creation time."""
        items = sorted(
            self._investigations.values(),
            key=lambda x: x.created_at,
            reverse=True
        )
        return items[:limit]

    def update_investigation(self, inv_id: str, **kwargs):
        """Update investigation fields."""
        inv = self._investigations.get(inv_id)
        if not inv:
            raise ValueError(f"Investigation {inv_id} not found")

        for key, value in kwargs.items():
            if hasattr(inv, key):
                setattr(inv, key, value)

    def add_step(self, inv_id: str, step: InvestigationStep):
        """Add reasoning step to investigation."""
        inv = self._investigations.get(inv_id)
        if inv:
            inv.steps.append(step)

    def _cleanup(self):
        """Remove oldest items if over capacity."""
        if len(self._investigations) > self._max_items:
            sorted_items = sorted(
                self._investigations.items(),
                key=lambda x: x[1].created_at
            )
            to_remove = len(sorted_items) - self._max_items
            for i in range(to_remove):
                del self._investigations[sorted_items[i][0]]


# Global storage instance
storage = Storage()

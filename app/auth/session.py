import json
from pathlib import Path

class LocalSession:
    def __init__(self, path: Path): self.path = path
    def set(self, user_id: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True); self.path.write_text(json.dumps({"user_id": user_id}) + "\n", encoding="utf-8")
    def get(self) -> str | None:
        if not self.path.exists(): return None
        return json.loads(self.path.read_text(encoding="utf-8")).get("user_id")
    def clear(self) -> None:
        if self.path.exists(): self.path.unlink()

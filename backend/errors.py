from __future__ import annotations

class ToolError(Exception):
    def __init__(self, code: str, message: str, next_step: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.next_step = next_step
        self.status_code = status_code

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message, "next": self.next_step}

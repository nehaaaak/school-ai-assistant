from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Natural-language query from the student.")
    session_id: str | None = Field(default=None, description="Existing session to continue; omit to start a new one.")
    student_id: str | None = Field(default=None, description="Defaults to DEFAULT_STUDENT_ID from settings if omitted.")
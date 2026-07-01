"""
Agent-layer models.

ExecutionPlan is PlannerAgent's structured output. ResponderOutput is
ResponseGeneratorAgent's structured output. ERPResponse is the final API
response shape — assembled by ChatService (Phase 7) from a plan, tool
results, and a ResponderOutput; no single agent builds it alone.
"""

from pydantic import BaseModel


class ExecutionPlanParameters(BaseModel):
    """
    Flat, named parameter set covering every optional argument across all
    5 tools (month/year -> attendance, subject -> marks/timetable,
    status -> fees/homework, due_within_days -> homework, day -> timetable).

    Deliberately flat rather than per-tool nested objects: keeps the
    planner's output schema simple and matches "single merged
    object" design. Trade-off: if a multi-tool query needed genuinely
    different values for the same field name across tools (e.g. different
    `status` for fees vs. homework in one query), this can't express that
    — acceptable here since real queries essentially never collide that way.
    """

    month: int | None = None
    year: int | None = None
    subject: str | None = None
    status: str | None = None
    due_within_days: int | None = None
    day: str | None = None
    target_percentage: float | None = None


class ExecutionPlan(BaseModel):
    intent: str
    tools: list[str]
    reasoning: str
    parameters: ExecutionPlanParameters = ExecutionPlanParameters()
    is_multi_tool: bool = False
    requires_calculation: bool = False
    clarification_needed: bool = False
    clarification_message: str | None = None


class ResponderOutput(BaseModel):
    response: str
    status: str


class ERPResponse(BaseModel):
    intent: str
    response: str
    status: str
    data: dict | None = None
    tools_used: list[str] = []
    execution_time_ms: int
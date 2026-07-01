"""
ChatService — the single orchestrator that knows about every layer
(guardrails, memory, planner, tools, responder). Routes (Phase 8) call
only this; nothing else reaches into agents/tools/memory directly.

Flow:
  1. Guardrails
  2. Load memory context
  3. PlannerAgent.plan()
  4. ToolRouter.execute()
  5. ResponseGeneratorAgent.generate()
  6. Save to memory (both tables)
  7. Log full interaction
  8. Return response
"""

import time

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.planner import planner_agent
from app.agents.responder import response_generator_agent
from app.core.logger import logger
from app.memory.manager import memory_manager
from app.models.agents import ERPResponse
from app.models.tool_results import ToolResult
from app.services.tool_router import tool_router
from app.utils.guardrails import input_guardrail


def _summarize_for_episode(tool_results: list[ToolResult]) -> str:
    """Cheap, deterministic episode summary — no extra LLM call needed, and
    the numbers can't drift since they're pulled straight from each tool's
    own Python-computed summary dict."""
    parts = []
    for tr in tool_results:
        snippet = ", ".join(f"{k}={v}" for k, v in list(tr.summary.items())[:3])
        parts.append(f"{tr.tool}: {snippet}")
    return " | ".join(parts)


class ChatService:
    async def process_message(
        self,
        message: str,
        session_id: str,
        student_id: str,
        db: AsyncSession,
    ) -> ERPResponse:
        start = time.perf_counter()

        try:
            # 1. Guardrails
            relevance = await input_guardrail.validate(message, student_id)

            if not relevance.is_relevant:
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                await memory_manager.save_turn(
                    db, session_id, student_id,
                    user_message=message,
                    assistant_message=relevance.refusal_message,
                    intent="off_topic",
                    tools_used=[],
                    execution_time_ms=elapsed_ms,
                    episode_summary=None,
                )
                await db.commit()
                logger.info(
                    "Chat turn completed (off-topic)",
                    extra={"session_id": session_id, "student_id": student_id, "total_execution_time_ms": elapsed_ms},
                )
                return ERPResponse(
                    intent="off_topic",
                    response=relevance.refusal_message,
                    status="Info",
                    data=None,
                    tools_used=[],
                    execution_time_ms=elapsed_ms,
                )

            # 2. Memory context
            memory_context = await memory_manager.get_context(db, session_id, student_id)

            # 3. Plan
            plan_start = time.perf_counter()
            plan = await planner_agent.plan(message, memory_context)
            planning_time_ms = int((time.perf_counter() - plan_start) * 1000)

            if plan.clarification_needed:
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                await memory_manager.save_turn(
                    db, session_id, student_id,
                    user_message=message,
                    assistant_message=plan.clarification_message,
                    intent=plan.intent,
                    tools_used=[],
                    execution_time_ms=elapsed_ms,
                    episode_summary=None,
                )
                await db.commit()
                logger.info(
                    "Chat turn completed (clarification needed)",
                    extra={"session_id": session_id, "student_id": student_id, "total_execution_time_ms": elapsed_ms},
                )
                return ERPResponse(
                    intent=plan.intent,
                    response=plan.clarification_message,
                    status="Info",
                    data=None,
                    tools_used=[],
                    execution_time_ms=elapsed_ms,
                )

            # 4. Tools
            tool_start = time.perf_counter()
            tool_results = await tool_router.execute(plan.tools, plan.parameters, student_id, db)
            tool_execution_time_ms = int((time.perf_counter() - tool_start) * 1000)

            # 5. Response
            response_start = time.perf_counter()
            responder_output = await response_generator_agent.generate(
                message=message,
                intent=plan.intent,
                tool_results=tool_results,
                requires_calculation=plan.requires_calculation,
                memory_context=memory_context,
            )
            response_generation_time_ms = int((time.perf_counter() - response_start) * 1000)

            elapsed_ms = int((time.perf_counter() - start) * 1000)
            succeeded_tools = [r.tool for r in tool_results]

            # 6. Memory
            await memory_manager.save_turn(
                db, session_id, student_id,
                user_message=message,
                assistant_message=responder_output.response,
                intent=plan.intent,
                tools_used=succeeded_tools,
                execution_time_ms=elapsed_ms,
                episode_summary=_summarize_for_episode(tool_results),
            )
            await db.commit()

            # 7. Log
            logger.info(
                "Chat turn completed",
                extra={
                    "session_id": session_id,
                    "student_id": student_id,
                    "intent": plan.intent,
                    "tools_requested": plan.tools,
                    "tools_succeeded": succeeded_tools,
                    "planning_time_ms": planning_time_ms,
                    "tool_execution_time_ms": tool_execution_time_ms,
                    "response_generation_time_ms": response_generation_time_ms,
                    "total_execution_time_ms": elapsed_ms,
                    "status": responder_output.status,
                    "response": responder_output.response[:200],
                },
            )

            # 8. Return
            return ERPResponse(
                intent=plan.intent,
                response=responder_output.response,
                status=responder_output.status,
                data={r.tool: r.model_dump() for r in tool_results},
                tools_used=succeeded_tools,
                execution_time_ms=elapsed_ms,
            )

        except Exception:
            await db.rollback()
            raise


chat_service = ChatService()
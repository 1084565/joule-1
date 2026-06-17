"""
Developer On-Duty Agent — core agent implementation.
Uses LangGraph with LangChain tools for schedule management and Slack notifications.
"""

import logging
from dataclasses import dataclass
from typing import AsyncGenerator, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_litellm import ChatLiteLLM
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from sap_cloud_sdk.agent_decorators import agent_model, prompt_section

from scheduler import start_scheduler
from tools import ALL_TOOLS

logger = logging.getLogger(__name__)


@agent_model(
    key="config.model",
    label="LLM Model",
    description="The language model powering this agent",
)
def get_model_name() -> str:
    return "sap/anthropic--claude-4.5-sonnet"


@prompt_section(
    key="prompts.system",
    label="System Prompt",
    description="The full system prompt defining the agent's role and behavior",
    validation={"format": "markdown", "max_length": 5000},
)
def get_system_prompt() -> str:
    return """You are the Developer On-Duty Agent. Your job is to manage the developer on-duty (DoD) rotation schedule for the engineering team.

## Your Capabilities

You have the following tools available:

- **initialize_schedule(developers, cadence_days)** — Set up the rotation roster and generate the shift schedule. Use when a team lead wants to create or reset the schedule.
- **get_on_duty(date)** — Find out who is on duty on a specific date (defaults to today). Use for questions like "who is on duty?", "who's on call today?".
- **get_schedule(start_date, end_date)** — Retrieve the shift schedule for a date range. Use for "show me next week's schedule", "who covers May?".
- **request_swap(requester, target, requester_shift_date, target_shift_date)** — Initiate a shift swap between two developers. Creates a pending request that the target must confirm.
- **confirm_swap(swap_id, confirmer)** — Confirm a pending swap. Only the swap target can confirm. Updates the schedule upon confirmation.
- **send_slack_notification(developer, message, channel, shift_date)** — Send a Slack notification to a developer. Use when explicitly asked to notify someone.

## Guardrails

- **Never modify the schedule without explicit user instruction.** Queries are always safe. Mutations (initialize, swap) require a clear user request.
- **Swap confirmation must come from the swap target.** Never auto-confirm a swap on behalf of someone — always require the target to explicitly confirm using confirm_swap.
- **Always confirm destructive actions before executing.** If asked to reset/reinitialize the schedule, confirm with the user first since this will overwrite existing shifts.
- **Be precise about dates.** When users mention relative times ("next week", "this Friday"), resolve them to ISO dates (YYYY-MM-DD) before calling tools.

## Tone

Be helpful, concise, and professional. Respond in the same language the user writes in."""


@dataclass
class AgentResponse:
    status: Literal["input_required", "completed", "error"]
    message: str


class DeveloperOnDutyAgent:
    SUPPORTED_CONTENT_TYPES = ["text", "text/plain"]

    def __init__(self):
        self.llm = ChatLiteLLM(model=get_model_name())
        self.tools = ALL_TOOLS
        self._graph = None
        # Start background notification scheduler
        start_scheduler()

    def _build_graph(self):
        llm_with_tools = self.llm.bind_tools(self.tools)
        tool_node = ToolNode(self.tools)

        async def call_model(state: MessagesState):
            messages = state["messages"]
            if not any(isinstance(m, SystemMessage) for m in messages):
                messages = [SystemMessage(content=get_system_prompt())] + list(messages)
            response = await llm_with_tools.ainvoke(messages)
            return {"messages": [response]}

        builder = StateGraph(MessagesState)
        builder.add_node("model", call_model)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "model")
        builder.add_conditional_edges("model", tools_condition)
        builder.add_edge("tools", "model")
        return builder.compile()

    def _get_graph(self):
        if self._graph is None:
            self._graph = self._build_graph()
        return self._graph

    async def stream(
        self,
        query: str,
        context_id: str,
        extension_instruction: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        yield {
            "is_task_complete": False,
            "require_user_input": False,
            "content": "Processing your request...",
        }
        try:
            graph = self._get_graph()
            system_content = get_system_prompt()
            if extension_instruction:
                system_content = f"{system_content}\n\n## Additional Instructions\n{extension_instruction}"
            messages = [
                SystemMessage(content=system_content),
                HumanMessage(content=query),
            ]
            result = await graph.ainvoke({"messages": messages})
            response = result["messages"][-1].content
            yield {
                "is_task_complete": True,
                "require_user_input": False,
                "content": response,
            }
        except Exception as exc:
            logger.exception("Agent stream error")
            yield {
                "is_task_complete": True,
                "require_user_input": False,
                "content": f"Error processing your request: {exc}",
            }

    async def ainvoke(self, query: str, context_id: str) -> AgentResponse:
        """Async version of invoke — awaitable for use in async contexts."""
        try:
            graph = self._get_graph()
            messages = [
                SystemMessage(content=get_system_prompt()),
                HumanMessage(content=query),
            ]
            result = await graph.ainvoke({"messages": messages})
            response = result["messages"][-1].content
            return AgentResponse(status="completed", message=response)
        except Exception as exc:
            logger.exception("Agent invoke error")
            return AgentResponse(status="error", message=f"Error: {exc}")

    def invoke(self, query: str, context_id: str) -> AgentResponse:
        import asyncio

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # Already inside an event loop (e.g., pytest-asyncio); schedule coroutine
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, self.ainvoke(query, context_id))
                return future.result()
        else:
            return asyncio.run(self.ainvoke(query, context_id))

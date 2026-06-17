import logging

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import (
    InternalError,
    Part,
    TaskState,
    TextPart,
    UnsupportedOperationError,
)
from a2a.utils import new_agent_text_message, new_task
from a2a.utils.errors import ServerError
from sap_cloud_sdk.extensibility import create_client, get_extension_override

from agent import DeveloperOnDutyAgent

logger = logging.getLogger(__name__)

# Extensibility client — created once at startup, reused per request
extensibility_client = create_client()


class AgentExecutor(AgentExecutor):
    def __init__(self):
        self.agent = DeveloperOnDutyAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        query = context.get_user_input()
        task = context.current_task
        if not task:
            task = new_task(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)
        try:
            # Fetch extension capability implementation (instructions only)
            override = get_extension_override(context)
            ext_impl = extensibility_client.get_extension_capability_implementation(
                capability_id="default",
                override=override,
            )

            # Inject extension instruction into the agent if present
            extension_instruction = ext_impl.instruction if ext_impl else None

            async for item in self.agent.stream(
                query, task.context_id, extension_instruction=extension_instruction
            ):
                if not item["is_task_complete"] and not item["require_user_input"]:
                    await updater.update_status(
                        TaskState.working,
                        new_agent_text_message(
                            item["content"], task.context_id, task.id
                        ),
                    )
                elif item["require_user_input"]:
                    await updater.update_status(
                        TaskState.input_required,
                        new_agent_text_message(
                            item["content"], task.context_id, task.id
                        ),
                        final=True,
                    )
                    break
                else:
                    await updater.add_artifact(
                        [Part(root=TextPart(text=item["content"]))], name="agent_result"
                    )
                    await updater.complete()
                    break
        except Exception as e:
            logger.exception("Agent execution error")
            raise ServerError(error=InternalError()) from e

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise ServerError(error=UnsupportedOperationError())

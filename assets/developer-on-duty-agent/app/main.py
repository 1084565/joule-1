# CRITICAL: Initialize telemetry BEFORE importing AI frameworks
from sap_cloud_sdk.aicore import set_aicore_config
from sap_cloud_sdk.core.telemetry import auto_instrument

set_aicore_config()
auto_instrument()

import logging
import os

import click
import uvicorn
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentSkill
from sap_cloud_sdk.extensibility import build_extension_capabilities, create_client

from agent_executor import AgentExecutor
from extension_capabilities import EXTENSION_CAPABILITIES

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "5000"))


@click.command()
@click.option("--host", default=HOST)
@click.option("--port", default=PORT)
def main(host: str, port: int):
    skill = AgentSkill(
        id="developer-on-duty-agent",
        name="developer-on-duty-agent",
        description="An AI agent that manages the developer on-duty rotation schedule, handles shift queries, Slack notifications, and shift swaps for development teams",
        tags=["developer", "on-duty", "rotation", "scheduling", "agent"],
        examples=[
            "Who is on duty today?",
            "Show me next week's schedule",
            "I want to swap my shift with Alice",
            "Initialize a schedule with Bob, Alice, Charlie for weekly rotations",
        ],
    )
    agent_card = AgentCard(
        name="developer-on-duty-agent",
        description="An AI agent that manages the developer on-duty rotation schedule, handles shift queries, Slack notifications, and shift swaps for development teams",
        url=os.environ.get("AGENT_PUBLIC_URL", f"http://{host}:{port}/"),
        version="1.0.0",
        defaultInputModes=["text", "text/plain"],
        defaultOutputModes=["text", "text/plain"],
        capabilities=AgentCapabilities(
            streaming=True,
            pushNotifications=False,
            extensions=build_extension_capabilities(EXTENSION_CAPABILITIES),
        ),
        skills=[skill],
    )
    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=DefaultRequestHandler(
            agent_executor=AgentExecutor(),
            task_store=InMemoryTaskStore(),
        ),
    )
    logger.info(f"Starting A2A server at http://{host}:{port}")
    uvicorn.run(server.build(), host=host, port=port)


if __name__ == "__main__":
    main()

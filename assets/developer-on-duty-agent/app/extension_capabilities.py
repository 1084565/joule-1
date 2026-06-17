"""Extension capability definitions for the Developer On-Duty agent.

This module defines the extension capability that allows teams to extend
this agent with additional instructions (e.g. custom escalation policies,
team-specific on-call rules, or domain-specific context).
"""

from sap_cloud_sdk.extensibility import (
    ExtensionCapability,
    Tools,
    ToolAdditions,
)

# Extension capability definition: instructions only
EXTENSION_CAPABILITIES: list[ExtensionCapability] = [
    ExtensionCapability(
        display_name="Default",
        description=(
            "Extend the Developer On-Duty agent with custom instructions. "
            "Use this to inject team-specific on-call policies, escalation rules, "
            "or notification preferences into the agent's behavior."
        ),
        instruction_supported=True,
        tools=Tools(additions=ToolAdditions(enabled=False)),
        supported_hooks=[],
    ),
]

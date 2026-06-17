# Product Requirements Document (PRD)

**Title:** Developer On-Duty Shift Planning Agent  
**Date:** 2026-04-23  
**Owner:** Engineering Team  
**Solution Category:** AI Agent

---

## Product Purpose & Value Proposition

**Elevator Pitch:**  
Developers currently have no dedicated tool for managing on-call rotation. The result: confusion about who is on duty, missed notifications, and no easy way to swap shifts. This agent solves all of that through a conversational interface integrated with Slack.

**Business Need:**  
The team lacks a lightweight, purpose-fit solution for managing the developer on-duty (DoD) rotation. Enterprise HCM tools (SuccessFactors, S/4HANA Time Management) are disproportionate for a small dev team. A custom AI agent on SAP App Foundation is the right-sized solution.

**Expected Value:**  
- Eliminate ambiguity about who is on duty at any given time
- Reduce manual coordination overhead for shift swaps
- Ensure every developer receives timely notification before their shift

**Product Objectives:**
1. Any team member can identify the current and upcoming on-duty developer within seconds
2. Developers receive proactive Slack notifications before their shift starts
3. Shift swaps can be initiated and confirmed entirely through the agent with no manual coordination

---

## User Profiles & Personas

### Primary Persona: On-Duty Developer

A software developer who periodically takes the "on-call" role for the team. This person needs to know well in advance when their shift is approaching, confirm or swap with colleagues if needed, and have a clear record of their past duties. They are comfortable with Slack as a primary communication channel and want minimal friction.

**Pain points:**
- Forgets shift start dates without proactive reminders
- Has to chase colleagues manually to arrange a swap
- Doesn't know who to contact when an urgent issue arises outside their shift

### Secondary Persona: Team Lead / Schedule Admin

Responsible for setting up the developer roster and adjusting the rotation cadence. Needs confidence that the schedule is consistently applied, easy to update, and queryable at any time.

**Pain points:**
- Manually maintaining a spreadsheet or wiki page for the rotation
- No visibility into workload distribution over time

---

## Goals and Non-Goals

### Goals (In Scope)

- Maintain and serve the developer on-duty rotation schedule
- Notify the upcoming on-duty developer via Slack before shift start
- Support natural-language queries about the schedule
- Handle shift swap requests between two developers and update the schedule accordingly
- Maintain a log of past on-duty assignments for workload tracking

### Non-Goals (Out of Scope)

- Integration with enterprise HCM / payroll systems
- Time tracking or compensation calculation for on-call hours
- SLA or incident management (no PagerDuty replacement)
- Self-service UI — interaction happens entirely via the agent

---

## Requirements

### Must-Have Requirements

**R1: Schedule Initialization**

- **Problem to Solve**: The team has no structured way to define the rotation roster and cadence.
- **User Story**: As a team lead, I need to configure the developer list and shift cadence so that the rotation schedule is generated automatically.
- **Acceptance Criteria**:
  - Given a list of developer names and a cadence (e.g., weekly), when I initialize the schedule, then the agent generates and stores the full rotation.
- **Priority Rank**: 1

**R2: On-Duty Query**

- **Problem to Solve**: Team members don't know who is on duty at a given time.
- **User Story**: As any developer, I need to ask the agent "who is on duty today?" so that I can immediately identify the right person to contact.
- **Acceptance Criteria**:
  - Given the agent is running, when I ask "who is on duty?", then the agent returns the correct developer name and shift period.
- **Priority Rank**: 2

**R3: Advance Slack Notification**

- **Problem to Solve**: Developers miss or forget their upcoming shift without proactive reminders.
- **User Story**: As a developer, I need to receive a Slack message before my shift starts so that I can prepare and be available.
- **Acceptance Criteria**:
  - Given a scheduled shift, when the notification window is reached (e.g., 24 hours before), then the agent sends a Slack direct message to the upcoming on-duty developer.
- **Priority Rank**: 3

**R4: Shift Swap**

- **Problem to Solve**: Developers need to trade shifts but currently have no structured way to do so.
- **User Story**: As a developer, I need to request a shift swap with a colleague so that personal conflicts don't leave the rotation uncovered.
- **Acceptance Criteria**:
  - Given Developer A requests a swap with Developer B, when Developer B confirms, then the schedule is updated and both developers receive a Slack confirmation.
- **Priority Rank**: 4

**R5: Schedule Query — Future and Historical**

- **Problem to Solve**: No visibility into upcoming or past on-duty assignments.
- **User Story**: As a developer or team lead, I need to query the schedule for any time period so that I can plan ahead and review workload history.
- **Acceptance Criteria**:
  - Given the agent is running, when I ask "when is my next shift?" or "show me the schedule for May", then the agent returns the correct schedule information.
- **Priority Rank**: 5

---

## Solution Architecture

**Architecture Overview:**  
A Python-based AI agent deployed on SAP App Foundation (A2A protocol). The agent maintains the rotation schedule in persistent storage and exposes tools for schedule management, querying, and Slack notifications. The agent is accessible via natural language through the A2A interface and proactively sends Slack notifications on a schedule.

**Key Components:**

- **Agent Core**: Python-based A2A agent handling natural language interaction and orchestration
- **Schedule Store**: Persistent storage for the rotation schedule and on-duty log
- **Slack Connector**: Tool for sending Slack direct messages and channel notifications
- **Notification Scheduler**: Background task that triggers advance notifications before shifts

**Integration Points:**

- **Slack**: Outbound notifications (direct messages) and potential inbound queries via Slack bot interface
- **SAP App Foundation**: Deployment runtime and identity/auth

**Deployment Environments:**

- Development and production on SAP App Foundation (BTP)

### Agent Extensibility & Instrumentation

**Agent Extensibility:**
- The agent is designed with extension points to allow future additions such as: calendar integration (Google/Outlook), PagerDuty escalation, Jira ticket assignment to on-duty developer
- Extension points are defined at the tool layer — new tools can be added without modifying core agent logic
- The `sap-agent-extensibility` skill will be used during implementation to enable customer/team extensibility

**Business Step Instrumentation:**
- All milestone steps emit structured log statements for observability
- Log pattern: `[MILESTONE_ID].[achieved|missed]: [description]`
- Logs enable monitoring of agent lifecycle in production and debugging of edge cases

### Automation & Agent Behaviour

**Automation Level:** Autonomous agent with human-in-the-loop for swap confirmations

**Actions the system performs without human approval:**
- Querying and returning the current/upcoming on-duty developer
- Sending proactive Slack notifications before a shift
- Returning schedule history and future assignments

**Actions that require human review or approval:**
- Shift swap: requires explicit confirmation from the swapping counterpart before the schedule is updated

**Model or engine used:** LLM via SAP Generative AI Hub (GPT-4o or equivalent)

**Tools or connectors invoked:**
- `get_on_duty`: returns the current on-duty developer (read-only)
- `get_schedule`: returns schedule for a time range (read-only)
- `initialize_schedule`: creates or resets the rotation (write)
- `request_swap`: initiates a swap request between two developers (write)
- `confirm_swap`: confirms a pending swap (write)
- `send_slack_notification`: sends a Slack DM or channel message (write)

**Guardrails & fail-safes:**
- Swap updates are only committed after explicit confirmation from both parties
- Agent never modifies the schedule without an explicit user action
- If Slack integration fails, the agent logs the failure and retries; it does not silently drop notifications

---

## Milestones

### M1: Schedule Initialized

- **Description**: The developer roster and rotation cadence are configured and the shift plan is generated.
- **Achieved when**: The agent successfully creates the rotation schedule and stores it.
- **Log on achievement**: `M1.achieved: rotation schedule initialized with [N] developers, cadence=[cadence]`
- **Log on miss**: `M1.missed: schedule initialization failed or was not completed`

### M2: On-Duty Developer Identified

- **Description**: The agent correctly resolves who is on duty at the time of a query.
- **Achieved when**: The agent returns the correct on-duty developer name and shift period in response to a query.
- **Log on achievement**: `M2.achieved: on-duty developer identified as [name] for period [start]–[end]`
- **Log on miss**: `M2.missed: could not determine on-duty developer — schedule may be missing or query malformed`

### M3: Shift Notification Sent

- **Description**: The upcoming on-duty developer receives a Slack notification ahead of their shift.
- **Achieved when**: A Slack DM is successfully delivered to the upcoming developer within the configured notification window.
- **Log on achievement**: `M3.achieved: shift notification sent to [name] for shift starting [date]`
- **Log on miss**: `M3.missed: notification not sent for [name] shift [date] — reason: [error]`

### M4: Shift Swap Processed

- **Description**: A shift swap between two developers is requested, confirmed, and reflected in the schedule.
- **Achieved when**: Both developers have confirmed and the schedule is updated.
- **Log on achievement**: `M4.achieved: swap confirmed between [dev-a] and [dev-b] for shifts [date-a] and [date-b]`
- **Log on miss**: `M4.missed: swap between [dev-a] and [dev-b] was not completed — reason: [timeout|rejected|error]`

### M5: Schedule Queried

- **Description**: A team member successfully retrieves schedule information via a natural language query.
- **Achieved when**: The agent returns a correct and complete schedule response for the requested time period.
- **Log on achievement**: `M5.achieved: schedule query resolved for period [range], [N] shifts returned`
- **Log on miss**: `M5.missed: schedule query failed for period [range] — reason: [error]`

---

## Risks, Assumptions, and Dependencies

### Risks

- Slack API availability: if Slack is unreachable, notifications cannot be delivered; retry logic required
- Schedule data loss: persistent storage must be reliable to avoid losing the rotation state

### Assumptions

- Team size is ~10-20 developers
- Weekly rotation cadence is the primary use case; other cadences are supported but secondary
- Slack is the primary notification and interaction channel
- No payroll or compensation integration is needed

### Dependencies

- SAP App Foundation runtime for agent deployment
- Slack workspace API access (bot token / webhook)
- SAP Generative AI Hub for LLM access

# Developer On-Duty Shift Planning Agent

Developer On-Duty Rotation Scheduler

## Business challenge

The team needs a shift planning solution for their "developer on duty" (DoD) rotation. Currently there is no dedicated scheduling tool — the team only has Slack in the landscape. Developers need a way to know who is on duty, receive advance notifications before their shift, request and confirm shift swaps, and query the rotation schedule conversationally.

## Key Milestones

1. **Schedule initialized** — Developer roster and rotation cadence (e.g. weekly) are configured and the shift plan is generated.
2. **Current on-duty identified** — The agent correctly resolves who is on duty at any given point in time.
3. **Advance notification sent** — The upcoming on-duty developer receives a Slack notification ahead of their shift.
4. **Shift swap processed** — A developer requests a swap, a counterpart accepts, and the schedule is updated accordingly.
5. **Schedule queried** — Any team member can ask the agent natural-language questions such as "who is on duty next week?" and receive a correct answer.

## Business Architecture (RBA)

### End-to-End Process

Recruit to Retire (E2E-220)

### Process Hierarchy

```
Recruit to Retire (E2E-220)
└── Manage Workforce (generic)
    └── Manage time and attendance (generic)
        └── Manage workforce rostering
        └── Record activities
    └── Manage employee information and reporting (generic)
        └── Manage workforce data
└── Plan to Optimize Workforce
    └── Define and plan organizational structure
        └── Plan employee resourcing demand
```

### Summary

The developer on-duty rotation maps to the "Manage time and attendance" sub-process within the Recruit to Retire E2E process, specifically the workforce rostering and schedule management activities. The scope is an internal IT team, not enterprise HCM.

## Fit Gap Analysis

| Requirement (business)                         | Standard asset(s) found                                                   | Gap?  | Notes / assumptions                                                              |
|------------------------------------------------|---------------------------------------------------------------------------|-------|----------------------------------------------------------------------------------|
| Rotation roster definition and management      | SAP SuccessFactors (Rostering and Shift Optimization), S/4HANA Private    | Yes   | Enterprise HCM tools are overscoped for a 10-20 person dev team                 |
| On-duty schedule query (natural language)      | None                                                                      | Yes   | No standard SAP product covers conversational schedule queries for dev teams     |
| Shift swap request and confirmation            | SAP SuccessFactors Time Tracking / Workforce Software                     | Yes   | Standard tools require full HCM licensing; not practical for IT team use        |
| Slack notification for upcoming shift          | None (Slack is present but unintegrated)                                  | Yes   | Custom integration needed                                                        |
| Lightweight on-duty log / history              | SAP SuccessFactors (Time Sheet Management)                                | Yes   | Again, overscoped; a lightweight agent-maintained store is more appropriate      |

### Key findings

- No dedicated shift planning or on-call scheduling application exists in the enterprise landscape today; only Slack is present.
- Standard SAP HCM products (SuccessFactors, S/4HANA Time Management) cover the process area but are enterprise-grade solutions requiring full HCM licensing — disproportionate for a small dev team rotation.
- The user's explicit intent is to build an agent, and the use case strongly benefits from natural language interaction (queries, swap requests, notifications).
- Slack is already in the landscape, making it the natural notification and interaction channel.
- A lightweight Python-based AI agent is the most proportionate, practical, and deployable solution for this context.
- Key design decisions: agent maintains the rotation schedule, integrates with Slack, and exposes tools for querying, updating, and swapping shifts.

## Recommendations

### Developer On-Duty Rotation AI Agent

#### Executive Summary

Build a Python-based AI agent on SAP App Foundation that manages the developer on-duty rotation. The agent handles schedule initialization, natural language queries, advance Slack notifications, and shift swaps without requiring any enterprise HCM tooling.

#### Recommended Solution

A pro-code Python AI agent (A2A protocol) deployed on SAP App Foundation. The agent:
- Maintains a configurable developer roster and rotation schedule (weekly or custom cadence)
- Answers natural language queries: "Who is on duty today?", "When is my next shift?", "Show me the schedule for this month"
- Sends proactive Slack notifications to the upcoming on-duty developer before their shift starts
- Handles shift swap requests: developer A asks to swap with developer B, agent confirms with B and updates the schedule
- Keeps a log of past on-duty assignments for audit and workload balancing
- Is deployed on SAP BTP via SAP App Foundation

#### Recommended solution category

AI Agent

#### Intent fit
82%

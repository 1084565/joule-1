# Specification: developer-on-duty-agent

> **Guidelines**: Read [guidelines.md](<skill:specification>/assets/guidelines.md) and [guidelines-agent.md](<skill:specification>/assets/guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [x] Read the project input (`product-requirements-document.md`, `intent.md`)
- [x] Bootstrap agent code in `assets/developer-on-duty-agent/` using skill `sap-agent-bootstrap` (invoke from inside `assets/developer-on-duty-agent/`, use copy commands — do NOT create files manually)
- [x] Install dependencies, validate the agent starts and responds at `/.well-known/agent.json`

## Schedule Store

- [x] Create `assets/developer-on-duty-agent/app/store.py` implementing a persistent JSON-based schedule store
  - [x] Store file path configurable via `SCHEDULE_STORE_PATH` env var, default `schedule.json`
  - [x] Data model: `{ "developers": [...], "cadence_days": int, "shifts": [{"developer": str, "start": ISO date, "end": ISO date}], "swap_requests": [...], "history": [...] }`
  - [x] Implement `load()`, `save()`, `get_current_shift(date)`, `get_shifts_for_range(start, end)`, `add_swap_request(...)`, `confirm_swap(...)`, `get_history()`
  - [x] All mutations must call `save()` atomically (write to temp file, rename)

## Agent Tools

- [x] Create `assets/developer-on-duty-agent/app/tools.py` with all six tools decorated with `@lc_tool`

### Tool: initialize_schedule
- [x] Accepts `developers: list[str]` and `cadence_days: int` (default 7)
- [x] Generates shift assignments starting from today, cycling through the developer list
- [x] Stores the schedule via the schedule store
- [x] Returns a confirmation message with the number of developers and first shift date
- [x] Emits milestone log: `M1.achieved: rotation schedule initialized with {N} developers, cadence={cadence_days}` on success
- [x] Emits milestone log: `M1.missed: schedule initialization failed or was not completed` on error

### Tool: get_on_duty
- [x] Accepts optional `date: str` (ISO format, defaults to today)
- [x] Looks up the shift covering the given date from the store
- [x] Returns developer name and shift period (start/end dates)
- [x] Emits milestone log: `M2.achieved: on-duty developer identified as {name} for period {start}–{end}` on success
- [x] Emits milestone log: `M2.missed: could not determine on-duty developer — schedule may be missing or query malformed` when no shift found

### Tool: get_schedule
- [x] Accepts `start_date: str` and `end_date: str` (ISO format)
- [x] Returns all shifts within the date range, ordered by start date
- [x] Each entry includes developer name, start date, end date
- [x] Emits milestone log: `M5.achieved: schedule query resolved for period {start}–{end}, {N} shifts returned` on success
- [x] Emits milestone log: `M5.missed: schedule query failed for period {range} — reason: {error}` on error

### Tool: request_swap
- [x] Accepts `requester: str`, `target: str`, `requester_shift_date: str`, `target_shift_date: str`
- [x] Validates both shifts exist in the store and belong to the specified developers
- [x] Creates a pending swap request in the store with a unique `swap_id`
- [x] Returns the `swap_id` and a message instructing the target to confirm via `confirm_swap`
- [x] Emits structured log: `swap_request.created: {requester} requested swap with {target}, swap_id={swap_id}`

### Tool: confirm_swap
- [x] Accepts `swap_id: str` and `confirmer: str`
- [x] Validates the confirmer is the swap target
- [x] Updates the schedule: swaps the two developers for their respective shifts
- [x] Moves the request from pending to history
- [x] Returns confirmation message with updated shift details
- [x] Emits milestone log: `M4.achieved: swap confirmed between {dev_a} and {dev_b} for shifts {date_a} and {date_b}` on success
- [x] Emits milestone log: `M4.missed: swap not completed — reason: {reason}` on failure

### Tool: send_slack_notification
- [x] Accepts `developer: str`, `message: str`, `channel: str` (optional, defaults to DM)
- [x] Reads `SLACK_BOT_TOKEN` and `SLACK_DEVELOPER_MAP` (JSON mapping developer name → Slack user ID) from env vars
- [x] Sends the message via Slack Web API (`chat.postMessage`)
- [x] On Slack API failure: logs the error and raises an exception (caller handles retry logic)
- [x] Emits milestone log: `M3.achieved: shift notification sent to {name} for shift starting {date}` when called from notification context
- [x] Emits milestone log: `M3.missed: notification not sent for {name} shift {date} — reason: {error}` on failure

## Notification Scheduler

- [x] Create `assets/developer-on-duty-agent/app/scheduler.py`
  - [x] Implements a background thread that runs every hour
  - [x] Checks for shifts starting within `NOTIFICATION_HOURS_BEFORE` hours (env var, default 24)
  - [x] For each qualifying shift not yet notified, calls `send_slack_notification` tool
  - [x] Tracks notified shifts in a `notified` set persisted in the store to avoid duplicate notifications
  - [x] Scheduler starts automatically when `SLACK_BOT_TOKEN` env var is set

## Agent Core

- [x] Update `assets/developer-on-duty-agent/app/agent.py`
  - [x] Register all six tools from `tools.py`
  - [x] Import and start the notification scheduler from `scheduler.py` at agent startup
  - [x] System prompt must include:
    - [x] Agent role: managing the developer on-duty rotation schedule
    - [x] Available tools and when to use each
    - [x] Guardrail: never modify the schedule without explicit user instruction
    - [x] Guardrail: swap confirmation requires the swap target to explicitly confirm — never auto-confirm
    - [x] Guardrail: always confirm destructive actions (schedule reset) before executing

## Milestone Instrumentation

- [x] Implement business step instrumentation for all 5 milestones from the PRD using structured logging with pattern `[MILESTONE_ID].[achieved|missed]: [description]`
- [x] Wrap each business step with OpenTelemetry custom spans (`@tracer.start_as_current_span`)
  - [x] `initialize_schedule` → span: `developer-on-duty.schedule.initialize`
  - [x] `get_on_duty` → span: `developer-on-duty.onduty.query`
  - [x] `get_schedule` → span: `developer-on-duty.schedule.query`
  - [x] `request_swap` / `confirm_swap` → span: `developer-on-duty.swap.process`
  - [x] `send_slack_notification` → span: `developer-on-duty.notification.send`
- [x] Verify `auto_instrument()` is called at top of `main.py` before any AI framework imports

## Extensibility

- [x] Invoke and fully complete the `sap-agent-extensibility` skill
  - [x] Define extension points for: notification channel (Slack → other channels), swap confirmation flow, schedule generation strategy (round-robin → custom), shift query data source
  - [x] Verify `extension_capabilities.py` (or equivalent) exists in `assets/developer-on-duty-agent/app/`

## Testing

- [x] Set up test infrastructure: `cp -r <skill:specification>/assets/agent_tests/. assets/developer-on-duty-agent/` then remove `.template` suffixes (ensure no .template files remain), run `pip install -r requirements-test.txt -c constraints.txt`, create `tests/` module
- [x] Write unit tests in `assets/developer-on-duty-agent/tests/` — exactly one test per tool:
  - [x] `test_initialize_schedule` — verifies schedule is generated and stored correctly
  - [x] `test_get_on_duty` — verifies correct developer returned for a given date
  - [x] `test_get_schedule` — verifies shifts returned for a date range
  - [x] `test_request_swap` — verifies swap request created with valid developers
  - [x] `test_confirm_swap` — verifies schedule updated after confirmer validates
  - [x] `test_send_slack_notification` — mocks Slack API, verifies message sent
  - [x] Run each unit test immediately after writing it
- [x] Write one integration test: end-to-end agent flow — send a natural language message like "who is on duty today?" to the agent's `invoke` function with a pre-seeded schedule; assert response identifies the correct developer
- [x] Run `pytest` from `assets/developer-on-duty-agent/` (no args) — if coverage < 70%, add tests until threshold met
- [x] Ensure all hardcoded model strings and system prompts are wrapped with decorated module-level functions
- [x] Run `pytest` again from `assets/developer-on-duty-agent/` (no args) to generate final `test_report.json`
- [x] Verify `test_report.json` exists in `assets/developer-on-duty-agent/` — if not, run pytest again until it does

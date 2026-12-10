<div align="center">

# NIGHT WATCH

### Real-Time Banking Risk Decisions, Powered by AI

An intelligent, event-driven banking risk engine that transforms
natural-language fraud rules into executable logic for accurate,
consistent and explainable financial decisions.

**Developed by Team Pessimisters**

**BYTE CITY | AI Hackathon**

**RUET CSE Fest 2K27**

**Mission 01 — Online Preliminary Qualification**

Python · FastAPI · GPT-OSS 120B · Asyncio · SQLite · Docker

</div>

---

## Overview

**Night Watch** is an AI-powered banking risk management backend
designed for the fictional Byte City Bank.

The system interprets natural-language fraud detection rules,
analyzes historical banking events, evaluates transaction risks,
and maintains accurate financial state across simulated banking
sessions.

Night Watch combines Large Language Models (LLMs) with a
deterministic rule-based decision engine to ensure that financial
decisions remain consistent, explainable, and aligned with the
bank's dynamically changing policies.

The system is designed to handle concurrent requests, duplicate
deliveries, out-of-order events, dynamic rule updates, and
complex banking operations.

---

## The Problem

### Dynamic Banking Rules. Unpredictable Events. Consistent Decisions.

Modern banking systems must evaluate transactions while
fraud policies, customer behavior, and financial conditions
continuously change.

Traditional static rule-based systems may require manual
code changes whenever fraud detection policies are updated.

Night Watch addresses the following challenges:

| Challenge | Description |
|---|---|
| Dynamic Fraud Policies | Banking rules can change during active sessions. |
| Natural Language Rules | English instructions must be converted into executable conditions. |
| Historical Risk Signals | Transaction decisions depend on previous banking activities. |
| Concurrent Requests | Multiple transactions must not create inconsistent balances. |
| Out-of-Order Events | Events may arrive in an unexpected sequence. |
| Duplicate Deliveries | Repeated requests must not produce repeated financial effects. |
| Financial Accuracy | Every decision must preserve correct account balances. |
| Explainability | Decisions must include understandable reasons and supporting facts. |

The challenge is not simply detecting suspicious transactions.
It is applying changing banking policies accurately while
maintaining reliable financial state.

---

## Our Solution

Night Watch introduces an **AI-assisted banking decision engine**
that separates natural-language understanding from deterministic
financial execution.

| Component | Responsibility |
|---|---|
| AI Rule Compiler | Converts English banking rules into structured JSON. |
| Rule Schema Validator | Validates generated conditions, operators and outcomes. |
| Feature Engine | Extracts relevant facts from current and historical events. |
| Deterministic Rule Engine | Evaluates rules and generates banking decisions. |
| Event Sequencer | Handles event ordering and duplicate requests. |
| Session Manager | Maintains isolated banking sessions. |
| Banking Ledger | Manages balances, holds, freezes and financial operations. |

Night Watch is built around four core principles:

- **Intelligence:** Understand natural-language banking policies.
- **Reliability:** Maintain consistent state under concurrent requests.
- **Accuracy:** Execute financial rules deterministically.
- **Explainability:** Provide clear reasons behind every money-event decision.

---

## Key Features

### AI-Powered Rule Compilation

Uses a pretrained Large Language Model to translate
natural-language banking rules into structured JSON conditions.

The AI compiler understands:

- Numerical thresholds
- Comparison operators
- Logical conditions
- Banking feature keywords
- Decision types
- Reason codes
- Freeze instructions
- Stop conditions

Generated rules are validated before being activated.

### Dynamic Ruleset Management

Supports real-time rule compilation and updates through
`SESSION_START` and `RULES_UPDATE` events.

Successful compilation activates the new ruleset.

If a rule update fails, the previous valid ruleset remains active.

Normal transaction evaluation does not require an additional
LLM request.

### Deterministic Rule Evaluation

Evaluates compiled rules using Python-based logical operations.

Supports:

- ALL, ANY and NOT conditions
- Nested logical expressions
- Comparison operators
- Rule priorities
- Disabled rules
- Stop conditions
- Default decisions
- Missing-value handling

When multiple rules match, the strictest decision wins:

**DECLINE > HOLD > APPROVE**

Reason codes are collected only from matched rules associated
with the winning rule-engine decision.

### Historical Feature Engineering

Extracts meaningful financial and behavioral indicators from
current events and transaction history.

| Feature Category | Examples |
|---|---|
| Authentication | Failed login attempts and login history |
| Account Security | Recent SIM swaps and password resets |
| Device Information | Device changes and historical device activity |
| Transaction Behavior | Transaction frequency and outgoing amounts |
| Counterparty Information | New beneficiaries and confirmed fraud recipients |
| Financial State | Available account balance |
| Temporal Information | Transaction hours and historical time windows |

### Concurrent Event Processing

Handles multiple incoming requests while maintaining
consistent session-specific financial state.

Independent banking sessions can operate concurrently without
sharing their balances, rules or transaction histories.

### Out-of-Order Event Handling

Processes events according to their sequence numbers rather
than their arrival order.

Uses a bounded waiting period for missing events and rejects
events that arrive after their sequence has become stale.

### Idempotent Request Handling

Prevents duplicate requests from producing repeated
financial effects.

A duplicate delivery returns the previously stored response.

Events with identical session IDs, sequence numbers and
payloads remain duplicates even when their `received_at`
timestamps differ.

### Banking Ledger Management

Maintains accurate financial state through:

- Incoming credits
- Outgoing payments
- Available balance calculation
- HOLD reservations
- Internal transfers
- Account freezing
- Insufficient balance checks
- Analyst verdicts
- Hourly hold capacity management

### Explainable Banking Decisions

Provides understandable decision information through:

- Final decision
- Reason codes
- Matched rules
- Relevant facts
- Financial actions
- Updated account balance
- Human-readable explanation

---

## How Night Watch Works

Night Watch transforms natural-language banking policies
into deterministic financial decisions.

```mermaid
flowchart TD
    A["English Banking Rules"] --> B["AI Rule Compiler"]
    B --> C["Structured JSON Rules"]
    C --> D["Schema Validation"]
    D --> E["Active Ruleset"]

    F["Incoming Banking Events"] --> G["Historical Feature Extraction"]
    G --> H["Deterministic Rule Engine"]
    E --> H

    H --> I["Banking Decision"]
    I --> J["Ledger and Balance Update"]
    J --> K["Explainable JSON Response"]

    style A fill:#E0F2FE,stroke:#0284C7,color:#0F172A
    style B fill:#F3E8FF,stroke:#9333EA,color:#0F172A
    style C fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
    style D fill:#DBEAFE,stroke:#2563EB,color:#0F172A
    style E fill:#CCFBF1,stroke:#0D9488,color:#0F172A
    style F fill:#E0F2FE,stroke:#0284C7,color:#0F172A
    style G fill:#DCFCE7,stroke:#16A34A,color:#0F172A
    style H fill:#F3E8FF,stroke:#9333EA,color:#0F172A
    style I fill:#FEF3C7,stroke:#D97706,color:#0F172A
    style J fill:#DBEAFE,stroke:#2563EB,color:#0F172A
    style K fill:#DCFCE7,stroke:#16A34A,color:#0F172A
```

| Stage | Function |
|---|---|
| Stage 1 — Understand | Interpret English banking rules using AI. |
| Stage 2 — Compile | Convert rules into validated structured JSON. |
| Stage 3 — Extract | Calculate relevant transaction facts. |
| Stage 4 — Evaluate | Execute the active banking rules deterministically. |
| Stage 5 — Apply | Perform the required financial operations. |
| Stage 6 — Explain | Return the decision, reasons and supporting facts. |

---

## System Architecture

```mermaid
flowchart TD
    A["Hackathon Grader"] --> B["FastAPI Backend"]
    B --> C["Request Validation"]
    C --> D["Session Management"]
    D --> E["Event Ordering and Idempotency"]

    E --> F["Ruleset Events"]
    E --> G["Transaction Events"]
    E --> H["Non-Money Events"]

    F --> I["LLM Rule Compiler"]
    I --> J["Rule Schema Validation"]
    J --> K["Compiled Ruleset Cache"]

    G --> L["Ledger Prechecks"]
    L --> M["Facts and Feature Engine"]

    M --> N["Deterministic Rule Engine"]
    K --> N

    N --> O["Decision and Reason Codes"]
    O --> P["Capacity and Freeze Checks"]
    P --> Q["Banking Ledger"]

    H --> R["Session History"]
    R --> M

    Q --> S["JSON Response"]
    S --> T["Optional SQLite Journal"]

    style B fill:#DBEAFE,stroke:#2563EB,color:#0F172A
    style D fill:#DBEAFE,stroke:#2563EB,color:#0F172A
    style E fill:#DBEAFE,stroke:#2563EB,color:#0F172A
    style I fill:#F3E8FF,stroke:#9333EA,color:#0F172A
    style J fill:#F3E8FF,stroke:#9333EA,color:#0F172A
    style K fill:#EDE9FE,stroke:#7C3AED,color:#0F172A
    style M fill:#DCFCE7,stroke:#16A34A,color:#0F172A
    style N fill:#F3E8FF,stroke:#9333EA,color:#0F172A
    style Q fill:#FEF3C7,stroke:#D97706,color:#0F172A
    style S fill:#CCFBF1,stroke:#0D9488,color:#0F172A
```

The architecture separates AI-based rule interpretation,
historical feature calculation, event management and financial
operations into independent components.

The LLM does not directly calculate balances or independently
classify transactions. It converts supplied banking policies
into structured rules that the deterministic engine executes.

---

## AI and Rule Engine

### Selected AI Model

| Component | Technology |
|---|---|
| Large Language Model | GPT-OSS 120B |
| Model Hosting | External model provider |
| Integration | OpenAI-compatible API |
| Rule Representation | Structured JSON |
| Rule Validation | Python schema validation |
| Rule Execution | Deterministic Python engine |
| Optimization | Rule caching and compilation time budget |

The pretrained model eliminates the need for separate model
training and model deployment.

### Rule Compilation Example

Natural-language input:

> Hold the transaction for the analysts as an account takeover
> if the amount is at least 50000 Taka, and keep checking the rest.

Illustrative compiled rule:

```json
{
  "when": {
    "fact": "event.amount",
    "op": "gte",
    "value": 50000
  },
  "then": {
    "decision": "HOLD",
    "reason": "ACCOUNT_TAKEOVER",
    "freeze": false
  },
  "stop": false
}
```

The compiled rule can be evaluated repeatedly without making
additional LLM requests.

### Supported Comparison Operators

| Operator | Meaning |
|---|---|
| `eq` | Equal |
| `neq` | Not equal |
| `gt` | Greater than |
| `gte` | Greater than or equal |
| `lt` | Less than |
| `lte` | Less than or equal |
| `in` | Membership in a list |
| `not_in` | Non-membership in a list |
| `contains_any` | Contains any specified substring |
| `is_missing` | Missing or null value |

### Logical Conditions

| Condition | Function |
|---|---|
| `all` | All nested conditions must match. |
| `any` | At least one nested condition must match. |
| `not` | Negates the nested condition. |

---

## Financial Decision Pipeline

The system processes valid money events according to the
required decision sequence.

```mermaid
flowchart TD
    A["Money Event"] --> B{"Incoming Money?"}

    B -->|Yes| C["Credit and APPROVE"]
    B -->|No| D{"Account Frozen?"}

    D -->|Yes| E["DECLINE"]
    D -->|No| F{"Insufficient Balance?"}

    F -->|Yes| E
    F -->|No| G["Evaluate Active Rules"]

    G --> H["Determine Winning Decision"]
    H --> I["Apply HOLD Capacity"]
    I --> J["Apply Eligible FREEZE Action"]
    J --> K["Update Financial State"]
    K --> L["Return Final Response"]

    C --> L
    E --> L
```

### Supported Decisions

| Decision | Description | Financial Effect |
|---|---|---|
| APPROVE | Transaction is permitted. | Apply the appropriate credit or debit. |
| HOLD | Transaction requires analyst review. | Reserve the outgoing amount. |
| DECLINE | Transaction is rejected. | Do not debit the account. |
| ACK | Non-money event is acknowledged. | Update relevant session state. |

### Analyst Verdicts

| Verdict | Behaviour |
|---|---|
| LEGIT | Finalizes an existing held transaction. |
| FRAUD | Releases the held funds and records the applicable fraud information. |

---

## API Endpoints

Night Watch implements the two required REST API endpoints.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Checks backend service availability. |
| POST | `/decide` | Processes banking events and returns decisions. |

### Health Response

```json
{
  "status": "ok"
}
```

### Supported Banking Events

| Event | Description |
|---|---|
| `SESSION_START` | Initializes a banking session. |
| `SESSION_END` | Ends a banking session. |
| `LOGIN` | Records authentication activity. |
| `SIM_SWAP` | Records SIM card changes. |
| `DEVICE_CHANGE` | Records device changes. |
| `PASSWORD_RESET` | Records password reset activity. |
| `BENEFICIARY_ADD` | Registers beneficiary information. |
| `TRANSFER` | Processes outgoing fund transfers. |
| `CARD_TXN` | Processes card transactions. |
| `MFS_CASHOUT` | Processes mobile financial service withdrawals. |
| `BILL_PAY` | Processes bill payments. |
| `SALARY_CREDIT` | Processes incoming salary credits. |
| `REMITTANCE_IN` | Processes incoming remittances. |
| `RULES_UPDATE` | Compiles and updates active banking rules. |
| `ANALYST_VERDICT` | Resolves held transactions. |

### Illustrative Transaction Response

```json
{
  "decision": "HOLD",
  "reason_codes": ["ACCOUNT_TAKEOVER"],
  "matched_rules": ["R-ATO-03"],
  "actions": [],
  "balance_after": 65000,
  "facts": {
    "f.failed_logins_45m": 2,
    "f.mins_since_sim_swap": 15
  },
  "explanation": "HOLD: ACCOUNT_TAKEOVER; matched rules: R-ATO-03"
}
```

Actual response fields and values depend on the processed
event and active ruleset.

### HTTP Status Codes

| Status Code | Description |
|---|---|
| 200 | Successful event processing. |
| 400 | Invalid request or event payload. |
| 409 | Payload mismatch or stale sequence. |
| 422 | Rule compilation failure. |

### Error Handling

The system handles:

- Invalid event payloads
- Missing required fields
- Unknown or invalid accounts
- Duplicate events
- Payload mismatches
- Stale sequence numbers
- Rule compilation failures

Failed rule updates preserve the previous valid ruleset.

---

## Concurrency and Reliability

Night Watch is designed to maintain consistent financial
operations under concurrent banking requests.

| Mechanism | Purpose |
|---|---|
| Asyncio | Asynchronous request processing |
| Session-Level Locking | Prevents conflicting financial state updates |
| Sequence Management | Preserves event processing order |
| Idempotency | Prevents duplicate financial effects |
| Session Isolation | Separates independent banking sessions |
| SQLite Journaling | Supports optional persistent event recovery |
| Rule Caching | Reduces unnecessary model API requests |
| Compilation Time Budget | Limits AI compilation duration |

---

## Tech Stack

### Backend and Banking Engine

| Technology | Purpose |
|---|---|
| Python | Core programming language |
| FastAPI | REST API implementation |
| Uvicorn | ASGI application server |
| Asyncio | Concurrency and event management |
| SQLite | Optional persistent event journaling |
| Python Dictionaries | Session state and financial data |

### Artificial Intelligence

| Technology | Purpose |
|---|---|
| GPT-OSS 120B | Natural-language rule understanding |
| HTTPX | Asynchronous model API communication |
| Prompt Engineering | Rule interpretation and keyword mapping |
| Structured JSON | Machine-readable banking rules |
| Deterministic Rule Engine | Logical decision execution |
| python-dotenv | Environment configuration |

### Development and Deployment

| Technology | Purpose |
|---|---|
| Pytest | Automated unit and integration testing |
| Docker | Container-based deployment |
| Git | Version control |
| GitHub | Collaborative development |

---

## Project Structure

The integrated baseline follows the structure below.
The final feature and ledger contributions may introduce
additional modules and test files.

```text
Pessimisters-Night-Watch/
|
|-- app/
|   |-- __init__.py
|   |-- main.py
|   |-- engine.py
|   |-- validation.py
|   |-- features.py
|   |
|   |-- ai/
|       |-- __init__.py
|       |-- compiler.py
|       |-- prompts.py
|       |-- rule_engine.py
|       |-- rule_schema.py
|
|-- tests/
|   |-- test_backend.py
|   |-- test_rules.py
|
|-- fixtures/
|   |-- Night_Watch_Night_0.json
|
|-- scripts/
|   |-- replay_night0.py
|
|-- docs/
|
|-- .env.example
|-- .gitignore
|-- .dockerignore
|-- Dockerfile
|-- requirements.txt
|-- requirements-dev.txt
|-- pytest.ini
|-- README.md
```

The dedicated feature contribution may replace `features.py`
with an `app/features/` package after integration.

---

## Run Locally

Make sure Python is installed on your system.

### 1. Navigate to the Project Directory

```bash
cd Pessimisters-Night-Watch
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

### 3. Activate the Virtual Environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
source venv/bin/activate
```

### 4. Install Dependencies

```bash
python -m pip install -r requirements-dev.txt
```

### 5. Environment Configuration

The project includes `.env.example` as an environment
configuration template.

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER` | Model API transport |
| `LLM_MODEL` | Model identifier |
| `LLM_API_KEY` | Private API credential |
| `LLM_BASE_URL` | Model provider endpoint |
| `COMPILE_BUDGET_S` | Rule compilation time budget |
| `NIGHTWATCH_DB` | Optional SQLite journal path |

Private API credentials must be supplied by the authorized
API operator through the local environment or deployment
secret settings.

Never commit private credentials or actual `.env` files
to the repository.

### 6. Start the Backend Server

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

The backend runs locally on port `8000`.

### 7. Verify Backend Health

Send a GET request to `/health`.

Expected response:

```json
{
  "status": "ok"
}
```

---

## Testing and Verification

### Automated Testing

Run the complete test suite:

```bash
python -m pytest -v
```

The test suite covers:

- Rule compilation using mocked LLM responses
- Rule schema validation
- Comparison operators
- Nested logical conditions
- Historical feature calculation
- Decision aggregation
- Winning reason codes
- Compilation failure handling
- Dynamic ruleset updates
- Concurrent requests
- Out-of-order events
- Duplicate deliveries
- Session isolation
- Financial balance accuracy
- Analyst verdicts
- HOLD and FREEZE operations
- SQLite journal recovery

### Organizer Practice Night

The repository includes the organizer-provided Night 0
practice fixture.

With the backend running, execute:

```bash
python scripts/replay_night0.py
```

The expected result is:

```text
7/7 deliveries passed
```

A successful live replay requires a functioning external
model API configuration.

### Verification Status

| Test Category | Last Verified Status |
|---|---|
| Integrated Baseline Automated Tests | 36/36 Passed |
| AI Module Unit Tests | 23/23 Passed |
| Backend Automated Tests | 13/13 Passed |
| Night 0 Mock-Based Testing | Passed |
| Backend Health Endpoint | HTTP 200 |
| Live Night 0 Replay | 5/7 Passed in the last recorded run |
| External LLM Rate Limit Handling | Further verification required |
| Final Feature and Ledger Integration | Requires final validation |
| Hidden Grader Tests | Not verified |

The recorded live replay encountered an external provider
rate limit. Automated test results do not establish
successful live LLM performance.

---

## Deployment

Night Watch is designed for deployment as a publicly
accessible HTTPS backend service.

The application does not require a frontend.

### Deployment Requirements

| Requirement | Target |
|---|---|
| Public Backend | HTTPS Base URL |
| Health Readiness | Within 90 seconds |
| Request Timeout | Within 8 seconds |
| Evaluation Availability | 48 hours |
| Concurrent Requests | Support concurrent banking sessions and request bursts |

### Docker Build

```bash
docker build -t night-watch .
```

The included Docker configuration supports container-based
backend deployment.

The application should use a single worker and instance
under the current session-state architecture to preserve
consistent in-memory banking state.

Persistent journaling requires compatible durable storage.

The final deployed service must be verified using both
health checks and live transaction replay.

---

## Security and Data Integrity

Night Watch incorporates the following safeguards:

- Private environment-based credential management
- Session-level state isolation
- Request payload validation
- Deterministic financial calculations
- Duplicate transaction prevention
- Compiled rule validation
- Controlled rule update activation
- Persistent event journaling support
- Traceable decision explanations

The system operates on synthetic banking data provided
for the hackathon.

It is not connected to real banking accounts or payment
services.

---

## Project Status and Limitations

Night Watch is a hackathon-focused banking risk management
implementation.

- AI-generated rules require structural and semantic validation.
- External model availability, rate limits and compilation
  latency may affect live rule compilation.
- The integrated baseline does not include an automatic
  offline compiler fallback.
- In-memory session state requires compatible persistent
  journaling for recovery after a restart.
- Organizer practice tests do not guarantee hidden grader
  performance.
- Final deployment availability and 48-hour uptime must
  be verified.
- Production banking usage would require additional security,
  regulatory and financial validation.

---

## Team Pessimisters

Developed for **BYTE CITY — AI Hackathon, RUET CSE Fest 2K27**.

| Team Role | Responsibility |
|---|---|
| Backend and System Architecture | API, concurrency, event ordering, session management and deployment |
| AI and Rule Engine | LLM integration, prompt engineering, rule compilation, schema validation and deterministic evaluation |
| Facts and Feature Engineering | Historical feature extraction, transaction facts and feature integration |
| Ledger and Banking Logic | Financial operations, balances, holds, freezes and analyst verdicts |

---

## Our Vision

To demonstrate how artificial intelligence and deterministic
software engineering can work together to build reliable,
adaptable and explainable financial decision systems.

| Traditional Static Systems | Night Watch |
|---|---|
| Hardcoded banking policies | Dynamic natural-language rules |
| Manual rule implementation | AI-assisted rule compilation |
| Limited decision transparency | Explainable decisions |
| Repeated manual modifications | Runtime ruleset updates |
| Potentially inconsistent execution | Deterministic financial logic |

---

<div align="center">

### Understand the Rules. Protect the State. Decide Consistently.

**Intelligent Rules. Reliable Banking. Explainable Decisions.**

Developed by **Team Pessimisters**

**NIGHT WATCH**

**BYTE CITY | RUET CSE Fest 2K27**

</div>

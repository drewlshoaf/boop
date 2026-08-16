# Boop Marketplace

Boop is a local-first, two-sided marketplace foundation for agentic real-estate
buyers and sellers. This first vertical slice implements price negotiation with a
mandatory human approval gate, multiple buyers and sellers, immutable audit events,
offer history, questions/answers, and versioned Markdown documents.

The default `mock` negotiator is deterministic and needs no API key. Its typed
decision boundary is ready to be replaced by LangGraph, OpenAI, or Anthropic without
giving an LLM direct database write access.

## Run locally

Requirements: Docker with Compose.

```bash
cp .env.example .env
docker compose up --build
```

Then open:

- Interactive marketplace demo: <http://localhost:8080>
- API and OpenAPI docs: <http://localhost:8080/docs>
- Health: <http://localhost:8080/health>

The environment automatically seeds 12 buyer agents, 8 seller agents, and 9 rich
property listings. Re-run the idempotent seed manually with:

```bash
docker compose exec api python -m app.seed
```

The seed output includes the negotiation and human party IDs. Start the draft with:

```bash
curl -X POST http://localhost:8080/v1/negotiations/NEGOTIATION_ID/start
```

The buyer worker will create an action proposal. Review it at:

```bash
curl http://localhost:8080/v1/negotiations/NEGOTIATION_ID/approvals
```

Approve it using the owning human's party ID:

```bash
curl -X POST http://localhost:8080/v1/actions/PROPOSAL_ID/decision \
  -H 'content-type: application/json' \
  -d '{"approved":true,"decided_by_party_id":"BUYER_PARTY_ID","note":"Approved"}'
```

Approval executes the action and enqueues the opposing side's next turn. Repeat until
agreement, rejection, withdrawal, expiry, or the round limit.

## Architecture

```text
client/human -> Caddy :8080 -> FastAPI -> Postgres
                                  |
                                  +-> Redis/arq -> worker -> action proposal
                                                          |
human approval <-------------------------------------------+
      |
      +-> validated executor -> offers/messages/documents + audit events
```

Services in `compose.yaml` mirror a later AWS deployment shape:

| Local | Future analogue |
|---|---|
| Postgres 16 | RDS Postgres |
| Redis 7 | ElastiCache Redis |
| API and arq worker containers | ECS services |
| Caddy | ALB/API ingress |

## Core guarantees

- Agent output is only a proposal. No offer, acceptance, rejection, message, or
  document exists until the owning human/organization approves it.
- Agent ownership is checked at decision time. A buyer cannot approve a seller
  agent's proposed action, or vice versa.
- Every proposal, approval, decline, execution, offer transition, message, and
  document creates an ordered append-only negotiation event.
- Money uses fixed precision decimals. Buyer ceilings and seller floors are enforced
  by the local strategy and are not copied into public offer/event payloads.
- Counteroffers explicitly reference and supersede an active opposing offer.
- Multiple buyer and seller agents can participate in one negotiation.
- Generated records are content-hashed and versioned. They are explicitly not legal
  advice or binding purchase contracts.

## Domain and API

The main resources are:

- `Party`: the human or organization ultimately responsible for an agent.
- `AgentProfile`: buyer/seller role, patience (0–100), aggressiveness (0–100), and
  confidential price boundary.
- `Property`: typed searchable fields plus restrictions, disclosures, features,
  valuation, geospatial, and custom metadata JSON.
- `NegotiationParticipant`: an agent's role in one multi-party negotiation.
- `ActionProposal`: the approval boundary and agent rationale.
- `Offer`, `Message`, `Document`: artifacts created only after approval.
- `NegotiationEvent`: ordered, immutable audit history.

Use OpenAPI at `/docs` for all request schemas. Manual proposed actions support:
`make_offer`, `counter_offer`, `accept_offer`, `reject_offer`, `ask_question`,
`answer_question`, `produce_document`, and `withdraw`.

## Development

```bash
make test
make lint
docker compose exec api alembic current
docker compose exec api alembic upgrade head
```

The API container runs migrations at startup. Create future revisions with:

```bash
docker compose exec api alembic revision --autogenerate -m "description"
```

## Deliberate first-slice boundaries

This is an executable backend foundation, not a production brokerage system. Before
production it still needs authentication/authorization, tenant isolation, PII and
secret management, fair-housing/compliance controls, rate limits, idempotency keys,
notification delivery, observability, backups, and attorney-reviewed jurisdictional
contract templates. OpenAI/Anthropic and LangGraph providers are intentionally left
behind the typed negotiator interface rather than partially wired.

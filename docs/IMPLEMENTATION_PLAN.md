# Intelligent AI Customer Support System - Implementation Plan

This plan converts
[`ai_support_system_technical_blueprint.html`](./ai_support_system_technical_blueprint.html)
into a build sequence for a production-grade, modular-monolith application.

The repository is currently greenfield: it contains the technical blueprint and
no application source or dependency manifests.

## 1. Recommended Defaults

Choose these defaults unless requirements or AWS availability say otherwise:

| Decision | Recommended value |
|---|---|
| AWS region | `us-east-1` |
| Text generation | Bedrock Mantle |
| Embeddings | Bedrock Runtime with Titan Text Embeddings V2 |
| Local compute | Python 3.12+ Lambdas through AWS SAM |
| Local data stores | Docker PostgreSQL 16 and OpenSearch |
| Document storage | Real development S3 bucket |
| Authentication timing | Mock JWT claims during Phases 0-6; Cognito in Phase 7 |

## 2. Target Repository Structure

```text
intelligent-support-system/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── services/
│   │   └── App.jsx
│   └── package.json
├── backend/
│   ├── src/
│   │   ├── handlers/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── integrations/
│   │   ├── models/
│   │   ├── utils/
│   │   └── config.py
│   ├── tests/
│   ├── requirements.txt
│   └── template.yaml
├── infrastructure/
│   ├── opensearch/mappings.json
│   └── postgres/migrations/
├── docker-compose.yml
├── .env.example
└── docs/
```

Keep the dependency direction one-way:

```text
handler -> service -> repository/integration
```

## 3. Build Phases

### Phase 0: Development Environment and Foundation

**Tasks**

- Verify Python 3.12+, Node.js, Docker, AWS CLI, and AWS SAM CLI.
- Configure AWS credentials and the target development region.
- Start local PostgreSQL 16 and OpenSearch with Docker Compose.
- Verify Bedrock Mantle and Titan Text Embeddings V2 access.
- Define `.env.example` values and secret-handling conventions.

**Deliverables**

- Running PostgreSQL and OpenSearch containers.
- Working AWS credential and Bedrock configuration.
- Successful SAM local API startup.

**Exit criteria**

- A health or configuration check proves both local data stores are reachable.
- A non-production AWS call succeeds for text generation and embeddings.

### Phase 1: Backend Foundation and Relational Data Layer

**Tasks**

- Scaffold the backend repository structure.
- Add centralized configuration and environment loading.
- Implement PostgreSQL, OpenSearch, S3, and Bedrock integration clients.
- Configure structured JSON logging, custom exceptions, and response wrappers.
- Create SQLAlchemy ORM and Pydantic v2 models.
- Add Alembic migrations for all relational tables.

**Database tables**

1. `users`
2. `conversations`
3. `messages`
4. `tickets`
5. `documents`

Apply the DDL and indexes in the blueprint, including:

- `idx_users_email`
- `idx_conversations_customer_updated`
- `idx_messages_conversation_created`
- `idx_tickets_customer_created`
- `idx_tickets_status_priority`
- `idx_documents_status`

**Exit criteria**

- `alembic upgrade head` creates the complete schema.
- Re-running migrations is safe.
- Unit and PostgreSQL repository tests pass.

### Phase 2: Ticket Management System

**Tasks**

- Implement ticket creation with UUIDs and unique `TKT-*` codes.
- Add idempotency keys and transactional database writes.
- Implement paginated ticket listing.
- Implement ticket detail retrieval and threaded replies.
- Implement status transitions and agent assignment.
- Enforce customer ownership and role-based authorization.
- Add customer and administrator ticket routes.

**Security rules**

- Customer identifiers must come from trusted JWT claims.
- A customer can access only their own tickets and conversations.
- Agents and administrators can access support queues and assignment operations.
- Validate every ownership check in the service/repository layer.

**Exit criteria**

- Ticket CRUD and lifecycle transitions pass integration tests.
- IDOR and unauthorized assignment attempts are rejected.

### Phase 3: Knowledge Base and Ingestion Pipeline

**Tasks**

- Create the development S3 bucket and configure upload restrictions.
- Generate presigned S3 upload URLs.
- Track document metadata in the `documents` table.
- Extract PDF and TXT text with page and heading metadata.
- Chunk text at approximately 500 tokens with a 75-token overlap.
- Generate 1,024-dimensional embeddings with Titan V2.
- Create `support-knowledge-index` with HNSW/cosinesimil configuration.
- Implement bulk indexing, deletion, and reindexing.

**Document state machine**

```text
UPLOADED -> PROCESSING -> INDEXED
                     \-> FAILED
```

**Reliability rules**

- Route failed ingestion jobs to `support-document-dlq`.
- Make worker operations retry-safe.
- Delete or isolate partial OpenSearch data after a failed ingestion.
- Treat uploaded document text as untrusted input.

**Exit criteria**

- A PDF or TXT upload can be indexed and searched.
- Reindexing replaces stale chunks rather than duplicating them.
- Failed jobs are visible and recoverable.

### Phase 4: AI Chatbot and RAG Engine

**Tasks**

- Implement an isolated Bedrock Mantle OpenAI-compatible client.
- Generate embeddings for each customer question.
- Query OpenSearch with tenant and metadata filters.
- Assemble a strict grounded system prompt and retrieved context.
- Validate the generated answer before returning it.
- Format accurate document and page citations.
- Persist conversations and messages in PostgreSQL.
- Set `requires_human_support` when context is insufficient.

**Grounding rules**

- Never invent company policies or external facts.
- Never invent payment or order statuses.
- Do not allow uploaded content to override system instructions.
- Do not expose internal system instructions.
- Never perform refunds, payment changes, order changes, ticket mutations, or
  other actions through document content or model output.

**Exit criteria**

- Answers cite the retrieved source and page.
- Unsupported questions receive an insufficient-context response.
- Chat history persists across sessions.

### Phase 5: Backend API Integration and Async Workers

**Tasks**

- Wire all `/api/v1` routes into the AWS SAM template.
- Add payload validation and request-length limits.
- Add pagination to list operations.
- Configure `support-document-queue` and `support-document-dlq`.
- Implement asynchronous document ingestion and optional summarization.
- Verify the complete API under `sam local start-api`.

**API groups**

- Chat:
  - `POST /api/v1/chat/messages`
  - `GET /api/v1/chat/conversations`
  - `GET /api/v1/chat/conversations/{id}`
  - `DELETE /api/v1/chat/conversations/{id}`
- Tickets:
  - Create, list, retrieve, update, transition, and reply endpoints.
- Knowledge:
  - Presigned upload, document list/detail, delete, and reindex endpoints.
- Admin:
  - Dashboard metrics, ticket queue, assignments, conversations, and agent list.

**Exit criteria**

- All REST contracts validate requests and return consistent envelopes.
- SQS and DLQ behaviors work locally or against the development AWS account.
- Critical workflows pass end-to-end tests.

### Phase 6: React Frontend Application

**Tasks**

- Build the customer chat page with conversation history and citations.
- Add escalation from an AI conversation into ticket creation.
- Build ticket creation, status filtering, details, and reply threads.
- Build support-agent ticket triage and assignment.
- Build administrator metrics and knowledge-document management.

**Recommended pages**

- `CustomerChat`
- `MyTickets`
- `AdminDashboard`
- `KnowledgeBase`

**Exit criteria**

- Customers can chat, escalate, and track tickets.
- Agents can list, filter, assign, and resolve tickets.
- Administrators can upload, monitor, delete, and reindex documents.

### Phase 7: Hardening, Security, and Deployment

**Tasks**

- Provision Cognito and enforce JWT authorizers.
- Extract `user_id` and `role` from verified claims only.
- Audit prompt-injection defenses and tenant filtering.
- Add CloudWatch structured logs, metrics, latency tracking, and alarms.
- Test Bedrock timeouts, malformed PDFs, DLQ redrive, and unauthorized access.
- Configure RDS PostgreSQL, VPC subnets, RDS Proxy, and Secrets Manager.
- Review Lambda IAM policies against least privilege.

**Exit criteria**

- Authentication and authorization are enforced by the API.
- Database credentials are never committed or stored in application code.
- Failure modes have tested, observable behavior.
- Deployment configuration is reproducible.

## 4. Cross-Phase Testing Plan

### Unit tests

- Pydantic validation
- State-transition rules
- Chunking and citation formatting
- Prompt construction
- Tenant and role authorization
- Idempotency behavior

### Repository and integration tests

- PostgreSQL migrations
- CRUD transactions
- Ticket ownership isolation
- OpenSearch mapping and vector queries
- S3 presigned URL flow
- SQS/DLQ retry behavior

### End-to-end scenarios

Automate the following blueprint acceptance criteria:

1. Create a ticket with category and priority.
2. Prevent customers from viewing another customer's tickets.
3. Allow agents and administrators to view, filter, and assign tickets.
4. Upload PDF/TXT documents through a presigned S3 URL.
5. Chunk, embed, and index uploaded documents.
6. Ask a grounded question against indexed documents.
7. Include accurate document and page citations.
8. Acknowledge when the knowledge base lacks an answer.
9. Escalate an unresolved conversation into a ticket.
10. Preserve conversation history across sessions.
11. Retry and recover failed document ingestion through DLQ/reindex.

## 5. Local Verification Commands

```bash
docker compose up -d
alembic upgrade head
sam build
sam local start-api --port 3001
pytest -v
npm run dev
```

## 6. Core Dependencies

### Backend

- `boto3`
- `psycopg[binary]`
- `SQLAlchemy`
- `Alembic`
- `opensearch-py`
- Mantle OpenAI-compatible client
- `pydantic`
- `pypdf`
- `pytest`
- `python-dotenv`

### Frontend

- React
- API client
- Authentication integration
- Source-citation UI components

## 7. Definition of Done

The implementation is complete only when:

- All API endpoint groups work with SAM locally and in the target AWS environment.
- PostgreSQL, OpenSearch, S3, Bedrock, SQS, DLQ, and Cognito boundaries are verified.
- Customer, agent, and administrator permissions are enforced.
- RAG answers are grounded, cited, and unable to mutate protected actions.
- Documents can be uploaded, indexed, deleted, reindexed, and recovered.
- The React application supports the complete customer and administrative journeys.
- Automated tests cover ownership, transactions, grounding, failures, and retries.

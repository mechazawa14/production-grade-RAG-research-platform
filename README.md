# Production-Grade RAG Research Platform

A self-hosted, multi-user research platform built around Retrieval-Augmented
Generation (RAG), combining document intelligence, hybrid retrieval,
asynchronous processing and production-oriented backend engineering.

The platform enables users to upload PDF documents into private workspaces,
ask grounded questions, compare documents, generate research reports,
maintain research notebooks and visualize quantitative information.

Built as a full-stack Computer Science engineering project with an emphasis
on system design, security, scalability, reliability and reproducibility.

## Features

### Research Intelligence

- PDF document ingestion and text extraction
- Semantic vector search
- BM25 lexical search
- Hybrid retrieval using Reciprocal Rank Fusion
- Multi-document question answering
- Document-specific retrieval filters
- Source metadata and page-level references
- Document summarization
- Multi-document comparison
- Research report generation
- Structured data visualization
- Persistent research notebooks

### Backend Engineering

- REST API using FastAPI
- PostgreSQL relational database
- SQLAlchemy ORM and Alembic migrations
- JWT bearer authentication
- Argon2 password hashing
- User-owned workspace isolation
- Asynchronous document ingestion using Apache Kafka
- Dedicated ingestion worker
- Redis response caching
- Workspace-version-based cache invalidation
- Atomic Redis rate limiting
- Gemini and Groq provider abstraction with automatic fallback
- Persistent document, database and vector storage

### Developer Experience

- React frontend
- Docker Compose orchestration
- CPU-only embedding model execution
- Automated unit and API integration tests
- GitHub Actions CI pipeline
- Reproducible RAG evaluation benchmark
- Interactive OpenAPI documentation

## System Architecture

```mermaid
flowchart TD
    U[User Browser] --> N[Nginx]
    N --> F[React Frontend]
    N --> A[FastAPI Backend]

    A --> P[(PostgreSQL)]
    A --> R[(Redis)]
    A --> C[(ChromaDB)]
    A --> K[Apache Kafka]
    A --> S[Persistent PDF Storage]

    K --> W[Ingestion Worker]
    W --> S
    W --> E[MiniLM Embedding Model]
    W --> C
    W --> P
    W --> R

    A --> H[Hybrid Retrieval]
    H --> C
    H --> B[BM25 Search]
    H --> M[Reciprocal Rank Fusion]
    M --> L[LLM Provider Abstraction]

    L --> G[Google Gemini]
    L --> Q[Groq]
```

The application separates the frontend, API, document ingestion worker,
relational database, vector database, cache and message broker into
independent services.

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Visualization | Recharts |
| Reverse Proxy | Nginx |
| Backend | Python, FastAPI, Uvicorn |
| Relational Database | PostgreSQL |
| ORM and Migrations | SQLAlchemy, Alembic |
| Vector Database | ChromaDB |
| Embeddings | Sentence Transformers, all-MiniLM-L6-v2 |
| ML Runtime | CPU-only PyTorch |
| Lexical Retrieval | BM25 |
| Rank Fusion | Reciprocal Rank Fusion |
| LLM Providers | Google Gemini, Groq |
| Caching | Redis |
| Message Broker | Apache Kafka |
| Authentication | JWT, Argon2 |
| PDF Processing | pypdf |
| Testing | pytest, HTTPX |
| CI | GitHub Actions |
| Containerization | Docker, Docker Compose |

## Document Ingestion Pipeline

```mermaid
flowchart LR
    A[Upload PDF] --> B[Validate Request]
    B --> C[Store PDF]
    C --> D[Create Queued Document]
    D --> E[Publish Kafka Event]
    E --> F[Ingestion Worker]
    F --> G[Extract PDF Text]
    G --> H[Chunk Text]
    H --> I[Generate Embeddings]
    I --> J[Store Vectors]
    J --> K[Mark Document Ready]
    K --> L[Invalidate Workspace Cache]
```

Document uploads are accepted independently of the embedding workload.

The API stores the uploaded document, creates its database record and
publishes an ingestion event to Kafka. A dedicated worker consumes the
event, extracts text, generates embeddings and stores the resulting
vectors in ChromaDB.

Document states allow the frontend to track ingestion progress.

Deterministic chunk identifiers and vector upserts support repeatable
document ingestion.

## RAG Query Pipeline

```mermaid
flowchart TD
    A[User Question] --> B[Authenticate User]
    B --> C[Verify Workspace Ownership]
    C --> D[Validate Document Selection]
    D --> E[Rate Limit]
    E --> F{Redis Cache Hit?}

    F -->|Yes| G[Return Cached Response]
    F -->|No| H[Generate Query Embedding]

    H --> I[Semantic Search]
    H --> J[BM25 Search]

    I --> K[Reciprocal Rank Fusion]
    J --> K

    K --> L[Top-K Context]
    L --> M[Construct Grounded Prompt]
    M --> N[Primary LLM Provider]
    N -->|Failure| O[Fallback Provider]

    N -->|Success| P[Answer and Source Metadata]
    O -->|Success| P

    P --> Q[Cache Response]
    Q --> R[Return Result]
```

The retrieval pipeline combines semantic similarity with lexical matching.

Reciprocal Rank Fusion combines the rankings from both retrieval
strategies before selecting the final context supplied to the LLM.

The default query configuration retrieves five chunks, with configurable
document selection, top-k retrieval and optional distance filtering.

The generation prompt instructs the model to use the supplied context
and acknowledge insufficient evidence.

## Authentication and Workspace Isolation

- Passwords are hashed using Argon2.
- Successful authentication issues an HS256-signed JWT.
- Access tokens expire after 60 minutes.
- Protected endpoints validate bearer tokens.
- Workspace ownership is verified before accessing workspace resources.
- Retrieval is restricted to the authorized workspace and selected documents.
- Cache keys incorporate user and workspace identifiers.

Workspace isolation is enforced by the backend rather than relying
solely on frontend visibility.

## Redis Caching and Rate Limiting

Redis is used for response caching and request rate limiting.

Cached responses are isolated using user identifiers, workspace identifiers,
operation names, request payload hashes and workspace cache versions.

Default configuration:

| Setting | Value |
|---|---|
| Cache TTL | 600 seconds |
| Rate limit | 10 AI requests |
| Rate limit window | 60 seconds |

Document ingestion and deletion invalidate the relevant workspace cache
by changing its cache version.

Rate limiting uses an atomic Redis Lua operation and is applied before
cache lookup. Cached AI requests therefore also count toward the limit.

## LLM Provider Abstraction

The application supports Google Gemini and Groq through a common
generation interface.

The configured primary provider is attempted first. If generation fails,
the application attempts the secondary provider.

Structured generation can be validated against Pydantic schemas.

Provider availability, model access, quotas and response latency depend
on the configured external services.

## Getting Started

### Prerequisites

- Git
- Docker Desktop or Docker Engine with Docker Compose
- Internet access for container images, model downloads and LLM requests
- At least one valid supported LLM API key

A machine with 16 GB RAM is recommended for comfortable local development.
A dedicated GPU is not required.

Python and Node.js do not need to be installed on the host machine
when running the application entirely through Docker.

### 1. Clone the repository

```bash
git clone https://github.com/mechazawa14/production-grade-RAG-research-platform.git
cd production-grade-RAG-research-platform
```

### 2. Create the environment file

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

### 3. Configure credentials

Open `.env` in a text editor.

Generate a secure JWT signing secret:

```bash
docker run --rm python:3.14-slim python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the generated value into `JWT_SECRET_KEY`.

Obtain LLM API keys from:

- Google AI Studio: https://aistudio.google.com/apikey
- Groq Console: https://console.groq.com/keys

Configure the following variables:

```dotenv
POSTGRES_DB=rag_research
POSTGRES_USER=rag_user
POSTGRES_PASSWORD=your_local_database_password

JWT_SECRET_KEY=your_generated_secret

GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key

GEMINI_MODEL=gemini-3.6-flash
GROQ_MODEL=openai/gpt-oss-120b
LLM_PRIMARY_PROVIDER=gemini
```

The model identifiers above are the project's configured defaults.
Change them if your provider account requires a different supported model.

At least one working provider is required for AI generation.
Configuring both providers enables fallback.

If only Groq is configured, set `LLM_PRIMARY_PROVIDER=groq`.
Leave unused API key values empty.

Choose a URL-safe PostgreSQL password, since the Compose configuration
interpolates it directly into the database connection URL.

The Docker Compose configuration automatically supplies internal
PostgreSQL, Redis, Kafka and ChromaDB connection settings.

Never commit your `.env` file or share your API keys.

### 4. Build the application

```bash
docker compose build api frontend
```

The ingestion worker shares the backend image built by the API service.

The first build may take considerable time depending on internet speed
and hardware. Subsequent builds can reuse Docker's build cache.

### 5. Start the application

```bash
docker compose up -d --no-build
```

Inspect service status:

```bash
docker compose ps -a
```

The Compose stack initializes PostgreSQL, Redis, Kafka and ChromaDB,
creates the Kafka ingestion topic, applies Alembic migrations and starts
the API, worker and frontend.

The first startup may take additional time while embedding model files
are downloaded.

The kafka-init service is a one-time initialization container and is
expected to exit successfully.

### 6. Open the application

| Resource | URL |
|---|---|
| Research Platform | http://localhost:3000 |
| Swagger UI | http://localhost:3000/api/docs |
| OpenAPI Schema | http://localhost:3000/api/openapi.json |
| API Health | http://localhost:3000/api/ |
| Redis Health | http://localhost:3000/api/health/redis |
| Kafka Health | http://localhost:3000/api/health/kafka |

The frontend is bound to the local machine through port 3000.
The infrastructure services communicate through Docker's internal network.

### 7. Use the platform

1. Register a new account.
2. Log in.
3. Create a research workspace.
4. Upload PDF documents.
5. Wait for document status to become ready.
6. Ask questions or select a research tool.
7. Save useful research outputs to the notebook.

## Docker Services

| Service | Responsibility |
|---|---|
| frontend | React application and Nginx reverse proxy |
| api | FastAPI application and request processing |
| worker | Asynchronous document ingestion |
| postgres | Users, workspaces, documents and research notes |
| redis | Response cache and rate limiting |
| kafka | Document ingestion event broker |
| kafka-init | One-time Kafka topic initialization |
| chroma | Persistent vector database |

Persistent Docker volumes store relational data, vector data,
uploaded PDFs, Kafka data, Redis data and embedding model files.

### View logs

```bash
docker compose logs -f api
docker compose logs -f worker
```

### Stop the application

```bash
docker compose stop
```

### Resume the application

```bash
docker compose start
```

### Remove containers while preserving persistent data

```bash
docker compose down
```

Restart using:

```bash
docker compose up -d --no-build
```

Warning: `docker compose down -v` removes the associated persistent
volumes and can permanently delete application data.

## API Reference

The API is accessible through the frontend reverse proxy under `/api`.

### Authentication

| Method | Endpoint |
|---|---|
| POST | /register |
| POST | /login |

### Workspaces

| Method | Endpoint |
|---|---|
| POST | /workspaces |
| GET | /workspaces |
| GET | /workspaces/{workspace_id} |
| PUT | /workspaces/{workspace_id} |
| DELETE | /workspaces/{workspace_id} |

### Documents

| Method | Endpoint |
|---|---|
| POST | /workspaces/{workspace_id}/documents |
| GET | /workspaces/{workspace_id}/documents |
| DELETE | /workspaces/{workspace_id}/documents/{document_id} |

### Research Tools

| Method | Endpoint |
|---|---|
| POST | /workspaces/{workspace_id}/query |
| POST | /workspaces/{workspace_id}/summarize |
| POST | /workspaces/{workspace_id}/compare |
| POST | /workspaces/{workspace_id}/report |
| POST | /workspaces/{workspace_id}/visualize |

### Research Notebook

| Method | Endpoint |
|---|---|
| POST | /workspaces/{workspace_id}/notes |
| GET | /workspaces/{workspace_id}/notes |
| GET | /workspaces/{workspace_id}/notes/{note_id} |
| PATCH | /workspaces/{workspace_id}/notes/{note_id} |
| DELETE | /workspaces/{workspace_id}/notes/{note_id} |

### Infrastructure Health

| Method | Endpoint |
|---|---|
| GET | / |
| GET | /health/redis |
| GET | /health/kafka |

Consult the generated OpenAPI documentation for request schemas,
response formats and authentication requirements.

## Automated Testing

The project includes 34 automated tests.

| Test Suite | Tests |
|---|---|
| Redis service unit tests | 16 |
| LLM provider unit tests | 12 |
| API integration tests | 6 |
| Total | 34 |

Coverage includes:

- Cache key generation and isolation
- Cache storage and retrieval
- Workspace cache invalidation
- Rate limiting boundaries
- Redis failure handling
- LLM provider fallback
- Structured response validation
- Authentication requirements
- Workspace ownership enforcement
- Infrastructure endpoint availability

For host-side testing, install Python and the test dependencies.

```bash
python -m pip install -r requirements-test.txt
```

Run unit tests:

```bash
python -m pytest -m "not integration" -v
```

With the Docker application running, execute integration tests:

```bash
python -m pytest -m integration -v
```

Run all tests:

```bash
python -m pytest -v
```

Integration tests create synthetic accounts and clean up their test
workspaces. Synthetic accounts remain in the database.

## Continuous Integration

GitHub Actions automatically performs:

- Python dependency installation
- Python source compilation checks
- Backend unit tests
- Frontend dependency installation
- Frontend production build

The CI pipeline runs on configured branch pushes and pull requests.

API integration tests and live RAG evaluation are executed separately
because they require running infrastructure and, for evaluation,
external LLM credentials.

## RAG Evaluation

A reproducible benchmark evaluates the complete document ingestion
and RAG query pipeline using three synthetic PDF documents and eight
questions.

### Recorded Results

| Metric | Result |
|---|---|
| Questions evaluated | 8 |
| Document Hit@2 | 100% (7/7 answerable questions) |
| Mean document recall | 100% |
| Keyword match rate | 100% (7/7 answerable questions) |
| Manual factual verification | 7/7 |
| Multi-document reasoning | Passed |
| Document filtering | Passed |
| Unanswerable question abstention | Passed |
| Average response latency | 20.034 seconds |
| Minimum response latency | 2.243 seconds |
| Maximum response latency | 30.374 seconds |

These results describe a small controlled synthetic benchmark,
not general-purpose RAG accuracy.

Reproduce the benchmark with the application running:

```bash
python -m pip install -r evaluation/requirements.txt
python evaluation/run_evaluation.py
```

See [Evaluation Documentation](evaluation/README.md) and
[Recorded Results](evaluation/results.json) for methodology,
individual answers and limitations.

## Repository Structure

```text
production-grade-RAG-research-platform/
|
|-- .github/workflows/
|   `-- ci.yml
|-- alembic/
|-- evaluation/
|   |-- dataset.json
|   |-- run_evaluation.py
|   |-- results.json
|   |-- requirements.txt
|   `-- README.md
|-- frontend/
|-- tests/
|-- main.py
|-- database.py
|-- models.py
|-- rag.py
|-- research.py
|-- llm_service.py
|-- redis_service.py
|-- kafka_service.py
|-- ingestion_worker.py
|-- alembic.ini
|-- pytest.ini
|-- requirements.txt
|-- requirements-docker.txt
|-- requirements-test.txt
|-- Dockerfile
|-- compose.yaml
|-- .env.example
`-- README.md
```

## Engineering Decisions

| Decision | Rationale |
|---|---|
| Separate ingestion worker | Decouple document processing from API requests |
| Kafka | Event-driven ingestion and independent consumer processing |
| Redis | Reduce repeated generation work and enforce request limits |
| Hybrid retrieval | Combine semantic relevance with lexical matching |
| Rank fusion | Combine retrieval rankings without directly comparing incompatible scores |
| PostgreSQL | Relational integrity and persistent application state |
| ChromaDB | Dedicated vector storage and metadata-filtered retrieval |
| Provider abstraction | Reduce dependence on a single LLM provider |
| CPU-only PyTorch | Avoid unnecessary CUDA dependencies for local CPU inference |
| Docker Compose | Reproducible multi-service development environment |
| Alembic | Version-controlled database schema evolution |

## Troubleshooting

### Application is not available immediately

Inspect startup progress:

```bash
docker compose ps -a
docker compose logs --tail=100 api
```

Initial model downloads and database initialization may take time.

### Documents remain queued or processing

Inspect the ingestion worker and Kafka:

```bash
docker compose logs --tail=100 worker
docker compose logs --tail=100 kafka
```

### AI requests fail

Verify that:

- At least one configured API key is valid.
- The configured model is available to your account.
- Provider quotas have not been exhausted.
- Docker containers have internet connectivity.

Inspect API logs:

```bash
docker compose logs --tail=100 api
```

### Too many AI requests

The default rate limit is ten AI requests per user within a
60-second window. Wait for the rate limit window to reset.

### Port 3000 is already in use

Stop the conflicting application or modify the frontend host port
in compose.yaml.

## Security and Deployment Considerations

This project implements production-oriented engineering patterns,
but its default deployment is a local development and demonstration
environment.

It is not a security-audited, internet-facing production deployment.

- Infrastructure services use an internal Docker network.
- The frontend is bound to localhost.
- Default infrastructure settings are intended for local development.
- Public deployment requires HTTPS, hardened infrastructure,
  secret management and additional operational security controls.
- Retrieved document context is transmitted to the configured
  external LLM provider.
- Sensitive or confidential documents should not be uploaded without
  appropriate authorization and provider data-handling review.

## Known Limitations

- PDF ingestion focuses on extractable text; scanned documents may
  require additional OCR processing.
- Inline LLM citation formatting and source numbering are not
  guaranteed to map precisely to deduplicated source metadata.
- Generated answers and visualizations require human verification.
- External LLM availability and quotas affect generation reliability.
- Simultaneous provider failure currently returns HTTP 500.
- Kafka runs as a single broker with replication factor one.
- Cross-service document operations are not fully transactional.
- Automated recovery of all interrupted ingestion states is not implemented.
- Workspace ownership is private; collaborative roles are not implemented.
- The synthetic RAG benchmark does not establish broad retrieval accuracy.
- High availability, load testing and public cloud deployment
  are outside the current release scope.

## Future Enhancements

- Advanced reranking and larger evaluation datasets
- Deterministic inline citation mapping
- OCR and additional document formats
- Improved ingestion retry and recovery mechanisms
- Distributed tracing and advanced observability
- Load testing and horizontal scaling validation
- Collaborative workspaces and role-based access control
- MCP and agentic research integrations
- Hardened cloud deployment

## Development Milestones

### Phase I - Foundation

Authentication, workspaces, PostgreSQL, document management,
embeddings, vector storage and basic RAG.

### Phase II - Research Intelligence

Hybrid retrieval, multi-document analysis, summarization,
comparison, research notebooks, reports and visualization.

### Phase III - Production Engineering

Provider abstraction, Redis, Kafka, React frontend,
Docker Compose, automated testing, CI and RAG evaluation.

---

Built as an engineering-focused research platform integrating
AI systems, backend development and distributed system design.

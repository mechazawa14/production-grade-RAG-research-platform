# RAG Evaluation

## Objective

Evaluate the research platform's retrieval quality, factual
answer generation, multi-document reasoning, document filtering,
abstention behavior and end-to-end response latency.

## Methodology

- Three synthetic PDF documents
- Eight evaluation questions
- Four direct factual questions
- Two multi-document reasoning questions
- One document-filtered question
- One unanswerable question
- Hybrid semantic and BM25 retrieval with reciprocal rank fusion
- Retrieval top_k = 2
- Real API requests and real LLM generation
- Automated keyword checks and manual factual verification

## Reproduce

Start the Docker Compose application and configure valid LLM
provider credentials.

Install the evaluation dependencies:

    python -m pip install -r evaluation/requirements.txt

Run:

    python evaluation/run_evaluation.py

The script creates a synthetic user and workspace, generates and
uploads PDFs, waits for asynchronous ingestion, evaluates queries,
writes results.json and attempts workspace cleanup.

The synthetic user account remains because account deletion is
not currently implemented.

## Benchmark Results

Recorded on December 13, 2026.

| Metric | Result |
|---|---|
| Questions evaluated | 8 |
| Document Hit@2 | 100% (7/7 answerable questions) |
| Mean document recall | 100% |
| Keyword match rate | 100% (7/7 answerable questions) |
| Manual factual verification | 7/7 |
| Document filtering | Passed |
| Unanswerable question abstention | Passed |
| Average response latency | 20.034 seconds |
| Minimum response latency | 2.243 seconds |
| Maximum response latency | 30.374 seconds |
| Workspace cleanup | HTTP 200 |

## Observations

The platform successfully retrieved relevant documents,
answered factual questions, combined evidence across documents,
respected document selection and abstained when the requested
information was unavailable.

An initial evaluation attempt failed because both external LLM
providers encountered connection errors. Retrieval and workspace
cleanup succeeded. A subsequent run completed successfully after
network connectivity was restored.

## Limitations

- The dataset is small and synthetic.
- Results do not establish general-purpose RAG accuracy.
- Keyword matching is a proxy, not a complete semantic metric.
- Inline citation formatting and source numbering are inconsistent.
- Generated line references are not independently validated.
- Returned sources are deduplicated by document and page.
- Response latency depends on external provider availability.
- Simultaneous provider failure currently returns HTTP 500.
- Results may vary across models, providers and evaluation runs.

The recorded results are available in results.json.

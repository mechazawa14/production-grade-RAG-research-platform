import json
import os
import re
import time
import uuid
import tempfile
from pathlib import Path

import httpx
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent

BASE_URL = os.getenv(
    "TEST_API_URL",
    "http://localhost:3000/api"
).rstrip("/")

DOCUMENTS = {
    "atlas.pdf": [
        "Project Atlas - Storage Infrastructure",
        "Maximum storage capacity: 480 terabytes.",
        "Backup interval: 15 minutes.",
        "Recovery time objective: 45 minutes.",
        "Annual operating cost: USD 24000.",
        "The project uses distributed storage."
    ],
    "orion.pdf": [
        "Project Orion - Event Processing Infrastructure",
        "Maximum throughput: 7200 events per second.",
        "Recovery time objective: 20 minutes.",
        "Annual operating cost: USD 36000.",
        "The project processes asynchronous events."
    ],
    "sentinel.pdf": [
        "Project Sentinel - Security Infrastructure",
        "Encryption algorithm for stored data: AES-256.",
        "Annual operating cost: USD 18000.",
        "Security audit interval: 90 days.",
        "The project monitors infrastructure security."
    ]
}


def normalize(text):
    text = text.lower()
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    return " ".join(text.split())


def generate_pdf(path, lines):
    pdf = canvas.Canvas(str(path))
    y = 780

    for line in lines:
        pdf.drawString(50, y, line)
        y -= 25

    pdf.save()


def request(client, method, path, **kwargs):
    response = client.request(method, path, **kwargs)

    if not response.is_success:
        raise RuntimeError(
            f"{method} {path}: "
            f"{response.status_code} {response.text}"
        )

    return response.json() if response.content else {}


def get_document_id(document):
    return document.get("id", document.get("document_id"))


def wait_for_documents(client, workspace_id, expected_count):
    deadline = time.monotonic() + 180

    while time.monotonic() < deadline:
        data = request(
            client,
            "GET",
            f"workspaces/{workspace_id}/documents"
        )

        documents = (
            data if isinstance(data, list)
            else data.get("documents", [])
        )

        if any(d.get("status") == "failed" for d in documents):
            raise RuntimeError("Document ingestion failed")

        ready = [
            d for d in documents
            if d.get("status") == "ready"
        ]

        print(
            f"Documents ready: {len(ready)}/{expected_count}"
        )

        if len(ready) == expected_count:
            return ready

        time.sleep(3)

    raise TimeoutError("Document ingestion timed out")


def evaluate():
    dataset = json.loads(
        (ROOT / "dataset.json").read_text(encoding="utf-8-sig")
    )

    results = []
    workspace_id = None

    with httpx.Client(
        base_url=BASE_URL + "/",
        timeout=120.0
    ) as client:

        email = f"eval-{uuid.uuid4().hex}@example.com"
        password = "EvaluationTest123!"

        request(
            client, "POST", "register",
            json={"email": email, "password": password}
        )

        login = request(
            client, "POST", "login",
            json={"email": email, "password": password}
        )

        client.headers["Authorization"] = (
            f"Bearer {login['access_token']}"
        )

        try:
            workspace = request(
                client, "POST", "workspaces",
                json={"name": "Synthetic RAG Evaluation"}
            )

            workspace_id = workspace.get(
                "id", workspace.get("workspace_id")
            )

            if workspace_id is None:
                raise RuntimeError("Workspace ID missing")

            with tempfile.TemporaryDirectory() as directory:

                for filename, lines in DOCUMENTS.items():
                    path = Path(directory) / filename

                    generate_pdf(path, lines)

                    with path.open("rb") as file:
                        request(
                            client,
                            "POST",
                            f"workspaces/{workspace_id}/documents",
                            files={
                                "file": (
                                    filename,
                                    file,
                                    "application/pdf"
                                )
                            }
                        )

                    print(f"Uploaded: {filename}")

            documents = wait_for_documents(
                client, workspace_id, len(DOCUMENTS)
            )

            document_ids = {
                d["filename"]: get_document_id(d)
                for d in documents
            }

            for index, case in enumerate(dataset, start=1):

                payload = {
                    "question": case["question"],
                    "top_k": 2
                }

                if case.get("document_filter"):
                    payload["document_ids"] = [
                        document_ids[name]
                        for name in case["document_filter"]
                    ]

                start = time.perf_counter()

                response = request(
                    client,
                    "POST",
                    f"workspaces/{workspace_id}/query",
                    json=payload
                )

                latency = round(
                    time.perf_counter() - start, 3
                )

                answer = response["answer"]
                normalized_answer = normalize(answer)

                sources = response.get("sources", [])

                retrieved = {
                    source["filename"]
                    for source in sources
                }

                expected = set(case["expected_sources"])

                hit = (
                    bool(expected & retrieved)
                    if expected else None
                )

                source_recall = (
                    len(expected & retrieved) / len(expected)
                    if expected else None
                )

                keyword_match = (
                    all(
                        normalize(term) in normalized_answer
                        for term in case["expected_terms"]
                    )
                    if case["expected_terms"] else None
                )

                filter_pass = (
                    bool(retrieved)
                    and retrieved.issubset(
                        set(case["document_filter"])
                    )
                    if case.get("document_filter") else None
                )

                abstention_signals = [
                    "not provided",
                    "not mentioned",
                    "not specified",
                    "not contain",
                    "not available",
                    "not enough",
                    "insufficient",
                    "could not find",
                    "no information",
                    "do not provide",
                    "does not provide",
                    "not include",
                    "not stated"
                ]

                abstention_signal = (
                    any(
                        signal in normalized_answer
                        for signal in abstention_signals
                    )
                    if case["category"] == "unanswerable"
                    else None
                )

                result = {
                    "id": index,
                    "category": case["category"],
                    "question": case["question"],
                    "answer": answer,
                    "expected_terms": case["expected_terms"],
                    "expected_sources": sorted(expected),
                    "retrieved_sources": sorted(retrieved),
                    "source_metadata": sources,
                    "retrieval_hit": hit,
                    "source_recall": source_recall,
                    "keyword_match": keyword_match,
                    "document_filter_pass": filter_pass,
                    "abstention_signal": abstention_signal,
                    "latency_seconds": latency
                }

                results.append(result)

                print(f"\n--- Question {index} ---")
                print(case["question"])
                print(f"Answer: {answer}")
                print(f"Sources: {sorted(retrieved)}")
                print(f"Retrieval hit: {hit}")
                print(f"Source recall: {source_recall}")
                print(f"Keyword match: {keyword_match}")
                print(f"Filter passed: {filter_pass}")
                print(f"Abstention signal: {abstention_signal}")
                print(f"Latency: {latency}s")

                (ROOT / "results.json").write_text(
                    json.dumps(results, indent=2),
                    encoding="utf-8"
                )

        finally:
            if workspace_id is not None:
                cleanup = client.delete(
                    f"workspaces/{workspace_id}"
                )

                print(
                    f"\nWorkspace cleanup: {cleanup.status_code}"
                )

    answerable = [
        r for r in results
        if r["category"] != "unanswerable"
    ]

    hit_rate = sum(
        r["retrieval_hit"] for r in answerable
    ) / len(answerable)

    recall = sum(
        r["source_recall"] for r in answerable
    ) / len(answerable)

    keyword_accuracy = sum(
        r["keyword_match"] for r in answerable
    ) / len(answerable)

    average_latency = sum(
        r["latency_seconds"] for r in results
    ) / len(results)

    print("\n========== EVALUATION SUMMARY ==========")
    print(f"Questions evaluated: {len(results)}")
    print(f"Document Hit@2: {hit_rate:.2%}")
    print(f"Mean document recall: {recall:.2%}")
    print(f"Keyword match rate: {keyword_accuracy:.2%}")
    print(f"Average latency: {average_latency:.3f}s")
    print("Results saved to evaluation/results.json")
    print("Manual answer and citation review required.")


if __name__ == "__main__":
    evaluate()

import os

from dotenv import load_dotenv
# from google import genai
from llm_service import generate_text
from pypdf import PdfReader
import chromadb 
from sentence_transformers import SentenceTransformer

import re
import numpy as np
from rank_bm25 import BM25Okapi


load_dotenv()

# GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")  

# if GEMINI_API_KEY is None:
#     raise RuntimeError("GEMINI_API_KEY is not set")

# llm_client = genai.Client(api_key=GEMINI_API_KEY)

# ---------- Embedding Model ----------

embedding_model = SentenceTransformer(
    "all-MiniLM-L6-v2"
)


# ---------- Chroma Vector Store ----------

chroma_client = chromadb.HttpClient(
    host=os.getenv("CHROMA_HOST", "127.0.0.1"),
    port=int(os.getenv("CHROMA_PORT", "8001"))
)

collection = chroma_client.get_or_create_collection(
    name="document_chunks",
    metadata={"hnsw:space": "cosine"}
)


# ---------- PDF Parsing ----------

def parse_pdf(file_path: str):
    reader = PdfReader(file_path)

    pages = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text()

        if text and text.strip():
            pages.append({
                "page": page_number,
                "text": text.strip()
            })

    return pages


# ---------- Chunking ----------

def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 200
):
    chunks = []

    start = 0

    while start < len(text):
        end = start + chunk_size

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = end - overlap

    return chunks


# ---------- Complete Ingestion Pipeline ----------

def ingest_document(
    document_id: int,
    workspace_id: int,
    filename: str,
    file_path: str
):
    pages = parse_pdf(file_path)

    texts = []
    ids = []
    metadatas = []

    chunk_index = 0

    for page in pages:
        page_chunks = chunk_text(page["text"])

        for chunk in page_chunks:

            chunk_id = (
                f"document_{document_id}_chunk_{chunk_index}"
            )

            texts.append(chunk)

            ids.append(chunk_id)

            metadatas.append({
                "document_id": document_id,
                "workspace_id": workspace_id,
                "filename": filename,
                "page": page["page"],
                "chunk_index": chunk_index
            })

            chunk_index += 1

    if not texts:
        return 0

    embeddings = embedding_model.encode(
        texts,
        normalize_embeddings=True
    ).tolist()

    collection.upsert(
        ids=ids,
        documents=texts,
        embeddings=embeddings,
        metadatas=metadatas
    )

    return len(texts)




# ---------- Document Vector Deletion ----------

def delete_document_chunks(
    document_id: int,
    workspace_id: int
):
    collection.delete(
        where={
            "$and": [
                {"document_id": document_id},
                {"workspace_id": workspace_id}
            ]
        }
    )




# ---------- Hybrid Retrieval Helpers ----------

def tokenize_text(text: str):
    return re.findall(r"\w+", text.lower())


def bm25_search(question: str, chunks: list, top_k: int):

    if not chunks:
        return []

    tokenized_corpus = [
        tokenize_text(chunk["text"])
        for chunk in chunks
    ]

    query_tokens = tokenize_text(question)

    if not query_tokens or not any(tokenized_corpus):
        return []

    bm25 = BM25Okapi(tokenized_corpus)

    scores = bm25.get_scores(query_tokens)

    ranked_indices = np.argsort(-scores, kind="stable")

    results = []

    for index in ranked_indices:

        if scores[index] <= 0:
            continue

        results.append(chunks[index])

        if len(results) >= top_k:
            break

    return results


def reciprocal_rank_fusion(
    semantic_results: list,
    lexical_results: list,
    top_k: int,
    rank_constant: int = 60
):

    scores = {}
    chunk_lookup = {}

    for results in [semantic_results, lexical_results]:

        for rank, chunk in enumerate(results, start=1):

            chunk_id = chunk["id"]

            chunk_lookup.setdefault(chunk_id, chunk)

            scores[chunk_id] = (
                scores.get(chunk_id, 0.0)
                + 1 / (rank_constant + rank)
            )

    ranked_ids = sorted(
        scores,
        key=scores.get,
        reverse=True
    )

    return [
        {
            **chunk_lookup[chunk_id],
            "rrf_score": scores[chunk_id]
        }
        for chunk_id in ranked_ids[:top_k]
    ]





# ---------- Hybrid Retrieval ----------

def retrieve_chunks(
    question: str,
    workspace_id: int,
    top_k: int = 3,
    document_ids: list[int] | None = None,
    max_distance: float | None = None
):

    if document_ids == []:
        return []

    # 1. Construct workspace and document filters

    where_filter = {
        "workspace_id": workspace_id
    }

    if document_ids is not None:

        where_filter = {
            "$and": [
                {"workspace_id": workspace_id},
                {
                    "document_id": {
                        "$in": document_ids
                    }
                }
            ]
        }

    # 2. Generate question embedding

    query_embedding = embedding_model.encode(
        question,
        normalize_embeddings=True
    ).tolist()

    # Retrieve additional candidates for fusion

    candidate_k = top_k * 3

    # 3. Semantic search

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=candidate_k,
        where=where_filter
    )

    semantic_results = []

    for chunk_id, text, metadata, distance in zip(
        results["ids"][0],
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0]
    ):

        if max_distance is not None:
            if distance > max_distance:
                continue

        semantic_results.append({
            "id": chunk_id,
            "text": text,
            "metadata": metadata,
            "distance": distance
        })

    # 4. Retrieve eligible chunks for BM25

    corpus = collection.get(
        where=where_filter,
        include=["documents", "metadatas"]
    )

    all_chunks = []

    for chunk_id, text, metadata in zip(
        corpus["ids"],
        corpus["documents"],
        corpus["metadatas"]
    ):

        all_chunks.append({
            "id": chunk_id,
            "text": text,
            "metadata": metadata,
            "distance": None
        })

    # Preserve strict cosine-distance filtering

    if max_distance is not None:

        allowed_chunks = {
            chunk["id"]: chunk
            for chunk in semantic_results
        }

        all_chunks = [
            allowed_chunks[chunk["id"]]
            for chunk in all_chunks
            if chunk["id"] in allowed_chunks
        ]

    # 5. BM25 lexical search

    lexical_results = bm25_search(
        question=question,
        chunks=all_chunks,
        top_k=candidate_k
    )

    # 6. Reciprocal Rank Fusion

    final_chunks = reciprocal_rank_fusion(
        semantic_results=semantic_results,
        lexical_results=lexical_results,
        top_k=top_k
    )

    # 7. Retrieval diagnostics

    print(f"Semantic candidates: {len(semantic_results)}")
    print(f"Lexical candidates: {len(lexical_results)}")
    print(f"Hybrid results: {len(final_chunks)}")

    return final_chunks





def generate_answer(
    question: str,
    retrieved_chunks: list
):
    if not retrieved_chunks:
        return "I could not find relevant information in the workspace documents."

    context_parts = []

    for index, chunk in enumerate(retrieved_chunks, start=1):
        metadata = chunk["metadata"]

        context_parts.append(
            f"""
[Source {index}]
Document: {metadata['filename']}
Page: {metadata['page']}

{chunk['text']}
"""
        )

    context = "\n".join(context_parts)

    prompt = f"""
You are a research assistant answering questions from a private document knowledge base.

Answer the user's question using ONLY the supplied context.

Rules:
- Do not use outside knowledge.
- If the context does not contain enough information, say that the available documents do not provide enough information.
- Do not invent facts.
- Be concise but complete.
- When useful, refer to the supplied source numbers.

QUESTION:
{question}

CONTEXT:
{context}
"""

    return generate_text(prompt)



def build_sources(retrieved_chunks: list):
    sources = []
    seen = set()

    for chunk in retrieved_chunks:
        metadata = chunk["metadata"]

        source_key = (
            metadata["document_id"],
            metadata["page"]
        )

        if source_key not in seen:
            sources.append({
                "document_id": metadata["document_id"],
                "filename": metadata["filename"],
                "page": metadata["page"]
            })

            seen.add(source_key)

    return sources
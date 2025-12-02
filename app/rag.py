import os
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from openai import OpenAI

from .milvus_client import insert_chunks, search_similar


EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-3.5-turbo")


def _get_openai_client() -> OpenAI:
    # Uses OPENAI_API_KEY from env by default
    return OpenAI()


def generate_embeddings(texts: Sequence[str]) -> List[List[float]]:
    """
    Generate embeddings for a list of texts using OpenAI.
    """
    if not texts:
        return []

    client = _get_openai_client()
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=list(texts))
    # response.data is ordered corresponding to input
    return [item.embedding for item in response.data]


def generate_and_store_embeddings(
    file_id: str,
    chunks: Sequence[str],
) -> int:
    """
    Convenience helper: generate embeddings for `chunks` and store them in Milvus.

    Returns the number of inserted vectors.
    """
    embeddings = generate_embeddings(chunks)
    return insert_chunks(file_id=file_id, chunks=chunks, embeddings=embeddings)


def query_embedding(query: str) -> List[float]:
    """
    Generate an embedding for a single query string.
    """
    client = _get_openai_client()
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=[query])
    return response.data[0].embedding


def calculate_cosine_similarity(vec1: Sequence[float], vec2: Sequence[float]) -> float:
    """
    Simple cosine similarity between two vectors.
    """
    if len(vec1) != len(vec2):
        raise ValueError("Vectors must have the same dimensionality")

    dot = 0.0
    norm1 = 0.0
    norm2 = 0.0
    for a, b in zip(vec1, vec2):
        dot += a * b
        norm1 += a * a
        norm2 += b * b

    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / ((norm1 ** 0.5) * (norm2 ** 0.5))


def retrieve_context(
    file_id: str,
    query: str,
    top_k: int = 5,
    return_similarities: bool = False,
    query_embedding_override: Optional[Sequence[float]] = None,
) -> Dict[str, Any]:
    """
    Retrieve relevant context chunks from Milvus for a query.

    Returns a dict with:
      - chunks: List[str]
      - similarities: Optional[List[float]]
      - query_embedding: Optional[List[float]]
    """
    if query_embedding_override is not None:
        q_emb = list(query_embedding_override)
    else:
        q_emb = query_embedding(query)

    results = search_similar(
        file_id=file_id,
        query_embedding=q_emb,
        top_k=top_k,
        with_scores=True,
    )

    chunks = [r["chunk_text"] for r in results]
    distances = [r.get("distance", 0.0) for r in results]

    # Convert L2 distances to a similarity-like score in (0, 1]
    similarities = [1.0 / (1.0 + d) for d in distances]

    out: Dict[str, Any] = {"chunks": chunks}
    if return_similarities:
        out["similarities"] = similarities
    out["query_embedding"] = q_emb
    return out


def _build_system_prompt(context_chunks: Sequence[str]) -> str:
    context_text = "\n\n".join(context_chunks)
    return (
        "You are a helpful assistant answering questions based on the provided document context.\n\n"
        "Use ONLY the information in the context to answer. If the answer is not present, say you don't know.\n\n"
        f"Context:\n{context_text}\n"
    )


def generate_answer(
    query: str,
    context_chunks: Sequence[str],
    message_history: Optional[List[Dict[str, str]]] = None,
) -> str:
    """
    Generate an answer using OpenAI chat completion, given retrieved context and optional history.

    `message_history` is a list of dicts: [{ "role": "user"|"assistant", "content": "..." }, ...]
    """
    client = _get_openai_client()

    system_prompt = _build_system_prompt(context_chunks)

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]

    if message_history:
        # Optionally truncate history to keep token usage under control
        trimmed_history = message_history[-10:]
        messages.extend(trimmed_history)

    messages.append({"role": "user", "content": query})

    response = client.chat.completions.create(
        model=CHAT_MODEL,
        messages=messages,
        temperature=0.2,
    )

    return response.choices[0].message.content or ""



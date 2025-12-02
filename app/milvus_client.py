import os
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    connections,
    utility,
)

from .models.schema import PDF_CHUNKS_SCHEMA


_DEFAULT_ALIAS = "default"


def connect_milvus(alias: str = _DEFAULT_ALIAS) -> None:
    """
    Establish a connection to Milvus (Standalone or Lite) using environment configuration.

    Environment variables:
      - USE_MILVUS_LITE=true|false
      - MILVUS_HOST (default: 127.0.0.1)
      - MILVUS_PORT (default: 19530)
      - MILVUS_URI (optional override)
    """
    use_lite = os.getenv("USE_MILVUS_LITE", "").lower() == "true"
    existing = connections.has_connection(alias)
    if existing:
        return

    if use_lite:
        # Milvus Lite uses a local file-based URI
        uri = os.getenv("MILVUS_URI", "milvus_lite.db")
        connections.connect(alias=alias, uri=uri)
    else:
        host = os.getenv("MILVUS_HOST", "127.0.0.1")
        port = os.getenv("MILVUS_PORT", "19530")
        uri = os.getenv("MILVUS_URI")
        if uri:
            connections.connect(alias=alias, uri=uri)
        else:
            connections.connect(alias=alias, host=host, port=port)


def ensure_connection(alias: str = _DEFAULT_ALIAS) -> None:
    if not connections.has_connection(alias):
        connect_milvus(alias)


def _build_pdf_chunks_collection_schema() -> CollectionSchema:
    s = PDF_CHUNKS_SCHEMA
    fields = [
        FieldSchema(
            name=s.id_field,
            dtype=DataType.INT64,
            is_primary=True,
            auto_id=True,
        ),
        FieldSchema(
            name=s.file_id_field,
            dtype=DataType.VARCHAR,
            max_length=255,
        ),
        FieldSchema(
            name=s.chunk_text_field,
            dtype=DataType.VARCHAR,
            max_length=10000,
        ),
        FieldSchema(
            name=s.embedding_field,
            dtype=DataType.FLOAT_VECTOR,
            dim=s.embedding_dim,
        ),
    ]
    return CollectionSchema(fields=fields, description="PDF chunks for RAG")


def get_or_create_collection(alias: str = _DEFAULT_ALIAS) -> Collection:
    """
    Get or create the `pdf_chunks` collection with the expected schema and HNSW index.
    """
    ensure_connection(alias)
    s = PDF_CHUNKS_SCHEMA

    if not utility.has_collection(s.collection_name, using=alias):
        schema = _build_pdf_chunks_collection_schema()
        collection = Collection(
            name=s.collection_name,
            schema=schema,
            using=alias,
        )
    else:
        collection = Collection(name=s.collection_name, using=alias)

    # Create HNSW index on embedding if it doesn't exist
    index_params = {
        "metric_type": "L2",
        "index_type": "HNSW",
        "params": {"M": 16, "efConstruction": 200},
    }

    existing_indexes = collection.indexes
    has_embedding_index = any(
        idx.field_name == s.embedding_field for idx in existing_indexes
    )
    if not has_embedding_index:
        collection.create_index(
            field_name=s.embedding_field,
            index_params=index_params,
        )

    collection.load()
    return collection


def insert_chunks(
    file_id: str,
    chunks: Sequence[str],
    embeddings: Sequence[Sequence[float]],
    alias: str = _DEFAULT_ALIAS,
) -> int:
    """
    Insert text chunks and their embeddings for a given file_id.

    Returns the number of inserted vectors.
    """
    if len(chunks) != len(embeddings):
        raise ValueError("chunks and embeddings must have the same length")

    s = PDF_CHUNKS_SCHEMA
    collection = get_or_create_collection(alias)

    file_ids = [file_id] * len(chunks)

    data = [
        file_ids,
        list(chunks),
        list(embeddings),
    ]

    # Order of fields must match schema definition (excluding auto_id primary key)
    mr = collection.insert(
        data,
        fields=[
            s.file_id_field,
            s.chunk_text_field,
            s.embedding_field,
        ],
    )
    return mr.insert_count


def search_similar(
    file_id: str,
    query_embedding: Sequence[float],
    top_k: int = 5,
    with_scores: bool = True,
    alias: str = _DEFAULT_ALIAS,
) -> List[Dict[str, Any]]:
    """
    Search for similar chunks within a specific file.

    Returns a list of dicts containing:
      - file_id
      - chunk_text
      - distance
    """
    s = PDF_CHUNKS_SCHEMA
    collection = get_or_create_collection(alias)

    search_params = {"metric_type": "L2", "params": {"ef": 128}}

    expr = f'{s.file_id_field} == "{file_id}"'

    results = collection.search(
        data=[list(query_embedding)],
        anns_field=s.embedding_field,
        param=search_params,
        limit=top_k,
        expr=expr,
        output_fields=[s.file_id_field, s.chunk_text_field],
    )

    hits = results[0] if results else []
    out: List[Dict[str, Any]] = []
    for hit in hits:
        row = {
            "file_id": hit.entity.get(s.file_id_field),
            "chunk_text": hit.entity.get(s.chunk_text_field),
        }
        if with_scores:
            row["distance"] = float(hit.distance)
        out.append(row)
    return out


def inspect_vectors(
    file_id: Optional[str] = None,
    limit: int = 20,
    full_content: bool = False,
    show_vectors: bool = False,
    alias: str = _DEFAULT_ALIAS,
) -> List[Dict[str, Any]]:
    """
    Inspect stored vectors and their associated text chunks.

    When `show_vectors` is True, embeddings are included in the response.
    """
    s = PDF_CHUNKS_SCHEMA
    collection = get_or_create_collection(alias)

    expr = None
    if file_id is not None:
        expr = f'{s.file_id_field} == "{file_id}"'

    fields = [s.file_id_field, s.chunk_text_field]
    if show_vectors:
        fields.append(s.embedding_field)

    # Milvus doesn't support an unconditional "scan" via search, so use query
    results = collection.query(
        expr=expr or "",
        output_fields=fields,
        limit=limit,
    )

    out: List[Dict[str, Any]] = []
    for row in results:
        item: Dict[str, Any] = {
            "file_id": row[s.file_id_field],
            "chunk_text": row[s.chunk_text_field]
            if full_content
            else row[s.chunk_text_field][:200],
        }
        if show_vectors:
            item["embedding"] = row[s.embedding_field]
        out.append(item)
    return out



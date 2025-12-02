from dataclasses import dataclass

COLLECTION_NAME = "pdf_chunks"


@dataclass(frozen=True)
class PdfChunksSchema:
    """
    Logical schema for the `pdf_chunks` Milvus collection.

    Fields:
      - id: INT64, primary key, auto_id
      - file_id: VARCHAR(255)
      - chunk_text: VARCHAR(10000)
      - embedding: FLOAT_VECTOR(1536)
    """

    collection_name: str = COLLECTION_NAME
    id_field: str = "id"
    file_id_field: str = "file_id"
    chunk_text_field: str = "chunk_text"
    embedding_field: str = "embedding"
    embedding_dim: int = 1536


PDF_CHUNKS_SCHEMA = PdfChunksSchema()



import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .auth import create_auth_session, ensure_default_admin, get_current_user, verify_password
from .database import (
    DB_PATH,
    create_conversation,
    get_conversation,
    get_conversation_messages,
    get_file_metadata,
    get_file_statistics,
    init_database,
    list_all_files,
    save_file_metadata,
    save_message,
)
from .milvus_client import connect_milvus, inspect_vectors
from .pdf_utils import chunk_text, extract_text_from_document
from .rag import generate_and_store_embeddings, retrieve_context, generate_answer


logger = logging.getLogger("app")


def create_app() -> FastAPI:
    app = FastAPI(title="Docling RAG Demo")

    # CORS
    allowed_origins = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
    origins = [o.strip() for o in allowed_origins.split(",") if o.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    async def on_startup() -> None:
        logging.basicConfig(
            level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
            format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        )

        logger.info("Initializing SQLite database at %s", DB_PATH)
        init_database()

        logger.info("Ensuring default admin user")
        ensure_default_admin()

        logger.info("Connecting to Milvus")
        connect_milvus()

    # ------------------
    # Auth endpoints
    # ------------------

    @app.post("/login")
    async def login(payload: Dict[str, str]) -> Dict[str, Any]:
        from .database import get_user_by_username  # local import to avoid cycles

        username = payload.get("username")
        password = payload.get("password")
        if not username or not password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="username and password are required",
            )

        user = get_user_by_username(username)
        if not user or not verify_password(password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        session = create_auth_session(user_id=user["user_id"])
        return {"token": session["token"], "user_id": user["user_id"]}

    @app.get("/me")
    async def me(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        return {
            "user_id": current_user["user_id"],
            "username": current_user["username"],
        }

    # ------------------
    # Upload endpoint
    # ------------------

    @app.post("/upload-pdf")
    async def upload_pdf(
        file: UploadFile = File(...),
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> Dict[str, Any]:
        """
        Upload a document, extract text, chunk, embed, store in Milvus + SQLite.
        """
        upload_dir = Path("uploads")
        upload_dir.mkdir(exist_ok=True)
        temp_path = upload_dir / file.filename

        with temp_path.open("wb") as f:
            content = await file.read()
            f.write(content)

        logger.info("Uploaded file saved to %s", temp_path)

        # Extract text
        text = extract_text_from_document(temp_path)
        if not text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No extractable text found in document",
            )

        # Chunk
        chunks = chunk_text(text, chunk_size=1000, overlap=200)
        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create chunks from document",
            )

        file_id = f"{current_user['user_id']}:{file.filename}:{len(chunks)}"

        # Embeddings + Milvus
        vectors_count = generate_and_store_embeddings(file_id=file_id, chunks=chunks)

        # SQLite metadata
        save_file_metadata(
            file_id=file_id,
            filename=file.filename,
            file_type=file.content_type or "application/octet-stream",
            file_size=len(content),
            chunks_count=len(chunks),
            vectors_count=vectors_count,
            status="ready",
            user_id=current_user["user_id"],
        )

        return {
            "file_id": file_id,
            "filename": file.filename,
            "file_type": file.content_type,
            "file_size": len(content),
            "chunks_count": len(chunks),
            "vectors_count": vectors_count,
            "status": "ready",
        }

    # ------------------
    # Query endpoint
    # ------------------

    @app.post("/query")
    async def query(
        payload: Dict[str, Any],
        show_similarity: bool = False,
        show_query_embedding: bool = False,
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> Dict[str, Any]:
        """
        Body:
          {
            "file_id": str,
            "query": str,
            "conversation_id": Optional[str],
            "message_history": Optional[List[{"role": "...", "content": "..."}]]
          }
        """
        file_id = payload.get("file_id")
        query_text = payload.get("query")
        conversation_id = payload.get("conversation_id")
        message_history = payload.get("message_history") or []

        if not file_id or not query_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="file_id and query are required",
            )

        # Ensure file belongs to this user
        meta = get_file_metadata(file_id=file_id, user_id=current_user["user_id"])
        if not meta:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found",
            )

        # Conversation handling
        if conversation_id:
            conv = get_conversation(conversation_id, user_id=current_user["user_id"])
            if not conv:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found",
                )
        else:
            conversation_id = create_conversation(
                file_id=file_id,
                user_id=current_user["user_id"],
            )

        # Retrieve context
        ctx = retrieve_context(
            file_id=file_id,
            query=query_text,
            top_k=5,
            return_similarities=show_similarity,
        )

        answer = generate_answer(
            query=query_text,
            context_chunks=ctx["chunks"],
            message_history=message_history,
        )

        # Persist messages
        save_message(conversation_id, role="user", content=query_text)
        save_message(conversation_id, role="assistant", content=answer)

        response: Dict[str, Any] = {
            "answer": answer,
            "conversation_id": conversation_id,
            "file_id": file_id,
            "query": query_text,
        }
        if show_similarity:
            response["similarity_scores"] = ctx.get("similarities", [])
        if show_query_embedding:
            response["query_embedding"] = ctx.get("query_embedding")
        return response

    # ------------------
    # Metadata endpoints
    # ------------------

    @app.get("/files")
    async def list_files(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        files = list_all_files(user_id=current_user["user_id"])
        stats = get_file_statistics(user_id=current_user["user_id"])
        return {"files": files, "stats": stats}

    @app.get("/files/{file_id}")
    async def get_file(file_id: str, current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        meta = get_file_metadata(file_id=file_id, user_id=current_user["user_id"])
        if not meta:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="File not found",
            )
        return meta

    # ------------------
    # Conversations
    # ------------------

    @app.get("/conversations")
    async def list_conversations_endpoint(
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> List[Dict[str, Any]]:
        from .database import list_conversations

        return list_conversations(user_id=current_user["user_id"])

    @app.get("/conversations/{conversation_id}")
    async def get_conversation_endpoint(
        conversation_id: str,
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> Dict[str, Any]:
        conv = get_conversation(conversation_id, user_id=current_user["user_id"])
        if not conv:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
        messages = get_conversation_messages(conversation_id)
        return {"conversation": conv, "messages": messages}

    # ------------------
    # Vector inspection
    # ------------------

    @app.get("/inspect-vectors")
    async def inspect_vectors_endpoint(
        file_id: Optional[str] = None,
        limit: int = 20,
        full_content: bool = False,
        show_vectors: bool = False,
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> Dict[str, Any]:
        # If file_id is provided, ensure user owns it
        if file_id:
            meta = get_file_metadata(file_id=file_id, user_id=current_user["user_id"])
            if not meta:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="File not found",
                )

        items = inspect_vectors(
            file_id=file_id,
            limit=limit,
            full_content=full_content,
            show_vectors=show_vectors,
        )
        return {"items": items}

    # ------------------
    # Static frontend (placeholder)
    # ------------------

    frontend_build_dir = Path(__file__).resolve().parents[1] / "frontend" / "build"
    if frontend_build_dir.exists():
        app.mount(
            "/",
            StaticFiles(directory=str(frontend_build_dir), html=True),
            name="frontend",
        )

    return app


app = create_app()



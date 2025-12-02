## Goal

Use this document as the single source of truth for structure, stack, and behaviors.

---

## Tech Stack

- **Backend**: FastAPI + Uvicorn
- **Vector DB**: Milvus Standalone (via Docker Compose) or Milvus Lite (embedded)
- **RAG Logic**: OpenAI `text-embedding-3-small` for embeddings, `gpt-3.5-turbo` (or newer) for answers
- **Document Parsing**: Docling (multi-format: PDF, DOCX, PPTX, XLSX, HTML/MD/CSV, images (JPG, JPEG,PNG))
- **Metadata DB**: SQLite (`files.db`)
- **Frontend**: REACTJS UI served by FastAPI

---

## Project Structure

- `app/`
  - `main.py` – FastAPI app, routes, startup logic, static UI mounting
  - `auth.py` – Simple authentication logic (token-based, login/logout endpoints)
  - `milvus_client.py` – Milvus connection, collection schema management, insert/search/inspect helpers
  - `models/`
    - `schema.py` – Milvus collection schema (`pdf_chunks` with `id`, `file_id`, `chunk_text`, `embedding`)
  - `pdf_utils.py` – Docling-based extraction + text chunking (chunk size ~1000 chars, 200 overlap)
  - `rag.py` – Embedding generation, query embedding, cosine similarity, context retrieval, answer generation with conversation history support
  - `database.py` – SQLite helpers (`files` table, CRUD + stats; `users` and `sessions` tables for auth)
- `frontend/` – ReactJS application
  - `package.json` – React dependencies and build scripts
  - `src/` – React source code
    - `App.jsx` – Main application component with routing
    - `components/` – React components (Login, ChatInterface, FileUpload, FileList, etc.)
    - `services/` – API service functions
  - `build/` – Built React app (served by FastAPI)
- `docker-compose.yml` – Milvus Standalone + etcd + MinIO + Attu
- `requirements.txt` – All pinned Python deps
- `README.md` – Setup, run, and troubleshooting guide
- `reset_milvus.py` – Utility to drop/recreate the Milvus collection

---

## Core Behaviors to Preserve

- **Authentication**:
  - Simple token-based authentication (no OAuth, no complex JWT).
  - `POST /login` – Accepts `{ username, password }`, returns `{ token, user_id }`.
  - `POST /logout` – Invalidates token (optional, can be handled client-side).
  - `GET /me` – Returns current user info if authenticated.
  - All protected endpoints require `Authorization: Bearer <token>` header.
  - Tokens stored in SQLite `sessions` table with expiration (e.g., 24 hours).
  - Users stored in SQLite `users` table (`user_id`, `username`, `password_hash`).
  - For simplicity: single default admin user can be created via migration script.
  - Password hashing using `bcrypt` or `passlib`.

- **Upload endpoint** (`POST /upload-pdf`):
  - Accepts a single file (PDF, DOCX, PPTX, XLSX, HTML/MD/CSV, images).
  - Saves to a temp path.
  - Extracts text via Docling (PDF fallback to `pypdf`).
  - Chunks text (`chunk_size ≈ 1000`, `overlap ≈ 200`, try to split on sentence boundaries).
  - Calls OpenAI embeddings for all chunks (`text-embedding-3-small`).
  - Inserts into Milvus (`pdf_chunks`): `file_id`, `chunk_text`, `embedding`.
  - Writes file metadata into SQLite (`files` table).
  - Returns JSON including `file_id`, chunk/vector counts, file info, timestamp.

- **Query endpoint** (`POST /query`):
  - Body: `{ file_id, query, conversation_id, message_history }`, query params: `show_similarity`, `show_query_embedding`.
  - `conversation_id`: Optional UUID to track conversation sessions (create new if not provided).
  - `message_history`: Optional array of previous messages `[{ role: 'user'|'assistant', content: string }]` to maintain context.
  - Generates query embedding (optionally exposed in response).
  - Uses Milvus vector search filtered by `file_id` to get top-k chunks.
  - Optionally returns cosine similarity stats per chunk.
  - Calls OpenAI chat completion with retrieved context + conversation history to produce answer.
  - Returns: `{ answer, conversation_id, message_id, file_id, query, similarity_scores?, query_embedding? }`.
  - Stores conversation messages in SQLite `conversations` table (`conversation_id`, `message_id`, `file_id`, `user_id`, `role`, `content`, `created_at`).

- **Metadata endpoints**:
  - `GET /files` – list latest files + aggregate stats (filtered by authenticated user).
  - `GET /files/{file_id}` – single file metadata.
  - `GET /conversations` – list user's conversation sessions.
  - `GET /conversations/{conversation_id}` – get conversation history with messages.

- **Vector inspection**:
  - `GET /inspect-vectors` with query params `file_id`, `limit`, `full_content`, `show_vectors`.
  - When `show_vectors=true`, use Milvus `search` with a dummy zero vector to fetch embeddings (1536 floats) plus chunk text.

- **Frontend UI behaviors** (ReactJS application):
  - **Login Page**: Simple form with username/password, stores token in localStorage, redirects to main app.
  - **Main Application** (after authentication):
    - **Sidebar/Navigation**:
      - Files list (loads `/files`, shows stats, click to select file for conversation).
      - File upload section (shows upload result + file_id, refresh list).
      - User profile/logout.
    - **Chat Interface** (main content area):
      - File selection: Shows currently selected file (or upload new one).
      - Conversation view: Scrollable message history with user messages and assistant responses.
      - Message input: Text input with send button, supports multi-line.
      - Options/Controls:
        - Checkbox: Show cosine similarity scores (displays below each assistant message).
        - Checkbox: Show query embedding vector (debug mode).
      - New conversation button: Start a fresh conversation with selected file.
      - Conversation history dropdown: Switch between previous conversations for the same file.
    - **Inspector Panel** (optional, collapsible):
      - Inputs: `file_id` (optional), `limit`, `full_content`, `show_vectors`.
      - Displays each chunk, its metadata, and (optionally) the full 1536-dim vector.
  - **State Management**:
    - Maintains `conversation_id` and `message_history` in React state.
    - Sends conversation history with each query to maintain context.
    - Automatically appends user query and assistant response to local message history.
    - Persists conversation state (localStorage or sessionStorage).

---

## Milvus & Storage Requirements

- Milvus collection: `pdf_chunks`
  - `id`: INT64, primary key, auto_id
  - `file_id`: VARCHAR(255)
  - `chunk_text`: VARCHAR(10000)
  - `embedding`: FLOAT_VECTOR(1536)
- Index: HNSW on `embedding` (`metric_type=L2`, `M=16`, `efConstruction=200`), and `collection.load()` on startup.
- Milvus runs either:
  - **Standalone** via `docker-compose up -d` (etcd + MinIO + Attu)
  - Or **Lite** via `milvus` Python package (controlled by `USE_MILVUS_LITE` env).
- SQLite DB:
  - File: `files.db` in project root.
  - `files` table columns: `file_id`, `filename`, `file_type`, `file_size`, `chunks_count`, `vectors_count`, `status`, `uploaded_at`, `user_id`.
  - `users` table columns: `user_id`, `username`, `password_hash`, `created_at`.
  - `sessions` table columns: `session_id`, `user_id`, `token`, `expires_at`, `created_at`.
  - `conversations` table columns: `conversation_id`, `file_id`, `user_id`, `created_at`, `updated_at`.
  - `messages` table columns: `message_id`, `conversation_id`, `role`, `content`, `created_at`.

---

## Step-by-Step Rebuild Plan

1. **Create new repo + environment**
   - Initialize a new Python project.
   - Create and activate a virtualenv.
   - Add a `requirements.txt` mirroring the current project's pinned versions (FastAPI, Uvicorn, pymilvus, milvus, openai, docling, pypdf, numpy, python-multipart, sqlite3 stdlib, passlib[bcrypt] or bcrypt, python-jose[cryptography] for token handling, etc.).

2. **Implement schema and Milvus client**
   - Recreate `app/models/schema.py` with the `pdf_chunks` schema.
   - Recreate `app/milvus_client.py`:
     - `connect_milvus`, `ensure_connection`, `get_or_create_collection`, `insert_chunks`, `search_similar`, `inspect_vectors`.
     - Make sure insert accepts lists: `[file_ids, chunks, embeddings]`.

3. **Implement document extraction and chunking**
   - Recreate `app/pdf_utils.py`:
     - `extract_text_from_document` using Docling + OCR for images.
     - Fallback `extract_text_from_pdf_fallback` with `pypdf`.
     - `chunk_text(text, chunk_size=1000, overlap=200)` with sentence-aware splitting and logging.

4. **Implement RAG logic**
   - Recreate `app/rag.py`:
     - `generate_embeddings(texts)`.
     - `query_embedding(query)`.
     - `calculate_cosine_similarity(vec1, vec2)`.
     - `retrieve_context(file_id, query, top_k, return_similarities, query_embedding_override)` using Milvus search.
     - `generate_answer(query, context_chunks, message_history=[])` using OpenAI chat completions with conversation history support.
       - Builds system prompt with context chunks.
       - Includes previous messages from `message_history` array.
       - Returns assistant response.

5. **Implement SQLite layer**
   - Recreate `app/database.py`:
     - `DB_PATH` pointing to `files.db` in project root.
     - `init_database()` that creates all tables if not exists:
       - `files` table: `file_id`, `filename`, `file_type`, `file_size`, `chunks_count`, `vectors_count`, `status`, `uploaded_at`, `user_id`.
       - `users` table: `user_id`, `username`, `password_hash`, `created_at`.
       - `sessions` table: `session_id`, `user_id`, `token`, `expires_at`, `created_at`.
       - `conversations` table: `conversation_id`, `file_id`, `user_id`, `created_at`, `updated_at`.
       - `messages` table: `message_id`, `conversation_id`, `role`, `content`, `created_at`.
     - Functions: `save_file_metadata`, `get_file_metadata`, `list_all_files` (filtered by user_id), `delete_file_metadata`, `get_file_statistics`.
     - Auth functions: `create_user`, `verify_user`, `create_session`, `validate_session`, `get_user_by_token`.
     - Conversation functions: `create_conversation`, `get_conversation`, `list_conversations`, `save_message`, `get_conversation_messages`.

6. **Implement Authentication**
   - Recreate `app/auth.py`:
     - `hash_password(password)`, `verify_password(password, hash)`.
     - `generate_token()` - simple UUID or random string.
     - `verify_token(token)` - check in sessions table, return user_id if valid.
     - `get_current_user(token)` - dependency for FastAPI routes.
     - Create default admin user script (optional, for initial setup).

7. **Implement FastAPI app**
   - Recreate `app/main.py`:
     - Initialize app, load `.env`, CORS, static mounting for React build.
     - `startup` event: init DB (creates all tables including auth tables), connect to Milvus, ensure collection.
     - Endpoints:
       - `POST /login` - authenticate user, return token.
       - `POST /logout` - invalidate session (optional).
       - `GET /me` - get current user info (protected).
       - `POST /upload-pdf` (protected, associates file with user_id).
       - `POST /query` (protected) with `show_similarity`, `show_query_embedding`, handles conversation_id and message_history.
       - `GET /files` (protected, filtered by user_id), `GET /files/{file_id}` (protected).
       - `GET /conversations` (protected, list user's conversations).
       - `GET /conversations/{conversation_id}` (protected, get conversation with messages).
       - `GET /inspect-vectors` (protected).
       - Optionally `/query-milvus` for direct Milvus expressions (protected).
       - Root `/` and all unmatched routes return React app's `index.html` for client-side routing.

8. **Build ReactJS Frontend**
   - Create `frontend/` directory with React app structure:
     - Initialize with `create-react-app` or `vite` (prefer Vite for faster builds).
     - Install dependencies: `axios` or `fetch` for API calls, routing library if needed.
   - Component structure:
     - `Login.jsx` - Login form component.
     - `App.jsx` - Main app wrapper with routing/auth checks.
     - `ChatInterface.jsx` - Main chat UI with message history, input, file selection.
     - `FileList.jsx` - Component to list and select files.
     - `FileUpload.jsx` - File upload component with progress.
     - `MessageBubble.jsx` - Individual message display component.
     - `VectorInspector.jsx` - Optional inspector panel.
     - `services/api.js` - Centralized API service with token management.
   - Features:
     - Token stored in `localStorage` after login.
     - All API calls include `Authorization: Bearer <token>` header.
     - Conversation state management (React hooks: useState, useEffect).
     - Real-time message display in chat interface.
     - Auto-scroll to latest message.
     - Loading states and error handling.
   - Build process:
     - Production build: `npm run build` or `yarn build`.
     - Build output in `frontend/build/` directory.
     - FastAPI serves static files from `frontend/build/` as `/static/`.

9. **Milvus Docker & Attu**
   - Recreate `docker-compose.yml`:
     - Services: `etcd`, `minio`, `standalone`, `attu`.
     - Expose Milvus on `19530`, Attu on `3000`.
   - Ensure volumes are mounted under a predictable `volumes/` directory.

10. **Documentation**
   - Rebuild `README.md`:
     - Setup: install Python deps, set `OPENAI_API_KEY`, install Node.js for frontend, build React app, start Milvus, run FastAPI.
     - Usage: login → upload → select file → chat conversation → inspect → Attu.
     - Troubleshooting: Milvus connection, marshmallow/environs conflicts, OpenAI errors, port collisions, React build issues, authentication token issues.

11. **Verification Checklist**
   - Authentication:
     - Login with credentials → receive token.
     - Access protected endpoints with token → success.
     - Access protected endpoints without token → 401 error.
   - Upload multiple formats (PDF, DOCX, image) and confirm:
     - Entries in SQLite (`files.db` with user_id).
     - Vectors + text in Milvus (`pdf_chunks`), visible in Attu.
   - Conversation flow:
     - Select file → start conversation → send query → receive answer.
     - Send follow-up query in same conversation → assistant maintains context.
     - Start new conversation → context resets.
     - Check conversation history persisted in SQLite.
   - Run a query with:
     - Similarity scores enabled → see per-chunk cosine similarity in chat.
     - Query embedding enabled → see full 1536-dim query vector.
   - Inspect vectors via `/inspect-vectors` and the UI.

---

## Non-Functional Requirements

- Log clearly every major step (login, upload, extract, chunk, embed, insert, query, answer, conversation creation).
- Validate inputs: non-empty `file_id`, `query`, matching chunk/embedding lengths, embedding dim = 1536, valid token.
- Authentication: All protected endpoints validate token, return 401 if invalid or expired.
- Conversation management: Maintain conversation context, limit message history length to avoid token limits (e.g., last 10 messages).
- Use robust Milvus expressions (`file_id == '...'`, escape quotes).
- Prefer clear, educational error messages (especially for Milvus and OpenAI issues, authentication failures).
- Frontend: Handle token expiration gracefully (redirect to login), show loading states, handle network errors.


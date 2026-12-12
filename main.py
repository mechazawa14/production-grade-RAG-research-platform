import os
from datetime import datetime, timedelta, timezone
import time
from rag import (
    build_sources,
    generate_answer,
    ingest_document,
    retrieve_chunks
)
import jwt
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from pwdlib import PasswordHash
from sqlalchemy import select

from database import SessionLocal
from models import Document, User, Workspace, ResearchNote
from typing import Literal
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from pathlib import Path
import shutil
import uuid


from redis_service import (
    redis_health_check,
    build_cache_key,
    get_cached_response,
    set_cached_response,
    invalidate_workspace_cache,
    check_rate_limit
)


from research import (
    summarize_document,
    compare_documents,
    generate_research_report,
    generate_visualization
)


from kafka_service import (
    publish_ingestion_event,
    kafka_health_check,
    KafkaPublishError
)



from rag import delete_document_chunks
from fastapi.middleware.cors import CORSMiddleware


# ---------- Environment ----------

load_dotenv()

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

if JWT_SECRET_KEY is None:
    raise RuntimeError("JWT_SECRET_KEY is not set")


UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_CONTENT_TYPES = {
    "application/pdf"
    # "text/plain"
}


# ---------- Application ----------

app = FastAPI()


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)

password_hash = PasswordHash.recommended()


# ---------- Pydantic Schemas ----------

class UserCreate(BaseModel):
    email: str
    password: str


class UserLogin(BaseModel):
    email: str
    password: str


class WorkspaceCreate(BaseModel):
    name: str


class WorkspaceUpdate(BaseModel):
    name: str



class QueryRequest(BaseModel):
    question: str = Field(min_length=1)

    top_k: int = Field(
        default=5,
        ge=1,
        le=20
    )

    document_ids: list[int] | None = Field(
        default=None,
        min_length=1
    )

    max_distance: float | None = Field(
        default=None,
        ge=0.0,
        le=2.0
    )


class SummaryRequest(BaseModel):
    document_id: int = Field(gt=0)


class ComparisonRequest(BaseModel):

    document_ids: list[int] = Field(
        min_length=2,
        max_length=5
    )

    focus: str | None = Field(
        default=None,
        max_length=1000
    )


class NoteSource(BaseModel):
    document_id: int = Field(gt=0)
    filename: str = Field(max_length=255)
    page: int = Field(gt=0)
    source_number: int | None = Field(default=None, gt=0)
    chunk_id: str | None = None


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)

    content: str = Field(
        min_length=1,
        max_length=200_000
    )

    note_type: Literal[
        "manual",
        "answer",
        "summary",
        "comparison",
        "report"
    ] = "manual"

    sources: list[NoteSource] = Field(
        default_factory=list,
        max_length=500
    )


class NoteUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=255
    )

    content: str | None = Field(
        default=None,
        min_length=1,
        max_length=200_000
    )



class ReportRequest(BaseModel):

    document_ids: list[int] = Field(
        min_length=1,
        max_length=5
    )

    objective: str = Field(
        min_length=1,
        max_length=2000
    )



class VisualizationRequest(BaseModel):

    document_ids: list[int] = Field(
        min_length=1,
        max_length=5
    )

    objective: str = Field(
        min_length=1,
        max_length=2000
    )

    chart_type: Literal[
        "auto",
        "bar",
        "line",
        "pie"
    ] = "auto"


# ---------- Authentication Helpers ----------

def create_access_token(user_id: int):
    expiration = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "exp": expiration
    }

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


security = HTTPBearer()
def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = payload.get("sub")

        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid authentication token"
            )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token"
        )

    db = SessionLocal()

    try:
        user = db.get(User, int(user_id))

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="User no longer exists"
            )

        return user

    finally:
        db.close()



# ---------- Redis Integration Helpers ----------

def enforce_rate_limit(user_id: int):

    result = check_rate_limit(user_id)

    if result.get("unavailable"):
        raise HTTPException(
            status_code=503,
            detail="Rate limiting service temporarily unavailable",
            headers={"Retry-After": "5"}
        )

    if not result["allowed"]:
        raise HTTPException(
            status_code=429,
            detail="Too many AI requests. Please try again later.",
            headers={
                "Retry-After": str(result["retry_after"])
            }
        )


def prepare_cached_request(
    user_id: int,
    workspace_id: int,
    operation: str,
    payload: dict
):

    enforce_rate_limit(user_id)

    cache_key = build_cache_key(
        user_id=user_id,
        workspace_id=workspace_id,
        operation=operation,
        payload=payload
    )

    cached = get_cached_response(cache_key)

    if cached is not None:
        print(f"Cache HIT: {operation}")
    else:
        print(f"Cache MISS: {operation}")

    return cache_key, cached


def cache_and_return(cache_key, response):

    set_cached_response(cache_key, response)

    return response



# ---------- Root ----------

@app.get("/")
def root():
    return {"message": "RAG Research Platform API"}


# ---------- Authentication ----------

@app.post("/register")
def register_user(user_data: UserCreate):
    db = SessionLocal()

    try:
        statement = select(User).where(
            User.email == user_data.email
        )

        existing_user = db.scalar(statement)

        if existing_user is not None:
            raise HTTPException(
                status_code=409,
                detail="Email already registered"
            )

        hashed_password = password_hash.hash(
            user_data.password
        )

        new_user = User(
            email=user_data.email,
            hashed_password=hashed_password
        )

        db.add(new_user)
        db.commit()
        db.refresh(new_user)

        return {
            "id": new_user.id,
            "email": new_user.email
        }

    finally:
        db.close()


@app.post("/login")
def login(user_data: UserLogin):
    db = SessionLocal()

    try:
        statement = select(User).where(
            User.email == user_data.email
        )

        user = db.scalar(statement)

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        password_is_correct = password_hash.verify(
            user_data.password,
            user.hashed_password
        )

        if not password_is_correct:
            raise HTTPException(
                status_code=401,
                detail="Invalid email or password"
            )

        access_token = create_access_token(user.id)

        return {
            "access_token": access_token,
            "token_type": "bearer"
        }

    finally:
        db.close()


# ---------- Workspace CRUD ----------

@app.post("/workspaces")
def create_workspace(
    workspace: WorkspaceCreate,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        new_workspace = Workspace(
            name=workspace.name,
            owner_id=current_user.id
)

        db.add(new_workspace)
        db.commit()
        db.refresh(new_workspace)

        return {
            "id": new_workspace.id,
            "name": new_workspace.name
        }

    finally:
        db.close()





@app.get("/workspaces")
def list_workspaces(
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        workspaces = db.scalars(
            select(Workspace)
            .where(Workspace.owner_id == current_user.id)
            .order_by(Workspace.id.desc())
        ).all()

        return {
            "total_workspaces": len(workspaces),
            "workspaces": [
                {
                    "id": workspace.id,
                    "name": workspace.name,
                    "owner_id": workspace.owner_id
                }
                for workspace in workspaces
            ]
        }

    finally:
        db.close()





@app.get("/workspaces/{workspace_id}")
def get_workspace(
    workspace_id: int,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        statement = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == current_user.id
        )

        workspace = db.scalar(statement)

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        return {
            "id": workspace.id,
            "name": workspace.name,
            "owner_id": workspace.owner_id
        }

    finally:
        db.close()


@app.put("/workspaces/{workspace_id}")
def update_workspace(
    workspace_id: int,
    workspace_update: WorkspaceUpdate,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        statement = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == current_user.id
        )

        workspace = db.scalar(statement)

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        workspace.name = workspace_update.name

        db.commit()
        db.refresh(workspace)

        return {
            "id": workspace.id,
            "name": workspace.name,
            "owner_id": workspace.owner_id
        }

    finally:
        db.close()




@app.delete("/workspaces/{workspace_id}")
def delete_workspace(
    workspace_id: int,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        # 1. Verify ownership and lock workspace

        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.owner_id == current_user.id
            ).with_for_update()
        )

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        # 2. Retrieve workspace documents

        documents = db.scalars(
            select(Document).where(
                Document.workspace_id == workspace_id
            ).with_for_update()
        ).all()

        # 3. Prevent deletion during active ingestion

        if any(
            document.status not in ("ready", "failed")
            for document in documents
        ):
            raise HTTPException(
                status_code=409,
                detail="Workspace contains unfinished documents"
            )

        deleted_count = len(documents)

        # 4. Clean up every document

        for document in documents:

            delete_document_chunks(
                document_id=document.id,
                workspace_id=workspace_id
            )

            Path(document.file_path).unlink(
                missing_ok=True
            )

            db.delete(document)

        db.flush()

        # 5. Delete workspace and associated notes

        db.delete(workspace)
        db.commit()

        # 6. Invalidate cached responses

        invalidate_workspace_cache(workspace_id)

        return {
            "message": "Workspace deleted successfully",
            "id": workspace_id,
            "documents_deleted": deleted_count
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Workspace deletion failed"
        ) from exc

    finally:
        db.close()






@app.post(
    "/workspaces/{workspace_id}/documents",
    status_code=202
)
def upload_document(
    workspace_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        # 1. Verify workspace ownership
        statement = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == current_user.id
        ).with_for_update()

        workspace = db.scalar(statement)

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        # 2. Validate file type
        if file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail="Only PDF files are supported"
            )

        # 3. Create workspace-specific directory
        workspace_directory = UPLOAD_DIR / str(workspace_id)
        workspace_directory.mkdir(
            parents=True,
            exist_ok=True
        )

        # 4. Generate safe unique stored filename
        original_filename = file.filename or "document"

        extension = Path(original_filename).suffix

        stored_filename = f"{uuid.uuid4()}{extension}"

        file_path = workspace_directory / stored_filename

        # 5. Save actual file
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(
                file.file,
                buffer
            )

        # 6. Store metadata in PostgreSQL
        document = Document(
            filename=original_filename,
            file_path=str(file_path),
            content_type=file.content_type,
            status="uploaded",
            workspace_id=workspace.id
        )

        document.status = "queued"

        db.add(document)
        db.commit()
        db.refresh(document)

        # Publish document ingestion event

        try:
            event = publish_ingestion_event(
                document_id=document.id,
                workspace_id=workspace_id
            )

        except KafkaPublishError as exc:

            raise HTTPException(
                status_code=503,
                detail={
                    "message": "Ingestion event delivery could not be confirmed",
                    "document_id": document.id
                }
            ) from exc

        return {
            "id": document.id,
            "filename": document.filename,
            "content_type": document.content_type,
            "status": "queued",
            "workspace_id": workspace_id,
            "uploaded_at": document.uploaded_at,
            "event_id": event["event_id"],
            "message": "Document accepted for background processing"
        }

    finally:
        db.close()




@app.get("/health/kafka")
def kafka_health():

    if not kafka_health_check():
        raise HTTPException(
            status_code=503,
            detail="Kafka unavailable"
        )

    return {
        "service": "kafka",
        "status": "healthy"
    }







@app.get("/workspaces/{workspace_id}/documents")
def list_workspace_documents(
    workspace_id: int,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        # Verify workspace ownership
        statement = select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == current_user.id
        )

        workspace = db.scalar(statement)

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        # Retrieve documents belonging to workspace
        statement = select(Document).where(
            Document.workspace_id == workspace.id
        ).order_by(Document.id)

        documents = db.scalars(statement).all()

        return {
            "workspace_id": workspace.id,
            "total_documents": len(documents),
            "documents": [
                {
                    "document_id": doc.id,
                    "filename": doc.filename,
                    "status": doc.status,
                    "uploaded_at": doc.uploaded_at
                }
                for doc in documents
            ]
        }

    finally:
        db.close()




@app.delete("/workspaces/{workspace_id}/documents/{document_id}")
def delete_document(
    workspace_id: int,
    document_id: int,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        # 1. Verify workspace ownership

        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.owner_id == current_user.id
            ).with_for_update()
        )

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        # 2. Verify document belongs to workspace

        document = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.workspace_id == workspace_id
            ).with_for_update()
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        # 3. Prevent deletion during ingestion

        if document.status not in ("ready", "failed"):
            raise HTTPException(
                status_code=409,
                detail="Document is not ready for deletion"
            )

        filename = document.filename
        file_path = Path(document.file_path)

        # 4. Remove vector embeddings

        delete_document_chunks(
            document_id=document_id,
            workspace_id=workspace_id
        )

        # 5. Remove stored PDF

        file_path.unlink(missing_ok=True)

        # 6. Remove PostgreSQL metadata

        db.delete(document)
        db.commit()

        # 7. Invalidate cached research responses

        invalidate_workspace_cache(workspace_id)

        return {
            "message": "Document deleted successfully",
            "document_id": document_id,
            "workspace_id": workspace_id,
            "filename": filename
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Document deletion failed"
        ) from exc

    finally:
        db.close()






@app.post("/workspaces/{workspace_id}/query")
def query_workspace(
    workspace_id: int,
    query: QueryRequest,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        # 1. Verify workspace ownership

        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.owner_id == current_user.id
            )
        )

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        # 2. Retrieve ready documents

        document_statement = select(Document.id).where(
            Document.workspace_id == workspace.id,
            Document.status == "ready"
        )

        available_ids = set(
            db.scalars(document_statement).all()
        )

        # 3. Validate document selection

        if query.document_ids is not None:

            requested_ids = set(query.document_ids)

            if not requested_ids.issubset(available_ids):
                raise HTTPException(
                    status_code=404,
                    detail="One or more documents are unavailable"
                )

            selected_ids = sorted(requested_ids)

        else:
            selected_ids = sorted(available_ids)

        # 4. Rate limiting and cache lookup

        payload = query.model_dump(mode="json")
        payload["document_ids"] = selected_ids

        cache_key, cached = prepare_cached_request(
            user_id=current_user.id,
            workspace_id=workspace.id,
            operation="query",
            payload=payload
        )

        if cached is not None:
            return cached

        # 5. Advanced retrieval

        retrieval_start = time.perf_counter()

        chunks = retrieve_chunks(
            question=query.question,
            workspace_id=workspace.id,
            top_k=query.top_k,
            document_ids=selected_ids,
            max_distance=query.max_distance
        )

        print(
            f"Retrieval time: "
            f"{time.perf_counter() - retrieval_start:.3f}s"
        )

        print(f"Retrieved chunks: {len(chunks)}")

        # 6. Generate answer

        generation_start = time.perf_counter()

        answer = generate_answer(
            question=query.question,
            retrieved_chunks=chunks
        )

        print(
            f"Generation time: "
            f"{time.perf_counter() - generation_start:.3f}s"
        )

        # 7. Construct citations

        sources = build_sources(chunks)

        response = {
            "question": query.question,
            "answer": answer,
            "sources": sources
        }

        # 8. Cache and return

        return cache_and_return(cache_key, response)

    finally:
        db.close()




# ---------- Research Tools ----------


@app.post("/workspaces/{workspace_id}/summarize")
def summarize_workspace_document(
    workspace_id: int,
    request: SummaryRequest,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.owner_id == current_user.id
            )
        )

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        document = db.scalar(
            select(Document).where(
                Document.id == request.document_id,
                Document.workspace_id == workspace.id,
                Document.status == "ready"
            )
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document unavailable"
            )

        # Redis integration

        cache_key, cached = prepare_cached_request(
            user_id=current_user.id,
            workspace_id=workspace.id,
            operation="summarize",
            payload=request.model_dump(mode="json")
        )

        if cached is not None:
            return cached

        start_time = time.perf_counter()

        result = summarize_document(
            workspace_id=workspace.id,
            document_id=document.id
        )

        print(
            f"Summarization time: "
            f"{time.perf_counter() - start_time:.3f}s"
        )

        response = {
            "workspace_id": workspace.id,
            "document_id": document.id,
            "filename": document.filename,
            **result
        }

        return cache_and_return(cache_key, response)

    finally:
        db.close()








@app.post("/workspaces/{workspace_id}/compare")
def compare_workspace_documents(
    workspace_id: int,
    request: ComparisonRequest,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == workspace_id,
                Workspace.owner_id == current_user.id
            )
        )

        if workspace is None:
            raise HTTPException(
                status_code=404,
                detail="Workspace not found"
            )

        selected_ids = list(
            dict.fromkeys(request.document_ids)
        )

        if len(selected_ids) < 2:
            raise HTTPException(
                status_code=422,
                detail="Select at least two distinct documents"
            )

        documents = db.scalars(
            select(Document).where(
                Document.workspace_id == workspace.id,
                Document.id.in_(selected_ids),
                Document.status == "ready"
            )
        ).all()

        available_ids = {
            document.id for document in documents
        }

        if set(selected_ids) != available_ids:
            raise HTTPException(
                status_code=404,
                detail="One or more documents are unavailable"
            )

        # Redis integration

        payload = request.model_dump(mode="json")
        payload["document_ids"] = selected_ids

        cache_key, cached = prepare_cached_request(
            user_id=current_user.id,
            workspace_id=workspace.id,
            operation="compare",
            payload=payload
        )

        if cached is not None:
            return cached

        start_time = time.perf_counter()

        result = compare_documents(
            workspace_id=workspace.id,
            document_ids=selected_ids,
            focus=request.focus
        )

        print(
            f"Comparison time: "
            f"{time.perf_counter() - start_time:.3f}s"
        )

        response = {
            "workspace_id": workspace.id,
            "document_ids": selected_ids,
            "focus": request.focus,
            **result
        }

        return cache_and_return(cache_key, response)

    finally:
        db.close()






# ---------- Research Notebook Helpers ----------

def require_owned_workspace(db, workspace_id, user_id):

    workspace = db.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_id == user_id
        )
    )

    if workspace is None:
        raise HTTPException(
            status_code=404,
            detail="Workspace not found"
        )

    return workspace


def require_workspace_note(db, workspace_id, note_id):

    note = db.scalar(
        select(ResearchNote).where(
            ResearchNote.id == note_id,
            ResearchNote.workspace_id == workspace_id
        )
    )

    if note is None:
        raise HTTPException(
            status_code=404,
            detail="Research note not found"
        )

    return note


def serialize_note(note):

    return {
        "id": note.id,
        "workspace_id": note.workspace_id,
        "title": note.title,
        "content": note.content,
        "note_type": note.note_type,
        "sources": note.sources,
        "created_at": note.created_at,
        "updated_at": note.updated_at
    }


def validate_note_sources(db, workspace_id, sources):

    if not sources:
        return []

    requested_ids = {
        source.document_id for source in sources
    }

    documents = db.scalars(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.id.in_(requested_ids),
            Document.status == "ready"
        )
    ).all()

    document_map = {
        document.id: document
        for document in documents
    }

    if requested_ids != set(document_map):
        raise HTTPException(
            status_code=404,
            detail="One or more source documents are unavailable"
        )

    validated_sources = []

    for source in sources:

        data = source.model_dump(exclude_none=True)

        data["filename"] = document_map[
            source.document_id
        ].filename

        validated_sources.append(data)

    return validated_sources





# ---------- Research Notebook CRUD ----------

@app.post("/workspaces/{workspace_id}/notes", status_code=201)
def create_research_note(
    workspace_id: int,
    request: NoteCreate,
    current_user: User = Depends(get_current_user)
):

    db = SessionLocal()

    try:

        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        sources = validate_note_sources(
            db, workspace_id, request.sources
        )

        note = ResearchNote(
            workspace_id=workspace_id,
            title=request.title,
            content=request.content,
            note_type=request.note_type,
            sources=sources
        )

        db.add(note)
        db.commit()
        db.refresh(note)

        return serialize_note(note)

    finally:
        db.close()





@app.get("/workspaces/{workspace_id}/notes")
def list_research_notes(
    workspace_id: int,
    current_user: User = Depends(get_current_user)
):

    db = SessionLocal()

    try:

        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        notes = db.scalars(
            select(ResearchNote).where(
                ResearchNote.workspace_id == workspace_id
            ).order_by(
                ResearchNote.updated_at.desc(),
                ResearchNote.id.desc()
            )
        ).all()

        return {
            "workspace_id": workspace_id,
            "total_notes": len(notes),
            "notes": [
                serialize_note(note)
                for note in notes
            ]
        }

    finally:
        db.close()





@app.get("/workspaces/{workspace_id}/notes/{note_id}")
def get_research_note(
    workspace_id: int,
    note_id: int,
    current_user: User = Depends(get_current_user)
):

    db = SessionLocal()

    try:

        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        note = require_workspace_note(
            db, workspace_id, note_id
        )

        return serialize_note(note)

    finally:
        db.close()



@app.patch("/workspaces/{workspace_id}/notes/{note_id}")
def update_research_note(
    workspace_id: int,
    note_id: int,
    request: NoteUpdate,
    current_user: User = Depends(get_current_user)
):

    db = SessionLocal()

    try:

        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        note = require_workspace_note(
            db, workspace_id, note_id
        )

        updates = request.model_dump(
            exclude_unset=True
        )

        if not updates or any(
            value is None for value in updates.values()
        ):
            raise HTTPException(
                status_code=422,
                detail="Provide non-null fields to update"
            )

        for field, value in updates.items():
            setattr(note, field, value)

        db.commit()
        db.refresh(note)

        return serialize_note(note)

    finally:
        db.close()




@app.delete("/workspaces/{workspace_id}/notes/{note_id}")
def delete_research_note(
    workspace_id: int,
    note_id: int,
    current_user: User = Depends(get_current_user)
):

    db = SessionLocal()

    try:

        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        note = require_workspace_note(
            db, workspace_id, note_id
        )

        db.delete(note)
        db.commit()

        return {
            "message": "Research note deleted",
            "note_id": note_id
        }

    finally:
        db.close()





# ---------- Research Report Endpoint ----------


@app.post("/workspaces/{workspace_id}/report")
def generate_workspace_report(
    workspace_id: int,
    request: ReportRequest,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        document_ids = list(
            dict.fromkeys(request.document_ids)
        )

        documents = db.scalars(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.id.in_(document_ids),
                Document.status == "ready"
            )
        ).all()

        available_ids = {
            document.id for document in documents
        }

        if available_ids != set(document_ids):
            raise HTTPException(
                status_code=404,
                detail="One or more documents are unavailable"
            )

        # Redis integration

        payload = request.model_dump(mode="json")
        payload["document_ids"] = document_ids

        cache_key, cached = prepare_cached_request(
            user_id=current_user.id,
            workspace_id=workspace_id,
            operation="report",
            payload=payload
        )

        if cached is not None:
            return cached

        start_time = time.perf_counter()

        result = generate_research_report(
            workspace_id=workspace_id,
            document_ids=document_ids,
            objective=request.objective
        )

        elapsed_time = time.perf_counter() - start_time

        print(
            f"Report generation time: "
            f"{elapsed_time:.3f}s"
        )

        response = {
            "workspace_id": workspace_id,
            "document_ids": document_ids,
            "objective": request.objective,
            **result
        }

        return cache_and_return(cache_key, response)

    finally:
        db.close()





# ---------- Data Visualization Endpoint ----------


@app.post("/workspaces/{workspace_id}/visualize")
def visualize_workspace_data(
    workspace_id: int,
    request: VisualizationRequest,
    current_user: User = Depends(get_current_user)
):
    db = SessionLocal()

    try:
        require_owned_workspace(
            db, workspace_id, current_user.id
        )

        document_ids = list(
            dict.fromkeys(request.document_ids)
        )

        documents = db.scalars(
            select(Document).where(
                Document.workspace_id == workspace_id,
                Document.id.in_(document_ids),
                Document.status == "ready"
            )
        ).all()

        available_ids = {
            document.id for document in documents
        }

        if available_ids != set(document_ids):
            raise HTTPException(
                status_code=404,
                detail="One or more documents are unavailable"
            )

        # Redis integration

        payload = request.model_dump(mode="json")
        payload["document_ids"] = document_ids

        cache_key, cached = prepare_cached_request(
            user_id=current_user.id,
            workspace_id=workspace_id,
            operation="visualize",
            payload=payload
        )

        if cached is not None:
            return cached

        start_time = time.perf_counter()

        try:
            result = generate_visualization(
                workspace_id=workspace_id,
                document_ids=document_ids,
                objective=request.objective,
                chart_type=request.chart_type
            )

        except ValueError as exc:

            print(f"Visualization validation failed: {exc}")

            raise HTTPException(
                status_code=502,
                detail="Invalid visualization generated by AI service"
            ) from exc

        elapsed_time = time.perf_counter() - start_time

        print(
            f"Visualization generation time: "
            f"{elapsed_time:.3f}s"
        )

        response = {
            "workspace_id": workspace_id,
            "document_ids": document_ids,
            "objective": request.objective,
            **result
        }

        return cache_and_return(cache_key, response)

    finally:
        db.close()





@app.get("/health/redis")
def redis_health():

    if not redis_health_check():
        raise HTTPException(
            status_code=503,
            detail="Redis unavailable"
        )

    return {
        "service": "redis",
        "status": "healthy"
    }
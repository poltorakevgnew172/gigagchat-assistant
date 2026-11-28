import json
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.config import settings
from app.database import (
    init_db,
    AsyncSessionLocal,
    get_recent_messages,
    save_message,
    db_list_todos,
    db_add_todo,
    db_toggle_todo,
    db_delete_todo,
    db_add_transaction,
    db_get_finance_summary,
    db_delete_transaction,
)
from app.security import verify_api_key
from app.giga_service import giga_service
from app.rag_service import rag_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("api")

limiter = Limiter(key_func=get_remote_address)
MAX_FILE_SIZE = 5 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="GigaChat Production API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.app_env != "production" else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=64)
    prompt: str = Field(..., min_length=1, max_length=4000)
    system_prompt: str = Field(default="Ты полезный ИИ-ассистент. Отвечай четко и по делу.")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)


class TaskUpdate(BaseModel):
    is_done: bool


class TransactionCreate(BaseModel):
    tx_type: str = Field(..., pattern="^(income|expense)$")
    amount: float = Field(..., gt=0)
    category: str = Field(..., min_length=1, max_length=64)
    description: str = Field(default="", max_length=255)


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/api/v1/chat/stream", dependencies=[Depends(verify_api_key)])
@limiter.limit("15/minute")
async def chat_stream_endpoint(request: Request, body: ChatRequest):
    async def event_generator():
        async with AsyncSessionLocal() as db:
            try:
                history = await get_recent_messages(
                    db, body.session_id, limit=settings.max_history_messages
                )
                full_reply = []
                async for token in giga_service.generate_stream(
                    session_id=body.session_id,
                    user_prompt=body.prompt,
                    history=history,
                    system_prompt=body.system_prompt,
                    temperature=body.temperature,
                ):
                    full_reply.append(token)
                    data = json.dumps({"content": token}, ensure_ascii=False)
                    yield f"data: {data}\n\n"

                yield "data: [DONE]\n\n"

                complete_text = "".join(full_reply)
                if complete_text:
                    await save_message(db, body.session_id, "user", body.prompt)
                    await save_message(db, body.session_id, "assistant", complete_text)
            except Exception as e:
                logger.error(f"Ошибка стриминга {body.session_id}: {e}", exc_info=True)
                err_data = json.dumps({"error": "Ошибка генерации потока"}, ensure_ascii=False)
                yield f"data: {err_data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/v1/history/{session_id}", dependencies=[Depends(verify_api_key)])
async def get_chat_history(session_id: str, limit: int = 30):
    safe_limit = min(max(limit, 1), 100)
    async with AsyncSessionLocal() as db:
        messages = await get_recent_messages(db, session_id=session_id, limit=safe_limit)
        return {
            "session_id": session_id,
            "messages": [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "created_at": msg.created_at.isoformat(),
                }
                for msg in messages
            ],
        }


@app.get("/api/v1/tasks/{session_id}", dependencies=[Depends(verify_api_key)])
async def get_tasks_endpoint(session_id: str):
    tasks = await db_list_todos(session_id=session_id, only_active=False)
    return {"tasks": tasks}


@app.post("/api/v1/tasks/{session_id}", dependencies=[Depends(verify_api_key)])
async def create_task_endpoint(session_id: str, body: TaskCreate):
    task = await db_add_todo(session_id=session_id, title=body.title)
    return {"task": task}


@app.patch("/api/v1/tasks/{session_id}/{task_id}", dependencies=[Depends(verify_api_key)])
async def toggle_task_endpoint(session_id: str, task_id: int, body: TaskUpdate):
    ok = await db_toggle_todo(session_id=session_id, task_id=task_id, is_done=body.is_done)
    if not ok:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return {"status": "ok"}


@app.delete("/api/v1/tasks/{session_id}/{task_id}", dependencies=[Depends(verify_api_key)])
async def delete_task_endpoint(session_id: str, task_id: int):
    ok = await db_delete_todo(session_id=session_id, task_id=task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return {"status": "deleted"}


@app.get("/api/v1/finance/{session_id}", dependencies=[Depends(verify_api_key)])
async def get_finance_endpoint(session_id: str, days: int = 30):
    return await db_get_finance_summary(session_id=session_id, days=days)


@app.post("/api/v1/finance/{session_id}", dependencies=[Depends(verify_api_key)])
async def create_transaction_endpoint(session_id: str, body: TransactionCreate):
    tx = await db_add_transaction(
        session_id=session_id,
        tx_type=body.tx_type,
        amount=body.amount,
        category=body.category,
        description=body.description,
    )
    return {"transaction": tx}


@app.delete("/api/v1/finance/{session_id}/{tx_id}", dependencies=[Depends(verify_api_key)])
async def delete_transaction_endpoint(session_id: str, tx_id: int):
    ok = await db_delete_transaction(session_id=session_id, tx_id=tx_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return {"status": "deleted"}


@app.post("/api/v1/documents/{session_id}", dependencies=[Depends(verify_api_key)])
async def upload_document(session_id: str, file: UploadFile = File(...)):
    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="Файл слишком большой (максимум 5 МБ)")

    chunks_count = await rag_service.index_document(
        session_id=session_id,
        filename=file.filename or "document.txt",
        file_bytes=content,
    )
    if chunks_count == 0:
        raise HTTPException(status_code=400, detail="Не удалось извлечь текст из файла")

    return {
        "status": "indexed",
        "filename": file.filename,
        "chunks_created": chunks_count,
    }
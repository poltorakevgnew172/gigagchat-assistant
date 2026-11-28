import os
import json
from datetime import datetime, timezone, timedelta
from sqlalchemy import String, Text, DateTime, Boolean, Float, func, select, delete, update
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from app.config import settings

os.makedirs("data", exist_ok=True)

engine = create_async_engine(settings.database_url, echo=False)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class TodoItem(Base):
    __tablename__ = "todo_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(255))
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    tx_type: Mapped[str] = mapped_column(String(16))
    amount: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[str] = mapped_column(Text)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# --- История чата ---

async def get_recent_messages(db: AsyncSession, session_id: str, limit: int) -> list[ChatMessage]:
    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return list(reversed(result.scalars().all()))


async def save_message(db: AsyncSession, session_id: str, role: str, content: str):
    msg = ChatMessage(session_id=session_id, role=role, content=content)
    db.add(msg)
    await db.commit()


# --- Задачи ---

async def db_add_todo(session_id: str, title: str) -> dict:
    async with AsyncSessionLocal() as db:
        item = TodoItem(session_id=session_id, title=title)
        db.add(item)
        await db.commit()
        await db.refresh(item)
        return {"id": item.id, "title": item.title, "is_done": item.is_done}


async def db_list_todos(session_id: str, only_active: bool = True) -> list[dict]:
    async with AsyncSessionLocal() as db:
        stmt = select(TodoItem).where(TodoItem.session_id == session_id)
        if only_active:
            stmt = stmt.where(TodoItem.is_done == False)
        stmt = stmt.order_by(TodoItem.id.asc())
        result = await db.execute(stmt)
        return [
            {"id": row.id, "title": row.title, "is_done": row.is_done}
            for row in result.scalars().all()
        ]


async def db_complete_todo(session_id: str, task_id: int) -> bool:
    async with AsyncSessionLocal() as db:
        stmt = (
            update(TodoItem)
            .where(TodoItem.session_id == session_id, TodoItem.id == task_id)
            .values(is_done=True)
        )
        res = await db.execute(stmt)
        await db.commit()
        return res.rowcount > 0


async def db_toggle_todo(session_id: str, task_id: int, is_done: bool) -> bool:
    async with AsyncSessionLocal() as db:
        stmt = (
            update(TodoItem)
            .where(TodoItem.session_id == session_id, TodoItem.id == task_id)
            .values(is_done=is_done)
        )
        res = await db.execute(stmt)
        await db.commit()
        return res.rowcount > 0


async def db_delete_todo(session_id: str, task_id: int) -> bool:
    async with AsyncSessionLocal() as db:
        stmt = delete(TodoItem).where(
            TodoItem.session_id == session_id, TodoItem.id == task_id
        )
        res = await db.execute(stmt)
        await db.commit()
        return res.rowcount > 0


# --- Финансы ---

async def db_add_transaction(
    session_id: str, tx_type: str, amount: float, category: str, description: str = ""
) -> dict:
    async with AsyncSessionLocal() as db:
        tx = Transaction(
            session_id=session_id,
            tx_type=tx_type,
            amount=round(amount, 2),
            category=category.capitalize(),
            description=description,
        )
        db.add(tx)
        await db.commit()
        await db.refresh(tx)
        return {
            "id": tx.id,
            "type": tx.tx_type,
            "amount": tx.amount,
            "category": tx.category,
            "description": tx.description,
        }


async def db_get_finance_summary(session_id: str, days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    async with AsyncSessionLocal() as db:
        stmt = (
            select(Transaction.tx_type, func.sum(Transaction.amount))
            .where(Transaction.session_id == session_id, Transaction.created_at >= since)
            .group_by(Transaction.tx_type)
        )
        res = await db.execute(stmt)
        totals = dict(res.all())
        total_income = round(totals.get("income", 0.0) or 0.0, 2)
        total_expense = round(totals.get("expense", 0.0) or 0.0, 2)

        cat_stmt = (
            select(Transaction.category, func.sum(Transaction.amount))
            .where(
                Transaction.session_id == session_id,
                Transaction.tx_type == "expense",
                Transaction.created_at >= since,
            )
            .group_by(Transaction.category)
            .order_by(func.sum(Transaction.amount).desc())
        )
        cat_res = await db.execute(cat_stmt)
        expenses_by_category = {cat: round(val, 2) for cat, val in cat_res.all()}

        recent_stmt = (
            select(Transaction)
            .where(Transaction.session_id == session_id)
            .order_by(Transaction.id.desc())
            .limit(25)
        )
        recent_res = await db.execute(recent_stmt)
        recent = [
            {
                "id": t.id,
                "type": t.tx_type,
                "amount": t.amount,
                "category": t.category,
                "description": t.description,
            }
            for t in recent_res.scalars().all()
        ]

        return {
            "period_days": days,
            "total_income": total_income,
            "total_expense": total_expense,
            "balance": round(total_income - total_expense, 2),
            "expenses_by_category": expenses_by_category,
            "recent_transactions": recent,
        }


async def db_delete_transaction(session_id: str, tx_id: int) -> bool:
    async with AsyncSessionLocal() as db:
        stmt = delete(Transaction).where(
            Transaction.session_id == session_id, Transaction.id == tx_id
        )
        res = await db.execute(stmt)
        await db.commit()
        return res.rowcount > 0


# --- RAG Документы ---

async def db_save_chunks(session_id: str, source: str, chunks_with_vectors: list[tuple[str, list[float]]]):
    async with AsyncSessionLocal() as db:
        for text, vec in chunks_with_vectors:
            db.add(
                DocumentChunk(
                    session_id=session_id,
                    source=source,
                    content=text,
                    embedding=json.dumps(vec),
                )
            )
        await db.commit()


async def db_get_all_chunks(session_id: str) -> list[dict]:
    async with AsyncSessionLocal() as db:
        stmt = select(DocumentChunk).where(DocumentChunk.session_id == session_id)
        res = await db.execute(stmt)
        return [
            {
                "source": row.source,
                "content": row.content,
                "embedding": json.loads(row.embedding),
            }
            for row in res.scalars().all()
        ]
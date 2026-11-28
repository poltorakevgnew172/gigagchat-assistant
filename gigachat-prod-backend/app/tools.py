import json
from functools import partial
from datetime import datetime
from zoneinfo import ZoneInfo
from gigachat.models import Function, FunctionParameters

from app.database import (
    db_add_todo,
    db_list_todos,
    db_complete_todo,
    db_delete_todo,
    db_add_transaction,
    db_get_finance_summary,
)
from app.rag_service import rag_service


async def get_current_time(timezone: str = "Europe/Moscow") -> str:
    try:
        now = datetime.now(ZoneInfo(timezone))
        return json.dumps(
            {"datetime": now.strftime("%Y-%m-%d %H:%M:%S"), "timezone": timezone},
            ensure_ascii=False,
        )
    except Exception:
        return json.dumps({"error": f"Неизвестный часовой пояс: {timezone}"}, ensure_ascii=False)


async def add_task(session_id: str, title: str) -> str:
    task = await db_add_todo(session_id=session_id, title=title)
    return json.dumps({"status": "created", "task": task}, ensure_ascii=False)


async def list_tasks(session_id: str, only_active: bool = True) -> str:
    tasks = await db_list_todos(session_id=session_id, only_active=only_active)
    if not tasks:
        return json.dumps({"message": "Список задач пуст."}, ensure_ascii=False)
    return json.dumps({"tasks": tasks}, ensure_ascii=False)


async def complete_task(session_id: str, task_id: int) -> str:
    ok = await db_complete_todo(session_id=session_id, task_id=int(task_id))
    return json.dumps(
        {"status": "completed" if ok else "not_found", "task_id": task_id},
        ensure_ascii=False,
    )


async def delete_task(session_id: str, task_id: int) -> str:
    ok = await db_delete_todo(session_id=session_id, task_id=int(task_id))
    return json.dumps(
        {"status": "deleted" if ok else "not_found", "task_id": task_id},
        ensure_ascii=False,
    )


async def add_transaction(
    session_id: str, tx_type: str, amount: float, category: str, description: str = ""
) -> str:
    if tx_type not in ("income", "expense"):
        return json.dumps({"error": "tx_type должен быть 'income' или 'expense'"}, ensure_ascii=False)
    if amount <= 0:
        return json.dumps({"error": "Сумма должна быть больше нуля"}, ensure_ascii=False)

    tx = await db_add_transaction(
        session_id=session_id,
        tx_type=tx_type,
        amount=float(amount),
        category=category,
        description=description,
    )
    return json.dumps({"status": "saved", "transaction": tx}, ensure_ascii=False)


async def get_finance_summary(session_id: str, days: int = 30) -> str:
    summary = await db_get_finance_summary(session_id=session_id, days=int(days))
    return json.dumps(summary, ensure_ascii=False)


async def search_knowledge_base(session_id: str, query: str) -> str:
    results = await rag_service.search(session_id=session_id, query=query, top_k=3)
    if not results:
        return json.dumps(
            {"message": "В загруженных документах не найдено релевантной информации."},
            ensure_ascii=False,
        )
    return json.dumps({"found_fragments": results}, ensure_ascii=False)


def get_tools_for_session(session_id: str) -> dict:
    return {
        "get_current_time": get_current_time,
        "add_task": partial(add_task, session_id=session_id),
        "list_tasks": partial(list_tasks, session_id=session_id),
        "complete_task": partial(complete_task, session_id=session_id),
        "delete_task": partial(delete_task, session_id=session_id),
        "add_transaction": partial(add_transaction, session_id=session_id),
        "get_finance_summary": partial(get_finance_summary, session_id=session_id),
        "search_knowledge_base": partial(search_knowledge_base, session_id=session_id),
    }


GIGACHAT_FUNCTIONS = [
    Function(
        name="get_current_time",
        description="Узнать точное текущее время и дату.",
        parameters=FunctionParameters(
            type="object",
            properties={
                "timezone": {
                    "type": "string",
                    "description": "Часовой пояс IANA, например Europe/Moscow",
                }
            },
            required=["timezone"],
        ),
    ),
    Function(
        name="add_task",
        description="Создать новую задачу или заметку в списке дел пользователя.",
        parameters=FunctionParameters(
            type="object",
            properties={"title": {"type": "string", "description": "Текст задачи"}},
            required=["title"],
        ),
    ),
    Function(
        name="list_tasks",
        description="Получить список задач пользователя с их ID.",
        parameters=FunctionParameters(
            type="object",
            properties={
                "only_active": {
                    "type": "boolean",
                    "description": "true — только активные задачи, false — все",
                }
            },
            required=["only_active"],
        ),
    ),
    Function(
        name="complete_task",
        description="Отметить задачу выполненной по числовому ID. Если ID неизвестен, сначала вызови list_tasks.",
        parameters=FunctionParameters(
            type="object",
            properties={"task_id": {"type": "integer", "description": "ID задачи"}},
            required=["task_id"],
        ),
    ),
    Function(
        name="delete_task",
        description="Удалить задачу по числовому ID. Если ID неизвестен, сначала вызови list_tasks.",
        parameters=FunctionParameters(
            type="object",
            properties={"task_id": {"type": "integer", "description": "ID задачи"}},
            required=["task_id"],
        ),
    ),
    Function(
        name="add_transaction",
        description="Записать доход или расход пользователя в финансовый учет.",
        parameters=FunctionParameters(
            type="object",
            properties={
                "tx_type": {
                    "type": "string",
                    "enum": ["income", "expense"],
                    "description": "'income' (доход) или 'expense' (расход)",
                },
                "amount": {"type": "number", "description": "Сумма в рублях"},
                "category": {
                    "type": "string",
                    "description": "Категория: Продукты, Кафе, Транспорт, Жилье, Зарплата и т.д.",
                },
                "description": {"type": "string", "description": "Краткий комментарий"},
            },
            required=["tx_type", "amount", "category"],
        ),
    ),
    Function(
        name="get_finance_summary",
        description="Получить сводку доходов, расходов, баланс и статистику по категориям за N дней.",
        parameters=FunctionParameters(
            type="object",
            properties={
                "days": {"type": "integer", "description": "Период в днях (по умолчанию 30)"}
            },
            required=["days"],
        ),
    ),
    Function(
        name="search_knowledge_base",
        description="Поиск информации в загруженных пользователем документах (PDF, TXT, MD).",
        parameters=FunctionParameters(
            type="object",
            properties={"query": {"type": "string", "description": "Поисковый запрос"}},
            required=["query"],
        ),
    ),
]
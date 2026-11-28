import json
import logging
from typing import AsyncGenerator
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole
from app.config import settings
from app.database import ChatMessage
from app.tools import GIGACHAT_FUNCTIONS, get_tools_for_session

logger = logging.getLogger("giga_agent")


class GigaChatService:
    def __init__(self):
        self.client = GigaChat(
            credentials=settings.gigachat_credentials,
            scope=settings.gigachat_scope,
            model=settings.gigachat_model,
            verify_ssl_certs=False,
            timeout=30.0,
        )

    async def _run_agent_tools(self, messages: list[Messages], session_id: str) -> list[Messages]:
        session_tools = get_tools_for_session(session_id)

        for _ in range(4):
            payload = Chat(
                messages=messages,
                functions=GIGACHAT_FUNCTIONS,
                function_call="auto",
                temperature=0.2,
            )
            response = await self.client.achat(payload)
            choice = response.choices[0]

            if choice.finish_reason == "function_call" and choice.message.function_call:
                func_call = choice.message.function_call
                func_name = func_call.name
                func_args = func_call.arguments or {}

                logger.info(f"[{session_id}] Агент вызывает: {func_name}({func_args})")
                messages.append(choice.message)

                tool_fn = session_tools.get(func_name)
                if tool_fn:
                    result_str = await tool_fn(**func_args)
                else:
                    result_str = json.dumps({"error": "Функция не найдена"}, ensure_ascii=False)

                messages.append(
                    Messages(
                        role=MessagesRole.FUNCTION,
                        name=func_name,
                        content=result_str,
                    )
                )
            else:
                break

        return messages

    async def generate_stream(
        self,
        session_id: str,
        user_prompt: str,
        history: list[ChatMessage],
        system_prompt: str,
        temperature: float = 0.7,
    ) -> AsyncGenerator[str, None]:
        messages = [Messages(role=MessagesRole.SYSTEM, content=system_prompt)]

        for msg in history:
            role = MessagesRole.USER if msg.role == "user" else MessagesRole.ASSISTANT
            messages.append(Messages(role=role, content=msg.content))

        messages.append(Messages(role=MessagesRole.USER, content=user_prompt))

        messages = await self._run_agent_tools(messages, session_id=session_id)

        payload = Chat(
            messages=messages,
            temperature=temperature,
            max_tokens=1024,
        )

        async for chunk in self.client.astream(payload):
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


giga_service = GigaChatService()
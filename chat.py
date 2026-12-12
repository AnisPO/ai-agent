"""Контекст одного диалога. Содержимое хранилища в чат не передаётся."""

SYSTEM_PROMPT = (
    "Ты помощник по личным расходам и планированию бюджета. "
    "Отвечай кратко на русском языке. Помогай распределять деньги по "
    "категориям и находить способы экономии. Если не хватает данных, "
    "задай уточняющий вопрос. Используй только сведения из диалога. "
    "У тебя нет доступа к файлу расходов и текущим курсам валют. "
    "Не выдумывай траты и не утверждай, что изменил или сохранил записи."
)


class ChatSession:
    def __init__(self, client):
        self._client = client
        self._history = []

    def clear(self):
        self._history.clear()

    def ask(self, text):
        text = text.strip()
        if not text:
            return None

        current = {"role": "user", "content": text}
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self._history,
            current,
        ]
        # Клиент возвращает только проверенный текст. При ошибке история цела.
        answer = self._client.ask(messages)
        self._history.extend([current, {"role": "assistant", "content": answer}])
        return answer

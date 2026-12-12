"""Клиент API Chat Completions для помощника по расходам."""

import os
from pathlib import Path

import httpx
from dotenv import dotenv_values

ENV_FILE = Path(__file__).with_name(".env")
TIMEOUT = 60.0


class LLMError(Exception):
    """Ошибка настройки чата или получения ответа модели."""


class LLMClient:
    def __init__(self, base_url, model, api_key, transport=None):
        try:
            url = httpx.URL(base_url)
        except httpx.InvalidURL as error:
            raise LLMError("Некорректный адрес LLM_BASE_URL.") from error

        if (
            url.scheme != "https"
            or not url.host
            or url.userinfo
            or "?" in base_url
            or "#" in base_url
            or "%" in url.host
            or any(char.isspace() for char in base_url)
        ):
            raise LLMError("Укажите в LLM_BASE_URL базовый HTTPS-адрес API.")
        if not api_key.isascii() or not api_key.isprintable() or " " in api_key:
            raise LLMError("Проверьте формат LLM_API_KEY.")

        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._api_key = api_key
        self._transport = transport

    @classmethod
    def from_env(cls, transport=None):
        """Переменные текущего процесса имеют приоритет над .env."""
        try:
            settings = dotenv_values(ENV_FILE, encoding="utf-8-sig", interpolate=False)
        except (OSError, UnicodeError) as error:
            raise LLMError(
                "Не удалось прочитать .env. Проверьте кодировку UTF-8."
            ) from error

        def required(name):
            value = (os.getenv(name, settings.get(name)) or "").strip()
            if not value:
                raise LLMError(f"Задайте {name} в окружении или в .env.")
            return value

        return cls(
            required("LLM_BASE_URL"),
            required("LLM_MODEL"),
            required("LLM_API_KEY"),
            transport=transport,
        )

    def ask(self, messages):
        """Вернуть непустой текст из первого варианта ответа."""
        try:
            with httpx.Client(timeout=TIMEOUT, transport=self._transport) as client:
                response = client.post(
                    self._url,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": self._model, "messages": messages},
                )
                response.raise_for_status()
        except httpx.TimeoutException as error:
            raise LLMError("Превышено время ожидания ответа модели.") from error
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            hint = {
                401: "Проверьте LLM_API_KEY.",
                403: "Проверьте доступ к модели.",
                404: "Проверьте LLM_BASE_URL и LLM_MODEL.",
                429: "Превышен лимит запросов. Повторите позже.",
            }.get(status, "Проверьте настройки или повторите запрос позже.")
            raise LLMError(f"Ошибка API модели (HTTP {status}). {hint}") from error
        except httpx.RequestError as error:
            raise LLMError("Сетевая ошибка при обращении к модели.") from error
        except (httpx.InvalidURL, ValueError, OSError) as error:
            raise LLMError("Проверьте настройки подключения к API модели.") from error

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise LLMError("Некорректный ответ API модели.") from error

        if not isinstance(content, str) or not content.strip():
            raise LLMError("Модель не вернула текстовый ответ.")
        return content.strip()

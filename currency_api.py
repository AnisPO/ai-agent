import math
import re
from datetime import date

import httpx

API_URL = "https://api.frankfurter.dev/v1/latest"
TIMEOUT = 10.0


class CurrencyAPIError(Exception):
    """Ошибка получения курса валют."""


def get_exchange_rate(base, target, client=None):
    """Получить курс одной валюты относительно другой."""

    base = base.strip()
    target = target.strip()

    if not re.fullmatch(r"[A-Za-z]{3}", base):
        raise CurrencyAPIError(
            "Код исходной валюты должен содержать 3 латинские буквы."
        )

    if not re.fullmatch(r"[A-Za-z]{3}", target):
        raise CurrencyAPIError("Код целевой валюты должен содержать 3 латинские буквы.")

    base = base.upper()
    target = target.upper()

    if base == target:
        raise CurrencyAPIError("Укажите две разные валюты.")

    if client is None:
        with httpx.Client(timeout=TIMEOUT, verify=True) as http_client:
            return get_exchange_rate(base, target, http_client)

    try:
        response = client.get(
            API_URL,
            params={"base": base, "symbols": target},
            timeout=TIMEOUT,
        )
        response.raise_for_status()

    except httpx.TimeoutException as error:
        raise CurrencyAPIError("Превышено время ожидания ответа API.") from error

    except httpx.HTTPStatusError as error:
        raise CurrencyAPIError(
            f"HTTP-ошибка: {error.response.status_code}. "
            "Проверьте поддержку указанных валют."
        ) from error

    except httpx.RequestError as error:
        raise CurrencyAPIError(
            "Сетевая ошибка. Проверьте подключение к интернету."
        ) from error

    try:
        data = response.json()
        rate = data["rates"][target]
        rate_date = data["date"]

        if data["base"] != base:
            raise ValueError("Неверная исходная валюта")

        if type(rate) not in (int, float):
            raise ValueError("Некорректный тип курса")

        if not math.isfinite(rate) or rate <= 0:
            raise ValueError("Некорректное значение курса")

        date.fromisoformat(rate_date)

    except (ValueError, KeyError, TypeError, OverflowError) as error:
        raise CurrencyAPIError("Получен некорректный ответ от API.") from error

    return rate, rate_date

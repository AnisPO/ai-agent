import httpx
import pytest

from currency_api import CurrencyAPIError, get_exchange_rate

VALID_RESPONSE = {
    "amount": 1.0,
    "base": "USD",
    "date": "2026-11-30",
    "rates": {"EUR": 0.91794},
}


def test_get_exchange_rate_success():
    def handler(request):
        assert request.method == "GET"
        assert request.url.scheme == "https"
        assert request.url.host == "api.frankfurter.dev"
        assert request.url.path == "/v1/latest"
        assert dict(request.url.params) == {
            "base": "USD",
            "symbols": "EUR",
        }
        assert request.extensions["timeout"]["read"] == 10.0

        return httpx.Response(200, json=VALID_RESPONSE)

    transport = httpx.MockTransport(handler)

    with httpx.Client(transport=transport) as client:
        result = get_exchange_rate(" usd ", "eur", client)

    assert result == (0.91794, "2026-11-30")


def test_get_exchange_rate_timeout():
    def handler(request):
        raise httpx.ReadTimeout(
            "Timeout",
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(
            CurrencyAPIError,
            match="Превышено время ожидания",
        ):
            get_exchange_rate("USD", "EUR", client)


def test_get_exchange_rate_network_error():
    def handler(request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(
            CurrencyAPIError,
            match="Сетевая ошибка",
        ):
            get_exchange_rate("USD", "EUR", client)


@pytest.mark.parametrize("status_code", [404, 429, 500])
def test_get_exchange_rate_http_error(status_code):
    def handler(request):
        return httpx.Response(
            status_code,
            text="Not JSON",
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(
            CurrencyAPIError,
            match=f"HTTP-ошибка: {status_code}",
        ):
            get_exchange_rate("USD", "EUR", client)


def test_get_exchange_rate_invalid_json():
    def handler(request):
        return httpx.Response(
            200,
            text="This is not JSON",
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(
            CurrencyAPIError,
            match="некорректный ответ",
        ):
            get_exchange_rate("USD", "EUR", client)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        [],
        {"rates": {}},
        {"rates": {"EUR": 0.91794}},
        {**VALID_RESPONSE, "rates": {"EUR": None}},
        {**VALID_RESPONSE, "rates": {"EUR": "wrong"}},
        {**VALID_RESPONSE, "rates": {"EUR": True}},
        {**VALID_RESPONSE, "rates": {"EUR": 0}},
        {**VALID_RESPONSE, "rates": {"EUR": -1}},
        {**VALID_RESPONSE, "date": "invalid-date"},
        {**VALID_RESPONSE, "base": "GBP"},
    ],
)
def test_get_exchange_rate_invalid_response(payload):
    def handler(request):
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(
            CurrencyAPIError,
            match="некорректный ответ",
        ):
            get_exchange_rate("USD", "EUR", client)


@pytest.mark.parametrize(
    "base, target, message",
    [
        ("12", "EUR", "Код исходной валюты"),
        ("USD", "EU", "Код целевой валюты"),
        ("USD", "usd", "две разные валюты"),
        ("", "EUR", "Код исходной валюты"),
    ],
)
def test_get_exchange_rate_invalid_input(base, target, message):
    def handler(request):
        pytest.fail("Запрос не должен отправляться")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CurrencyAPIError, match=message):
            get_exchange_rate(base, target, client)


def test_get_exchange_rate_creates_client(monkeypatch):
    def handler(request):
        return httpx.Response(200, json=VALID_RESPONSE)

    original_client = httpx.Client

    def fake_client(**kwargs):
        assert kwargs["timeout"] == 10.0
        assert kwargs["verify"] is True

        return original_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        )

    monkeypatch.setattr("currency_api.httpx.Client", fake_client)

    assert get_exchange_rate("USD", "EUR") == (
        0.91794,
        "2026-11-30",
    )


@pytest.mark.parametrize(
    "base, target, message",
    [
        ("u\u017fd", "eur", "Код исходной валюты"),
        ("usd", "e\u017fr", "Код целевой валюты"),
        ("us\u0131", "eur", "Код исходной валюты"),
        ("usd", "eu\u0131", "Код целевой валюты"),
        ("u\u00df", "eur", "Код исходной валюты"),
        ("usd", "e\u00df", "Код целевой валюты"),
        ("\u0423SD", "eur", "Код исходной валюты"),
        ("usd", "\u0415UR", "Код целевой валюты"),
        ("\uff35\uff33\uff24", "eur", "Код исходной валюты"),
        ("usd", "\uff25\uff35\uff32", "Код целевой валюты"),
    ],
)
def test_reject_non_ascii_currency_codes(base, target, message):
    def handler(request):
        pytest.fail("HTTP-запрос при неверном коде валюты запрещён")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(CurrencyAPIError, match=message):
            get_exchange_rate(base, target, client)


@pytest.mark.parametrize(
    "base, target",
    [
        ("USD", "EUR"),
        ("usd", "eur"),
        ("uSd", "eUr"),
        ("Usd", "Eur"),
        ("USD", "eur"),
        ("usd", "EUR"),
    ],
)
def test_accept_ascii_currency_codes(base, target):
    def handler(request):
        assert request.method == "GET"
        assert dict(request.url.params) == {
            "base": "USD",
            "symbols": "EUR",
        }
        return httpx.Response(200, json=VALID_RESPONSE)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert get_exchange_rate(base, target, client) == (
            0.91794,
            "2026-11-30",
        )

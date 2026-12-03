import httpx
import pytest

import cli
from currency_api import get_exchange_rate


def test_cli_rate_help(capsys):
    cli.print_help()
    output = capsys.readouterr().out

    assert "rate" in output
    assert "rate USD EUR" in output


def test_cli_rate_success(monkeypatch, capsys):
    def handler(request):
        assert request.method == "GET"

        return httpx.Response(
            200,
            json={
                "base": "USD",
                "date": "2026-11-30",
                "rates": {"EUR": 0.91794},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(
            cli,
            "get_exchange_rate",
            lambda base, target: get_exchange_rate(base, target, client),
        )

        commands = iter(["rate usd eur", "exit"])

        monkeypatch.setattr(
            "builtins.input",
            lambda _: next(commands),
        )

        cli.run_cli()

    output = capsys.readouterr().out

    assert "1 USD = 0.91794 EUR" in output
    assert "Дата курса: 2026-11-30" in output
    assert "Завершение работы" in output


@pytest.mark.parametrize(
    "command",
    [
        "rate",
        "rate USD",
        "rate USD EUR GBP",
    ],
)
def test_cli_rate_invalid_arguments(monkeypatch, capsys, command):
    def unexpected_call(*args):
        pytest.fail("Сетевой вызов не должен выполняться")

    monkeypatch.setattr(
        cli,
        "get_exchange_rate",
        unexpected_call,
    )

    commands = iter([command, "help", "exit"])

    monkeypatch.setattr(
        "builtins.input",
        lambda _: next(commands),
    )

    cli.run_cli()

    output = capsys.readouterr().out

    assert "Ошибка: Неверный формат" in output
    assert "--- Справка ---" in output
    assert "Завершение работы" in output


@pytest.mark.parametrize(
    "failure, message",
    [
        ("timeout", "Превышено время ожидания"),
        ("network", "Сетевая ошибка"),
        ("status", "HTTP-ошибка: 500"),
        ("invalid", "некорректный ответ"),
        ("missing", "некорректный ответ"),
        ("input", "Код исходной валюты"),
    ],
)
def test_cli_rate_errors_and_continue(monkeypatch, capsys, failure, message):
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("Timeout", request=request)

        if failure == "network":
            raise httpx.ConnectError("Connection failed", request=request)

        if failure == "status":
            return httpx.Response(500)

        if failure == "missing":
            return httpx.Response(200, json={})

        if failure == "input":
            pytest.fail("Запрос не должен отправляться")

        return httpx.Response(200, text="Not JSON")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(
            cli,
            "get_exchange_rate",
            lambda base, target: get_exchange_rate(base, target, client),
        )

        command = "rate USD EUR"

        if failure == "input":
            command = "rate 123 EUR"

        commands = iter([command, "help", "exit"])

        monkeypatch.setattr(
            "builtins.input",
            lambda _: next(commands),
        )

        cli.run_cli()

    output = capsys.readouterr().out

    assert "Ошибка:" in output
    assert message in output
    assert "--- Справка ---" in output
    assert "Завершение работы" in output


@pytest.mark.parametrize(
    "command, message",
    [
        ("rate u\u017fd eur", "Код исходной валюты"),
        ("rate usd e\u017fr", "Код целевой валюты"),
        ("rate us\u0131 eur", "Код исходной валюты"),
        ("rate usd eu\u0131", "Код целевой валюты"),
        ("rate u\u00df eur", "Код исходной валюты"),
        ("rate usd e\u00df", "Код целевой валюты"),
    ],
)
def test_cli_reject_non_ascii_currency(monkeypatch, capsys, command, message):
    def handler(request):
        pytest.fail("HTTP-запрос не должен выполняться")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        monkeypatch.setattr(
            cli,
            "get_exchange_rate",
            lambda base, target: get_exchange_rate(base, target, client),
        )

        commands = iter([command, "help", "exit"])

        monkeypatch.setattr(
            "builtins.input",
            lambda _: next(commands),
        )

        cli.run_cli()

    output = capsys.readouterr().out

    assert "Ошибка:" in output
    assert message in output
    assert "Дата курса:" not in output
    assert "--- Справка ---" in output
    assert "Завершение работы" in output

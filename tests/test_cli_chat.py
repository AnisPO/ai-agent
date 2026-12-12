from unittest.mock import Mock, call

import pytest

import cli
from chat import SYSTEM_PROMPT
from llm_api import LLMError


def run_commands(monkeypatch, *commands):
    monkeypatch.setattr("builtins.input", Mock(side_effect=commands))
    cli.run_cli()


def test_chat_commands_and_return(monkeypatch, capsys):
    client = Mock()
    client.ask.side_effect = [
        LLMError("Время истекло"),
        "Ответ 1",
        "Ответ 2",
        "Ответ 3",
    ]
    monkeypatch.setattr(cli.LLMClient, "from_env", lambda: client)
    run_commands(
        monkeypatch,
        "chat extra",
        "help",
        "chat",
        "   ",
        "/unknown",
        "Проба",
        "Первый",
        "/clear",
        "Второй",
        "/exit",
        "chat",
        "Третий",
        "/exit",
        "help",
        "exit",
    )
    output = capsys.readouterr().out
    assert "chat не принимает аргументы" in output
    assert "/clear" in output and "/exit" in output
    assert "Неизвестная команда чата" in output
    assert "История чата очищена" in output
    assert "Время истекло" in output
    assert "Ответ 1" in output and "Ответ 2" in output and "Ответ 3" in output
    assert output.count("--- Справка ---") == 2
    assert client.ask.call_args_list == [
        call(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ]
        )
        for text in ["Проба", "Первый", "Второй", "Третий"]
    ]


def test_config_error_keeps_cli_running(monkeypatch, capsys):
    monkeypatch.setattr(
        cli.LLMClient, "from_env", Mock(side_effect=LLMError("LLM_MODEL"))
    )
    run_commands(monkeypatch, "chat", "help", "exit")
    output = capsys.readouterr().out
    assert "Ошибка настройки чата: LLM_MODEL" in output
    assert "--- Справка ---" in output


@pytest.mark.parametrize("signal", [EOFError, KeyboardInterrupt])
def test_chat_interrupt(monkeypatch, capsys, signal):
    monkeypatch.setattr(cli.LLMClient, "from_env", Mock())
    run_commands(monkeypatch, "chat", signal, "help", "exit")
    output = capsys.readouterr().out
    assert "Возврат к командам" in output
    assert "--- Справка ---" in output

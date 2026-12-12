import json

import httpx
import pytest

import llm_api
from llm_api import LLMClient, LLMError


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    path = tmp_path / ".env"
    monkeypatch.setattr(llm_api, "ENV_FILE", path)
    path.write_text(
        "LLM_BASE_URL=https://example.test/v1/\n"
        "LLM_MODEL=file-model\nLLM_API_KEY=dummy\n",
        encoding="utf-8",
    )
    return path


def test_request_and_response(env_file, monkeypatch):
    messages = [{"role": "user", "content": "Как сократить расходы?"}]
    monkeypatch.setenv("LLM_MODEL", "test-model")

    def handler(request):
        assert request.method == "POST"
        assert request.url == "https://example.test/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer dummy"
        assert request.headers["Content-Type"] == "application/json"
        assert request.extensions["timeout"]["read"] == 60.0
        assert json.loads(request.content) == {
            "model": "test-model",
            "messages": messages,
        }
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "  Проверьте подписки. "}}]}
        )

    client = LLMClient.from_env(transport=httpx.MockTransport(handler))
    assert client.ask(messages) == "Проверьте подписки."


@pytest.mark.parametrize("name", ["LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY"])
def test_missing_setting(env_file, monkeypatch, name):
    monkeypatch.setenv(name, "  ")
    with pytest.raises(LLMError, match=name):
        LLMClient.from_env()


def test_no_env_file(env_file):
    env_file.unlink()
    with pytest.raises(LLMError, match="LLM_BASE_URL"):
        LLMClient.from_env()


def test_invalid_env_file(env_file):
    env_file.write_bytes(b"\xff")
    with pytest.raises(LLMError, match="UTF-8"):
        LLMClient.from_env()


@pytest.mark.parametrize(
    "address",
    [
        "http://example.test/v1",
        "https://",
        "https://bad host",
        "https://[broken",
        "https://a:badport",
        "https://login@example.test",
        "https://example.test?query=1",
        "https://example.test#fragment",
    ],
)
def test_invalid_base_url(env_file, monkeypatch, address):
    monkeypatch.setenv("LLM_BASE_URL", address)
    with pytest.raises(LLMError, match="LLM_BASE_URL"):
        LLMClient.from_env()


@pytest.mark.parametrize("key", ["кириллица", "two words", "a\nb"])
def test_invalid_key(env_file, monkeypatch, key):
    monkeypatch.setenv("LLM_API_KEY", key)
    with pytest.raises(LLMError, match="LLM_API_KEY"):
        LLMClient.from_env()


def make_client(handler):
    return LLMClient(
        "https://example.test/v1", "test-model", "dummy", httpx.MockTransport(handler)
    )


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_http_errors_do_not_expose_key(status):
    def handler(request):
        return httpx.Response(status, text="dummy")

    with pytest.raises(LLMError, match=f"HTTP {status}") as error:
        make_client(handler).ask([{"role": "user", "content": "Тест"}])
    assert "dummy" not in str(error.value)


@pytest.mark.parametrize(
    "failure, expected",
    [
        (httpx.ConnectError("offline"), "Сетевая ошибка"),
        (httpx.ReadTimeout("timeout"), "время ожидания"),
        (OSError("bad TLS configuration"), "настройки подключения"),
    ],
)
def test_connection_error(failure, expected):
    def handler(request):
        raise failure

    with pytest.raises(LLMError, match=expected):
        make_client(handler).ask([{"role": "user", "content": "Тест"}])


@pytest.mark.parametrize(
    "body",
    [
        b"not-json",
        b"null",
        b"{}",
        b'{"choices":[]}',
        b'{"choices":[{}]}',
        b'{"choices":[{"message":{}}]}',
        b'{"choices":[{"message":{"content":null}}]}',
        b'{"choices":[{"message":{"content":42}}]}',
        b'{"choices":[{"message":{"content":[]}}]}',
        b'{"choices":[{"message":{"content":"   "}}]}',
    ],
)
def test_invalid_response(body):
    client = make_client(lambda request: httpx.Response(200, content=body))
    with pytest.raises(LLMError, match="ответ"):
        client.ask([{"role": "user", "content": "Тест"}])

import json

import httpx
import pytest

from chat import ChatSession, SYSTEM_PROMPT
from llm_api import LLMClient, LLMError

SYSTEM = {"role": "system", "content": SYSTEM_PROMPT}
QUESTION = {"role": "user", "content": "Как сэкономить?"}
ANSWER = {"role": "assistant", "content": "Проверьте подписки."}
FOLLOW_UP = {"role": "user", "content": "Как их найти?"}


def make_session(requests, responses):
    replies = iter(responses)

    def handler(request):
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        requests.append(body["messages"])
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    client = LLMClient(
        "https://example.test/v1", "test-model", "dummy", httpx.MockTransport(handler)
    )
    return ChatSession(client)


def test_second_request_and_clear():
    requests = []
    session = make_session(requests, [ANSWER["content"], "По выписке.", "Новый ответ"])
    assert "расходам" in SYSTEM_PROMPT
    assert session.ask(QUESTION["content"]) == ANSWER["content"]
    assert session.ask(FOLLOW_UP["content"]) == "По выписке."
    session.clear()
    session.ask("Новый вопрос")
    assert requests == [
        [SYSTEM, QUESTION],
        [SYSTEM, QUESTION, ANSWER, FOLLOW_UP],
        [SYSTEM, {"role": "user", "content": "Новый вопрос"}],
    ]


@pytest.mark.parametrize("failure", [httpx.ReadTimeout("timeout"), "   ", None, 123])
def test_failed_exchange_does_not_change_history(failure):
    requests = []
    session = make_session(requests, [ANSWER["content"], failure, "По выписке."])
    session.ask(QUESTION["content"])
    with pytest.raises(LLMError):
        session.ask("Неудачная попытка")
    session.ask(FOLLOW_UP["content"])
    assert len(requests) == 3
    assert requests[-1] == [SYSTEM, QUESTION, ANSWER, FOLLOW_UP]


def test_empty_input_is_local():
    requests = []
    session = make_session(requests, [])
    assert session.ask("  \t") is None
    assert requests == []

"""Provider clients are exercised against mocked HTTP transports (no live API calls were made - see docs)."""
import json

import httpx
import pytest

from scholarflow.core.errors import ProviderError, StructuredOutputError
from scholarflow.providers.embeddings import HashingEmbedder, OpenAIEmbedder
from scholarflow.providers.llm import AnthropicClient, LLMResult, OpenAICompatClient, Usage
from scholarflow.services.drafts import CardBatch, GradeResult, QuestionDraft
from scholarflow.services.structured import complete_structured, extract_json


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)


def sse_body(events: list[str]) -> bytes:
    return ("".join(f"data: {e}\n\n" for e in events)).encode()


def test_openai_complete_sends_auth_json_mode_and_parses_usage():
    seen = {}

    def handler(req: httpx.Request):
        seen.update(auth=req.headers["authorization"], body=json.loads(req.content), url=str(req.url))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{\"a\":1}"}}], "usage": {"prompt_tokens": 11, "completion_tokens": 5}})

    c = OpenAICompatClient(model="m", base_url="https://x.test/v1", api_key="sk-test", transport=httpx.MockTransport(handler))
    r = c.complete("sys", [{"role": "user", "content": "hi"}], json_mode=True)
    assert r.text == '{"a":1}' and (r.usage.input_tokens, r.usage.output_tokens) == (11, 5)
    assert seen["auth"] == "Bearer sk-test" and seen["url"].endswith("/v1/chat/completions")
    assert seen["body"]["response_format"] == {"type": "json_object"} and seen["body"]["messages"][0] == {"role": "system", "content": "sys"}


def test_openai_retries_on_429_and_5xx_then_succeeds():
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429 if len(calls) == 1 else 503, json={"error": "busy"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    c = OpenAICompatClient(model="m", base_url="https://x.test/v1", api_key="k", transport=httpx.MockTransport(handler))
    assert c.complete("s", [{"role": "user", "content": "q"}]).text == "ok" and len(calls) == 3


def test_openai_does_not_retry_on_auth_error_and_hides_body():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(401, json={"error": {"message": "bad key sk-secret"}})

    c = OpenAICompatClient(model="m", base_url="https://x.test/v1", api_key="k", transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as e:
        c.complete("s", [{"role": "user", "content": "q"}])
    assert len(calls) == 1 and "sk-secret" not in e.value.message and "401" in e.value.message


def test_openai_stream_yields_tokens_then_usage():
    body = sse_body([json.dumps({"choices": [{"delta": {"content": "Hel"}}]}), json.dumps({"choices": [{"delta": {"content": "lo"}}]}),
                     json.dumps({"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 2}}), "[DONE]"])
    c = OpenAICompatClient(model="m", base_url="https://x.test/v1", api_key="k",
                           transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})))
    out = list(c.stream("s", [{"role": "user", "content": "q"}]))
    assert [x for x in out if isinstance(x, str)] == ["Hel", "lo"] and out[-1] == Usage(7, 2)


def test_anthropic_complete_and_stream():
    def handler(req: httpx.Request):
        body = json.loads(req.content)
        assert req.headers["x-api-key"] == "ak" and req.headers["anthropic-version"] and body["system"].startswith("sys")
        if body.get("stream"):
            ev = [json.dumps({"type": "message_start", "message": {"usage": {"input_tokens": 9}}}),
                  json.dumps({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi"}}),
                  json.dumps({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "!"}}),
                  json.dumps({"type": "message_delta", "usage": {"output_tokens": 3}})]
            return httpx.Response(200, content=sse_body(ev))
        return httpx.Response(200, json={"content": [{"type": "text", "text": "answer"}], "usage": {"input_tokens": 4, "output_tokens": 6}})

    c = AnthropicClient(model="m", api_key="ak", transport=httpx.MockTransport(handler))
    r = c.complete("sys", [{"role": "user", "content": "q"}], json_mode=True)
    assert r.text == "answer" and r.usage == Usage(4, 6)
    out = list(c.stream("sys", [{"role": "user", "content": "q"}]))
    assert "".join(x for x in out if isinstance(x, str)) == "Hi!" and out[-1] == Usage(9, 3)


def test_openai_embedder_batches_normalizes_and_checks_dim():
    sizes = []

    def handler(req):
        inp = json.loads(req.content)["input"]
        sizes.append(len(inp))
        return httpx.Response(200, json={"data": [{"index": i, "embedding": [3.0, 4.0, 0.0, 0.0]} for i in reversed(range(len(inp)))]})

    e = OpenAIEmbedder(model="m", base_url="https://x.test/v1", api_key="k", dim=4, transport=httpx.MockTransport(handler))
    vecs = e.embed(["t"] * 70)
    assert sizes == [64, 6] and len(vecs) == 70 and vecs[0] == pytest.approx([0.6, 0.8, 0, 0])
    bad = OpenAIEmbedder(model="m", base_url="https://x.test/v1", api_key="k", dim=8, transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError):
        bad.embed(["x"])


def test_hashing_embedder_properties():
    e = HashingEmbedder(384)
    a, b, c = e.embed(["Gradient descent minimizes the loss function.", "Minimizing a loss with gradient descent", "Photosynthesis occurs in chloroplasts."])
    assert e.embed(["same text"]) == e.embed(["same text"])  # deterministic
    assert sum(x * x for x in a) == pytest.approx(1.0)
    def dot(u, v):
        return sum(x * y for x, y in zip(u, v, strict=False))
    assert dot(a, b) > 0.4 > dot(a, c) + 0.2


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! Here you go: {"a": [1, 2]} hope it helps') == {"a": [1, 2]}
    with pytest.raises(ValueError):
        extract_json("no json here")


class ScriptedLLM:
    name = "scripted"

    def __init__(self, outputs):
        self.outputs, self.calls = list(outputs), []

    def complete(self, system, messages, **kw):
        self.calls.append((system, messages))
        return LLMResult(self.outputs.pop(0), Usage(10, 5))

    def stream(self, system, messages, **kw):
        self.calls.append((system, messages))
        yield from self.outputs.pop(0)
        yield Usage(20, 8)


def test_structured_output_repairs_once_then_validates():
    llm = ScriptedLLM(['{"cards": [{"front": "x"}]}', '{"cards": [{"front": "What is X?", "back": "Y", "source": 1}]}'])
    u = Usage()
    out = complete_structured(llm, CardBatch, "sys", "go", u)
    assert out.cards[0].back == "Y" and len(llm.calls) == 2 and u.input_tokens == 20
    assert "invalid" in llm.calls[1][1][-1]["content"].lower()  # the validation error was fed back


def test_structured_output_gives_up_after_one_repair():
    llm = ScriptedLLM(["not json", "still { not json"])
    with pytest.raises(StructuredOutputError):
        complete_structured(llm, CardBatch, "sys", "go")
    assert len(llm.calls) == 2


def test_question_and_grade_schema_validation():
    with pytest.raises(ValueError):
        QuestionDraft(qtype="mcq", prompt="Which one is right?", options=["a", "b"], answer="5")
    with pytest.raises(ValueError):
        QuestionDraft(qtype="mcq", prompt="Which one is right?", options=["a", "A"], answer="0")
    with pytest.raises(ValueError):
        QuestionDraft(qtype="tf", prompt="True or false: x", answer="maybe")
    with pytest.raises(ValueError):
        GradeResult(score=1.4, feedback="x")
    assert QuestionDraft(qtype="tf", prompt="True or false: x", answer=" TRUE ").answer == "true"

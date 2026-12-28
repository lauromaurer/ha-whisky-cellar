"""A fake Anthropic Messages API at the HTTP boundary (httpx2, which the SDK uses)."""

import json
from typing import Any

import httpx2

VALID_KEY = "sk-ant-test-key-1234"


class FakeAnthropic:
    def __init__(self, answer: dict[str, Any] | None = None, status: int = 200) -> None:
        self.answer = answer  # None: answer every field of the requested schema with "red"
        self.status = status
        self.pages: list[str] = []  # what the web search finds
        self.requests: list[dict[str, Any]] = []
        self.headers: list[httpx2.Headers] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        self.headers.append(request.headers)
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        if VALID_KEY not in (request.headers.get("x-api-key"), bearer):
            return _error(401, "authentication_error", "invalid x-api-key")
        if self.status != 200:
            return _error(self.status, "api_error", "something went wrong")
        if "tools" in body:
            return httpx2.Response(200, json=_search_answer(body["model"], self.pages))
        schema = body["output_config"]["format"]["schema"]
        # The real API rejects optional fields beyond its limits; we require all fields.
        assert schema["required"] == list(schema["properties"]), "every field must be required"
        assert schema["additionalProperties"] is False
        data = self.answer if self.answer is not None else {n: "red" for n in schema["properties"]}
        return httpx2.Response(
            200,
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": body["model"],
                "content": [{"type": "text", "text": json.dumps(data)}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 1000, "output_tokens": 200},
            },
        )

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def images(self, request_index: int = -1) -> list[dict[str, Any]]:
        content = self.requests[request_index]["messages"][0]["content"]
        return [block for block in content if block["type"] == "image"]


def _search_answer(model: str, pages: list[str]) -> dict[str, Any]:
    results = [{"type": "web_search_result", "url": u, "title": u, "encrypted_content": "x", "page_age": None} for u in pages]
    return {
        "id": "msg_search", "type": "message", "role": "assistant", "model": model,
        "content": [
            {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "bottle"}},
            {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_1", "content": results},
            {"type": "text", "text": "\n".join([*reversed(pages), "https://made-up.example/bottle"])},
        ],
        "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 200, "server_tool_use": {"web_search_requests": 1}},
    }


def _error(status: int, kind: str, message: str) -> httpx2.Response:
    return httpx2.Response(
        status, json={"type": "error", "error": {"type": kind, "message": message}}
    )

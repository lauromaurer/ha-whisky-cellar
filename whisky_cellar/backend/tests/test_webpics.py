"""Product pictures on web pages; nothing may reach into the home network."""

import asyncio

import httpx2
import pytest

from app.webpics import Web, WebError, links_on, pictures_on


async def public(host: str) -> list[str]:
    return {"shop.example": ["93.184.216.34"], "router.example": ["192.168.1.1"], "both.example": ["93.184.216.34", "::1"]}.get(host, [host])


def web(handler: object = None) -> Web:
    return Web(httpx2.MockTransport(handler or (lambda _: httpx2.Response(200, content=b"x" * 100))), public)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "url",
    ["http://192.168.1.1/a.png", "http://127.0.0.1/", "http://router.example/a.png", "http://both.example/", "http://[::1]/",
     "http://169.254.169.254/latest", "file:///etc/passwd", "ftp://shop.example/a", "http://user:pw@shop.example/", "nonsense"],
)
def test_addresses_in_the_home_network_are_refused(url: str) -> None:
    with pytest.raises(WebError):
        asyncio.run(web().get(url, 1000))


def test_a_redirect_into_the_home_network_is_refused() -> None:
    asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append(str(request.url))
        return httpx2.Response(302, headers={"location": "http://192.168.1.1/admin"})

    with pytest.raises(WebError):
        asyncio.run(web(handler).get("https://shop.example/a.png", 1000))
    assert asked == ["https://shop.example/a.png"]


def test_loading_stops_at_the_limit() -> None:
    assert len(asyncio.run(web().get("https://shop.example/a", 100)).data) == 100
    with pytest.raises(WebError):
        asyncio.run(web().get("https://shop.example/a", 99))


def test_pictures_named_like_the_whisky_come_first_in_their_largest_size() -> None:
    page = """
      <meta property="og:image" content="/media/share.jpg">
      <img src="/media/logo.png"><img src="//cdn.example/glen-ardoch-12-150x150.png">
      <img srcset="https://cdn.example/glen-ardoch-12-300x900.png 300w, https://cdn.example/glen-ardoch-12.png 900w">
      <img src="https://cdn.example/other.webp?width=320&amp;v=1"><img src="https://cdn.example/other.webp?width=1280&amp;v=1">
      <script>{"image":"https:\\/\\/cdn.example\\/json.jpg"}</script>"""

    found = pictures_on(page, "https://shop.example/p/1", ["glen", "ardoch", "12"])

    assert found[:2] == ["https://cdn.example/glen-ardoch-12.png", "https://shop.example/media/share.jpg"]
    assert set(found[2:]) == {
        "https://cdn.example/other.webp?width=1280&v=1", "https://cdn.example/json.jpg"
    }


def test_links_to_the_whiskys_own_page() -> None:
    page = """<a href="/whiskies/glen-ardoch-12-year-old">12</a> <a class="x" href="/whiskies/glen-ardoch-18">18</a>
      <a href="https://other.example/glen-ardoch-12">shop</a> <a href="/glen/visit">tour</a> <a href="mailto:a@b.example">mail</a>"""

    assert links_on(page, "https://glen.example/", ["glen", "ardoch", "12"], 1) == ["https://glen.example/whiskies/glen-ardoch-12-year-old"]

"""The 3D model from a product picture: found on the web, by link or as a file."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.main import Settings, create_app
from app.webpics import Web
from tests.bottle_pictures import bottle_picture
from tests.fake_anthropic import VALID_KEY, FakeAnthropic
from tests.helpers import JPEG, new_whisky

PAGE = "https://shop.example/glen"
ANSWER = {
    "choice": "1", "cap_bottom": "14.4", "label_1": "10, 55.5, 90, 88.9", "label_2": "", "label_3": "", "label_4": "", "label_5": "",
    "section": "round", "glass": "clear", "liquid": "",
}


async def public(_: str) -> list[str]:
    return ["93.184.216.34"]


class Shop:
    """A web shop with one page; every other address does not exist."""

    def __init__(self) -> None:
        self.files: dict[str, tuple[str, bytes]] = {
            "/glen": ("text/html", b'<img src="/lagavulin-16.png"><img src="/lagavulin-box.png">'),
            "/lagavulin-16.png": ("image/png", bottle_picture()),
            "/lagavulin-box.png": ("image/png", bottle_picture(beside=True)),
        }
        self.meanwhile: Callable[[], None] = lambda: None

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.meanwhile()
        kind, data = self.files.get(request.url.path, ("", b""))
        return httpx2.Response(200 if kind else 404, headers={"content-type": kind}, content=data)


def cellar(tmp_path: Path, claude: FakeAnthropic, shop: Shop, limit: int = 30, provider: str = "anthropic") -> TestClient:
    settings = Settings("0", tmp_path / "static", tmp_path / "cellar.db", media_dir=tmp_path / "media", ai_daily_limit=limit)
    web = Web(httpx2.MockTransport(shop.handle), public)
    client = TestClient(create_app(settings, anthropic_transport=claude.transport(), web=web))
    body = {"enabled": True, "provider": provider, "anthropic_model": "claude-haiku-5-5", "anthropic_api_key": VALID_KEY}
    assert client.put("/api/ai-settings", json=body).status_code == 200
    return client


@pytest.fixture
def claude() -> FakeAnthropic:
    fake = FakeAnthropic(ANSWER)
    fake.pages = [PAGE]
    return fake


def skins(tmp_path: Path) -> list[str]:
    return sorted(p.name for p in (tmp_path / "media/whisky_cellar/labels").glob("*"))


def test_a_whisky_without_photos_gets_its_model_from_the_web(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop())
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    assert client.post(f"{url}/look").json()["look_status"] == "pending"

    whisky = client.get(url).json()
    model = whisky["look"]["model"]
    assert (whisky["look_status"], model["source"]) == ("ok", PAGE)
    assert whisky["look"]["body_width"] == pytest.approx(0.31, abs=0.01)
    assert (model["cap"], model["fill"]) == (0.856, pytest.approx(0.79, abs=0.02))
    picture = client.get(f"/api/whiskies/skins/{model['skin']}")
    assert (picture.status_code, picture.headers["content-type"]) == (200, "image/jpeg")
    search, match = claude.requests
    assert "Lagavulin" in search["messages"][0]["content"]
    assert len([b for b in match["messages"][0]["content"] if b["type"] == "image"]) == 1  # not the one with the box
    assert skins(tmp_path) == [model["skin"]]  # the pictures shown to the AI are gone


@pytest.mark.parametrize("problem", ["nothing found", "page gone", "another whisky"])
def test_without_a_fitting_picture_the_photos_decide(tmp_path: Path, claude: FakeAnthropic, problem: str) -> None:
    shop = Shop()
    if problem == "nothing found":
        claude.pages = []
    elif problem == "page gone":
        shop.files.clear()
    claude.answer = ANSWER | {"choice": "" if problem == "another whisky" else "1", "body_width": "33", "glass": "green"}
    client = cellar(tmp_path, claude, shop)
    url = f"/api/whiskies/{new_whisky(client)['id']}"
    client.put(f"{url}/label", content=JPEG, headers={"Content-Type": "image/jpeg"})

    client.post(f"{url}/look")

    look = client.get(url).json()["look"]
    assert (look["model"], look["body_width"], look["glass"]) == (None, 0.33, "green")


def test_the_daily_limit_covers_the_search(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop(), limit=1)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    client.post(f"{url}/look")

    assert (client.get(url).json()["look_status"], len(claude.requests)) == ("limit", 1)


@pytest.mark.parametrize("address", [PAGE, "https://shop.example/lagavulin-16.png"])
def test_a_link_to_a_page_or_a_picture(tmp_path: Path, claude: FakeAnthropic, address: str) -> None:
    client = cellar(tmp_path, claude, Shop())
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    response = client.post(f"{url}/product-link", json={"url": address})

    assert response.status_code == 202
    assert client.get(url).json()["look"]["model"]["source"] == address


def test_a_file_works_without_ai(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop(), limit=0)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    response = client.post(f"{url}/product-picture", content=bottle_picture(form="JPEG"))

    assert response.status_code == 202
    whisky = client.get(url).json()
    assert (whisky["look_status"], whisky["look"]["model"]["source"], claude.requests) == ("ok", "", [])


def test_what_shows_no_bottle_is_refused_at_once(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop())
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    answers = [
        client.post(f"{url}/product-picture", content=bottle_picture(beside=True)),
        client.post(f"{url}/product-link", json={"url": "https://shop.example/gone"}),
    ]

    assert [(a.status_code, a.json()["detail"]) for a in answers] == [(422, "no_product_picture")] * 2
    assert client.get(url).json()["look_status"] is None
    assert client.post("/api/whiskies/999/product-picture", content=bottle_picture()).status_code == 404


def test_pictures_no_longer_used_are_deleted(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop())
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    def make() -> dict[str, Any]:
        client.post(f"{url}/product-picture", content=bottle_picture())
        look: dict[str, Any] = client.get(url).json()["look"]
        return look

    first, second = make(), make()
    assert skins(tmp_path) == [second["model"]["skin"]]
    assert client.put(f"{url}/look", json={"look": first}).status_code == 409  # its picture is gone
    assert client.put(f"{url}/look", json={"look": second | {"glass": "green"}}).status_code == 200
    assert skins(tmp_path) == [second["model"]["skin"]]
    client.put(f"{url}/look", json={"look": second | {"model": None}})
    assert skins(tmp_path) == []
    make()
    client.delete(url)
    assert skins(tmp_path) == []


def test_a_model_that_comes_too_late_leaves_no_file(tmp_path: Path, claude: FakeAnthropic) -> None:
    shop = Shop()
    client = cellar(tmp_path, claude, shop)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    def reset_by_hand() -> None:
        client.put(f"{url}/look", json={"look": None})

    shop.meanwhile = reset_by_hand

    client.post(f"{url}/look")

    assert (client.get(url).json()["look"], skins(tmp_path)) == (None, [])


def test_only_skins_are_served_as_skins(tmp_path: Path, claude: FakeAnthropic) -> None:
    client = cellar(tmp_path, claude, Shop())
    for name in ("1-abcdef01.jpg", "skin-0000000000000000.jpg"):
        assert client.get(f"/api/whiskies/skins/{name}").status_code == 404


def test_from_the_start_page_to_the_product_page(tmp_path: Path, claude: FakeAnthropic) -> None:
    shop = Shop()
    shop.files["/"] = ("text/html", b'<a href="/our-whiskies/lagavulin-16">16</a> <img src="/lagavulin-box.png">')
    shop.files["/our-whiskies/lagavulin-16"] = shop.files["/glen"]
    claude.pages = ["https://shop.example/"]
    client = cellar(tmp_path, claude, shop)
    url = f"/api/whiskies/{new_whisky(client)['id']}"

    client.post(f"{url}/look")

    assert client.get(url).json()["look"]["model"]["source"] == "https://shop.example/our-whiskies/lagavulin-16"

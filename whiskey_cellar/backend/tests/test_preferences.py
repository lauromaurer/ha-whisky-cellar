"""Seam: the household's preferences over HTTP, real SQLite in a temp folder."""

from pathlib import Path
from typing import Any

import pytest

from tests.helpers import client_for


def test_preferences_start_with_a_usual_pour_and_drop_size(tmp_path: Path) -> None:
    assert client_for(tmp_path).get("/api/preferences").json() == {"pour_ml": 40, "drops_per_ml": 20}


def test_preferences_are_saved_and_survive_an_app_restart(tmp_path: Path) -> None:
    new = {"pour_ml": 25, "drops_per_ml": 17.5}

    response = client_for(tmp_path).put("/api/preferences", json=new)

    assert (response.status_code, response.json()) == (200, new)
    assert client_for(tmp_path).get("/api/preferences").json() == new


@pytest.mark.parametrize(
    "bad", [{"pour_ml": 4}, {"pour_ml": 201}, {"drops_per_ml": 4}, {"drops_per_ml": 61}]
)
def test_impossible_preferences_are_rejected(tmp_path: Path, bad: dict[str, Any]) -> None:
    client = client_for(tmp_path)

    assert client.put("/api/preferences", json={"pour_ml": 40, "drops_per_ml": 20} | bad).status_code == 422
    assert client.get("/api/preferences").json() == {"pour_ml": 40, "drops_per_ml": 20}

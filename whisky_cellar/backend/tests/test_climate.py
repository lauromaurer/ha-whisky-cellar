"""Seam: the climate connector over HTTP, against a fake Home Assistant."""

from pathlib import Path
from typing import Any

import pytest

from tests.fake_ha import AS_ADMIN, AS_KID, FakeHomeAssistant, add_cabinet, household_client


def sensor(entity_id: str, state: str, device_class: str | None, unit: str = "%", name: str = "") -> dict[str, Any]:
    attributes = {"device_class": device_class, "unit_of_measurement": unit, "friendly_name": name}
    return {"entity_id": entity_id, "state": state, "attributes": attributes}


HUMIDITY = sensor("sensor.cabinet_humidity", "67.4", "humidity", name="Schrank Feuchtigkeit")
WARMTH = sensor("sensor.cabinet_temperature", "64.9", "temperature", "°F", name="Schrank Temperatur")


def test_linked_sensors_show_their_live_values_in_their_own_unit(tmp_path: Path) -> None:
    client = household_client(tmp_path, FakeHomeAssistant(sensors=[HUMIDITY, WARMTH]))
    add_cabinet(client, "Ohne Sensor")
    both = add_cabinet(
        client, "Mit", humidity_entity=HUMIDITY["entity_id"], temperature_entity=WARMTH["entity_id"]
    )
    one = add_cabinet(client, "Nur Feuchte", humidity_entity=HUMIDITY["entity_id"])

    response = client.get("/api/climate", headers=AS_KID)

    assert response.status_code == 200
    humidity = {"value": 67.4, "unit": "%", "status": "ok"}
    assert response.json() == [
        {
            "cabinet_id": both["id"],
            "humidity": humidity,
            "temperature": {"value": 64.9, "unit": "°F", "status": "ok"},
        },
        {"cabinet_id": one["id"], "humidity": humidity, "temperature": None},
    ]


@pytest.mark.parametrize("state", ["unknown", "unavailable", "nan", "inf", "-inf", "1e999", "", "1_0", "67 %"])
def test_a_state_that_is_no_number_is_unavailable(tmp_path: Path, state: str) -> None:
    ha = FakeHomeAssistant(sensors=[HUMIDITY | {"state": state}, WARMTH])
    client = household_client(tmp_path, ha)
    add_cabinet(client, humidity_entity=HUMIDITY["entity_id"], temperature_entity=WARMTH["entity_id"])

    [climate] = client.get("/api/climate").json()

    assert climate["humidity"] == {"value": None, "unit": "", "status": "unavailable"}
    assert climate["temperature"]["value"] == 64.9  # the other sensor still counts


def test_a_missing_sensor_an_unreachable_or_no_home_assistant_is_unavailable(tmp_path: Path) -> None:
    add_cabinet(household_client(tmp_path), humidity_entity="sensor.gone")

    for ha in (FakeHomeAssistant(), FakeHomeAssistant(reachable=False), None):
        response = household_client(tmp_path, ha).get("/api/climate")

        assert response.status_code == 200
        [climate] = response.json()
        assert (climate["humidity"]["status"], climate["temperature"]) == ("unavailable", None)


def test_without_linked_sensors_home_assistant_is_not_asked(tmp_path: Path) -> None:
    ha = FakeHomeAssistant(sensors=[HUMIDITY])
    client = household_client(tmp_path, ha)
    add_cabinet(client)

    assert client.get("/api/climate").json() == []
    assert ha.requests == []


def test_admins_choose_from_the_humidity_and_temperature_sensors(tmp_path: Path) -> None:
    others = [
        sensor("sensor.battery", "80", "battery"),
        sensor("sensor.text", "x", None),
        sensor("number.target_humidity", "65", "humidity"),
        {"entity_id": "sensor.bare", "state": "1"},
    ]
    unnamed = sensor("sensor.attic", "unknown", "temperature", "°C")
    ha = FakeHomeAssistant(sensors=[WARMTH, unnamed, *others, HUMIDITY])
    client = household_client(tmp_path, ha)

    assert client.get("/api/climate/sensors", headers=AS_KID).status_code == 403
    found = client.get("/api/climate/sensors", headers=AS_ADMIN).json()

    assert [(s["entity_id"], s["name"], s["kind"], s["state"], s["unit"]) for s in found] == [
        ("sensor.cabinet_humidity", "Schrank Feuchtigkeit", "humidity", "67.4", "%"),
        ("sensor.cabinet_temperature", "Schrank Temperatur", "temperature", "64.9", "°F"),
        ("sensor.attic", "sensor.attic", "temperature", "unknown", "°C"),
    ]


def test_no_sensors_to_choose_without_home_assistant(tmp_path: Path) -> None:
    for ha in (None, FakeHomeAssistant(reachable=False)):
        response = household_client(tmp_path, ha).get("/api/climate/sensors", headers=AS_ADMIN)
        assert (response.status_code, response.json()) == (200, [])

"""Live climate of the Cabinets: reads the linked Home Assistant sensors. Terms: see GLOSSARY.md.

Any humidity or temperature sensor Home Assistant knows can be linked to a Cabinet. Values
are shown as the sensor reports them, in its own unit. A sensor or Home Assistant not
answering is a normal state here ("unavailable"), never an error.
"""

import asyncio
import logging
import math
import re
from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.db import Database
from app.ha import HomeAssistantClient, HomeAssistantError
from app.users import AdminCheck, require_admin

logger = logging.getLogger(__name__)

SENSOR_ID = re.compile(r"sensor\.[a-z0-9_]+")
NUMBER = re.compile(r"[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?")


class ClimateReading(BaseModel):
    value: float | None
    unit: str
    status: Literal["ok", "unavailable"]


class Climate(BaseModel):
    cabinet_id: int
    humidity: ClimateReading | None  # None = no sensor linked
    temperature: ClimateReading | None


class ClimateSensor(BaseModel):
    entity_id: str
    name: str
    kind: Literal["humidity", "temperature"]
    state: str
    unit: str


UNAVAILABLE = ClimateReading(value=None, unit="", status="unavailable")


def _number(state: Any) -> float | None:
    """The sensor's state as a number; None for "unknown", "unavailable", "nan", "inf" ..."""
    if not isinstance(state, str) or not NUMBER.fullmatch(state):
        return None
    value = float(state)
    return value if math.isfinite(value) else None


def _attributes(state: dict[str, Any]) -> dict[str, Any]:
    attributes = state.get("attributes")
    return attributes if isinstance(attributes, dict) else {}


async def _read(ha: HomeAssistantClient | None, entity_id: str) -> ClimateReading | None:
    if not entity_id:
        return None
    if ha is None:
        return UNAVAILABLE
    try:
        state = await ha.state(entity_id)
    except HomeAssistantError as err:
        logger.warning("cannot read %s: %s", entity_id, err)
        return UNAVAILABLE
    value = _number(state.get("state"))
    if value is None:
        return UNAVAILABLE
    unit = str(_attributes(state).get("unit_of_measurement") or "")
    return ClimateReading(value=value, unit=unit, status="ok")


def _to_sensor(state: dict[str, Any]) -> ClimateSensor | None:
    entity_id = str(state.get("entity_id", ""))
    attributes = _attributes(state)
    kind = attributes.get("device_class")
    if kind not in ("humidity", "temperature") or not SENSOR_ID.fullmatch(entity_id):
        return None
    return ClimateSensor(
        entity_id=entity_id,
        name=str(attributes.get("friendly_name") or entity_id),
        kind=kind,
        state=str(state.get("state", "")),
        unit=str(attributes.get("unit_of_measurement") or ""),
    )


def build_router(
    db: Database, ha_factory: Callable[[], HomeAssistantClient | None], is_admin: AdminCheck
) -> APIRouter:
    router = APIRouter(prefix="/api/climate")

    @router.get("")
    async def climate_route() -> list[Climate]:
        """Live values of every Cabinet with at least one linked sensor."""
        with db.connect() as conn:
            linked = conn.execute(
                """SELECT id, humidity_entity, temperature_entity FROM cabinet
                   WHERE humidity_entity != '' OR temperature_entity != '' ORDER BY sort, id"""
            ).fetchall()
        if not linked:
            return []
        ha = ha_factory()
        try:
            readings = await asyncio.gather(
                *(_read(ha, row[column]) for row in linked for column in ("humidity_entity", "temperature_entity"))
            )
        finally:
            if ha is not None:
                await ha.aclose()
        return [
            Climate(cabinet_id=row["id"], humidity=readings[2 * i], temperature=readings[2 * i + 1])
            for i, row in enumerate(linked)
        ]

    @router.get("/sensors", dependencies=[Depends(require_admin(is_admin))])
    async def sensors_route() -> list[ClimateSensor]:
        """The humidity and temperature sensors that can be linked; none without Home Assistant."""
        ha = ha_factory()
        if ha is None:
            return []
        try:
            states = await ha.states()
        except HomeAssistantError as err:
            logger.warning("cannot list sensors: %s", err)
            return []
        finally:
            await ha.aclose()
        sensors = [sensor for state in states if (sensor := _to_sensor(state))]
        return sorted(sensors, key=lambda sensor: (sensor.name.casefold(), sensor.entity_id))

    return router

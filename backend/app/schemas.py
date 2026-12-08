"""Request bodies, validated against the STATS19 codes the model was trained on."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .labels import JUNCTION, LIGHT, ROAD_TYPE, SURFACE, WEATHER


def _code(mapping: dict, name: str):
    def check(v):
        if v not in mapping:
            raise ValueError(f"{name} must be one of {sorted(mapping)}")
        return v
    return check


class Scenario(BaseModel):
    """One collision scenario, described only by what is known at the scene."""
    speed_limit: Literal[20, 30, 40, 50, 60, 70] = 30
    urban_or_rural_area: Literal[1, 2] = 1
    road_type: int = 6
    junction_detail: int | None = Field(0, description="None = unknown")
    light_conditions: int = 1
    weather_conditions: int = 1
    road_surface_conditions: int = 1
    number_of_vehicles: int = Field(2, ge=1, le=10)
    day_of_week: int = Field(3, ge=1, le=7, description="1 = Sunday ... 7 = Saturday")
    hour: int = Field(17, ge=0, le=23)
    month: int = Field(6, ge=1, le=12)
    driver_age: int = Field(40, ge=17, le=90, description="Age of the youngest driver")
    motorcycle: bool = False
    bicycle: bool = False
    hgv: bool = False
    bus: bool = False
    pedestrian: bool = False

    _road = field_validator("road_type")(_code(ROAD_TYPE, "road_type"))
    _light = field_validator("light_conditions")(_code(LIGHT, "light_conditions"))
    _weather = field_validator("weather_conditions")(_code(WEATHER, "weather_conditions"))
    _surface = field_validator("road_surface_conditions")(_code(SURFACE, "road_surface_conditions"))

    @field_validator("junction_detail")
    @classmethod
    def _junction(cls, v):
        if v is not None and v not in JUNCTION:
            raise ValueError(f"junction_detail must be null or one of {sorted(JUNCTION)}")
        return v

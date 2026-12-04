"""Query parameters shared by several endpoints, validated before they reach SQL."""
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, Query

from .labels import LIGHT_SCOPE, ROAD_USER

FIRST_YEAR, LAST_YEAR = 2015, 2025
RoadUser = Literal["all", "pedestrian", "bicycle", "motorcycle", "hgv"]
LightScope = Literal["all", "daylight", "dark"]


@dataclass
class CollisionFilter:
    y0: int
    y1: int
    road_user: str
    light: str

    @property
    def sql(self) -> str:
        """WHERE fragment on collision c. Only fixed strings, chosen by validated keys."""
        return (f"c.accident_year BETWEEN :y0 AND :y1 AND {ROAD_USER[self.road_user][1]} "
                f"AND {LIGHT_SCOPE[self.light][1]}")

    @property
    def params(self) -> dict:
        return {"y0": self.y0, "y1": self.y1}


def years(y0: int = Query(FIRST_YEAR, ge=FIRST_YEAR, le=LAST_YEAR),
          y1: int = Query(LAST_YEAR, ge=FIRST_YEAR, le=LAST_YEAR)) -> tuple[int, int]:
    if y0 > y1:
        raise HTTPException(422, "y0 must not be after y1")
    return y0, y1


def collision_filter(y0: int = Query(FIRST_YEAR, ge=FIRST_YEAR, le=LAST_YEAR),
                     y1: int = Query(LAST_YEAR, ge=FIRST_YEAR, le=LAST_YEAR),
                     road_user: RoadUser = "all", light: LightScope = "all") -> CollisionFilter:
    if y0 > y1:
        raise HTTPException(422, "y0 must not be after y1")
    return CollisionFilter(y0, y1, road_user, light)

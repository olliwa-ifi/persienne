import math
from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class Point3D:
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class LouverParams:
    origin: Point3D
    blade_length: float
    thickness: float
    angle_deg: float
    stile_depth: float
    stile_height: float
    max_height: float
    overlap: float
    integrated_blades: bool


@dataclass(frozen=True)
class LouverCalculations:
    angle_rad: float
    cos_a: float
    sin_a: float
    tan_a: float
    blade_bevel: float
    sloped_depth: float
    rail_bevel: float
    vertical_spacing: float
    num_blades: int


class Louver:
    def __init__(self, params: Mapping[str, Any]):
        self.params = self._parse_params(params)
        self.calc = self._perform_calculations()

    @staticmethod
    def cm_to_in(value: Any) -> float:
        return float(value) / 2.54

    @staticmethod
    def _parse_params(values: Mapping[str, Any]) -> LouverParams:
        return LouverParams(
            origin=Point3D(
                x=float(values["origin_x"]),
                y=float(values["origin_y"]),
                z=float(values["origin_z"]),
            ),
            blade_length=float(values["blade_length"]),
            thickness=float(values["blade_thickness"]),
            angle_deg=float(values["blade_angle"]),
            stile_depth=float(values["stile_depth"]),
            stile_height=float(values["rail_height"]),
            max_height=float(values["max_height"]),
            overlap=float(values["overlap"]),
            integrated_blades=values["integrate_blades"] is True,
        )

    def _perform_calculations(self) -> LouverCalculations:
        angle_deg = min(max(self.params.angle_deg, 0.1), 89.9)
        angle_rad = math.radians(angle_deg)

        cos_a = math.cos(angle_rad)
        sin_a = math.sin(angle_rad)
        tan_a = math.tan(angle_rad)

        blade_bevel = self.params.thickness / cos_a
        sloped_depth = self.params.stile_depth / cos_a
        rail_bevel = self.params.stile_depth * tan_a

        spacing_raw = rail_bevel + blade_bevel - self.params.overlap
        if spacing_raw <= 0:
            raise ValueError(
                "L'espacement brut des lames doit être supérieur à zéro."
            )

        numerator = (
            self.params.max_height
            + blade_bevel
            - self.params.overlap
        )
        num_blades = math.ceil(numerator / spacing_raw) + 1

        if num_blades <= 1:
            raise ValueError("Le calcul doit produire au moins deux lames.")

        vertical_spacing = (
            self.params.max_height + blade_bevel
        ) / (num_blades - 1)

        return LouverCalculations(
            angle_rad=angle_rad,
            cos_a=cos_a,
            sin_a=sin_a,
            tan_a=tan_a,
            blade_bevel=blade_bevel,
            sloped_depth=sloped_depth,
            rail_bevel=rail_bevel,
            vertical_spacing=vertical_spacing,
            num_blades=num_blades,
        )

    @property
    def real_blade_count(self) -> int:
        if self.params.integrated_blades:
            return self.calc.num_blades - 2
        return self.calc.num_blades

    def to_dict(self) -> dict:
        origin = self.params.origin

        return {
            "params": {
                "origin": {
                    "x": origin.x,
                    "y": origin.y,
                    "z": origin.z,
                },
                "blade_length": self.params.blade_length,
                "thickness": self.params.thickness,
                "angle_deg": self.params.angle_deg,
                "stile_depth": self.params.stile_depth,
                "stile_height": self.params.stile_height,
                "max_height": self.params.max_height,
                "overlap": self.params.overlap,
                "integrated_blades": self.params.integrated_blades,
            },
            "calculations": {
                "angle_rad": self.calc.angle_rad,
                "cos_a": self.calc.cos_a,
                "sin_a": self.calc.sin_a,
                "tan_a": self.calc.tan_a,
                "blade_bevel": self.calc.blade_bevel,
                "sloped_depth": self.calc.sloped_depth,
                "rail_bevel": self.calc.rail_bevel,
                "vertical_spacing": self.calc.vertical_spacing,
                "num_blades": self.calc.num_blades,
            },
            "real_blade_count": self.real_blade_count,
        }

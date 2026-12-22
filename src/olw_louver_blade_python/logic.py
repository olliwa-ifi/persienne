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
    def __init__(self, params: Mapping[str, Any] | None = None, logger=None):
        self.logger = logger or _ConsoleLogger()
        self.logger.debug(
            "Initialisation de l'objet Louver (calculs de données)"
        )

        # Comme dans la version Ruby, on suppose que les paramètres
        # numériques ont déjà été validés par l'interface.
        self.params = self._parse_params(params or {})
        self.calc = self._perform_calculations()

        self.logger.info(
            f"Calculs de structure terminés : "
            f"{self.calc.num_blades} lames prévues"
        )

    @staticmethod
    def cm_to_in(value: Any) -> float:
        """Convertit des centimètres en pouces."""
        return float(value) / 2.54

    def _parse_params(self, values: Mapping[str, Any]) -> LouverParams:
        self.logger.debug("Lecture des paramètres en centimètres")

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
        self.logger.debug("Exécution des calculs trigonométriques")

        # Équivalent de clamp(0.1, 89.9) en Ruby.
        angle_deg = min(max(self.params.angle_deg, 0.1), 89.9)
        angle_rad = math.radians(angle_deg)

        cos_a = math.cos(angle_rad)
        sin_a = math.sin(angle_rad)
        tan_a = math.tan(angle_rad)

        blade_bevel = self.params.thickness / cos_a
        sloped_depth = self.params.stile_depth / cos_a
        rail_bevel = self.params.stile_depth * tan_a

        spacing_raw = (
            rail_bevel + blade_bevel - self.params.overlap
        )

        # Une valeur nulle ou négative rend le calcul du nombre de lames
        # invalide ou sans signification physique.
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
            raise ValueError(
                "Le calcul doit produire au moins deux lames."
            )

        vertical_spacing = (
            self.params.max_height + blade_bevel
        ) / (num_blades - 1)

        self.logger.debug(
            "Résultats calculs : "
            f"Spacing={vertical_spacing:.4f}, "
            f"Bevel={blade_bevel:.4f}, "
            f"NumBlades={num_blades}"
        )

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
            count = self.calc.num_blades - 2
        else:
            count = self.calc.num_blades

        self.logger.debug(
            f"Nombre réel de lames à générer : {count}"
        )
        return count


class _ConsoleLogger:
    """Logger minimal pour permettre de tester la classe sans autre module."""

    @staticmethod
    def debug(message):
        print(f"[DEBUG] {message}")

    @staticmethod
    def info(message):
        print(f"[INFO] {message}")

    @staticmethod
    def error(message):
        print(f"[ERREUR] {message}")


__all__ = ["Louver", "LouverParams", "LouverCalculations", "Point3D"]

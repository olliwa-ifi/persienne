import math
from dataclasses import dataclass
from typing import Any, Callable, Mapping
import tkinter as tk
from tkinter import messagebox, ttk
from logic import Louver
from geometry import show_louver_3d


SCHEMA = {
    "origin_x": {
        "prompt": "[ORIGINE]   X (cm):",
        "default_key": "origin_x",
        "list": None,
        "type": "float",
    },
    "origin_y": {
        "prompt": "            Y (cm):",
        "default_key": "origin_y",
        "list": None,
        "type": "float",
    },
    "origin_z": {
        "prompt": "            Z (cm):",
        "default_key": "origin_z",
        "list": None,
        "type": "float",
    },
    "max_height": {
        "prompt": "            Hauteur totale (cm):",
        "default_key": "max_height",
        "list": None,
        "type": "float",
    },
    "blade_length": {
        "prompt": "[LAMES]     Longueur (cm):",
        "default_key": "blade_length",
        "list": None,
        "type": "float",
    },
    "blade_thickness": {
        "prompt": "            Épaisseur (cm):",
        "default_key": "blade_thickness",
        "list": None,
        "type": "float",
    },
    "blade_angle": {
        "prompt": "            Angle (°):",
        "default_key": "blade_angle",
        "list": None,
        "type": "float",
    },
    "overlap": {
        "prompt": "            Recouvrement (cm):",
        "default_key": "overlap",
        "list": None,
        "type": "float",
    },
    "stile_depth": {
        "prompt": "[TRAVERSES] Profondeur (cm):",
        "default_key": "stile_depth",
        "list": None,
        "type": "float",
    },
    "rail_height": {
        "prompt": "            Hauteur (cm):",
        "default_key": "rail_height",
        "list": None,
        "type": "float",
    },
    "integrate_blades": {
        "prompt": "[OPTION]    Intégrer extrémités:",
        "default_key": "integrate_blades",
        "list": ["Oui", "Non"],
        "type": "bool",
    },
}

VALIDATION_RULES = {
    "origin_x": (-10_000, 10_000),
    "origin_y": (-10_000, 10_000),
    "origin_z": (-10_000, 10_000),
    "max_height": (10, 10_000),
    "blade_length": (1, 1_000),
    "blade_thickness": (0.1, 100),
    "blade_angle": (0, 89),
    "overlap": (0, 10),
    "stile_depth": (0.5, 50),
    "rail_height": (0.5, 100),
}

DEFAULT_VALUES = {
    "origin_x": "60.0",
    "origin_y": "60.0",
    "origin_z": "60.0",
    "blade_length": "30.0",
    "blade_thickness": "1.2",
    "blade_angle": "48.192",
    "stile_depth": "3.5",
    "rail_height": "10.0",
    "max_height": "67.5",
    "overlap": "0.7",
    "integrate_blades": "true",
}


class InputValidationError(ValueError):
    """Erreur de validation des paramètres saisis."""


def _to_bool(value: Any) -> bool:
    """Convertit une réponse Oui/Non ou une valeur booléenne en bool."""
    if isinstance(value, bool):
        return value

    normalized = str(value).strip().lower()
    if normalized in {"oui", "o", "yes", "y", "true", "1"}:
        return True
    if normalized in {"non", "n", "no", "false", "0"}:
        return False

    raise InputValidationError(
        f"Valeur booléenne invalide : {value!r}. Répondez par Oui ou Non."
    )


def validate_and_sanitize(user_data: Mapping[str, Any]) -> dict[str, Any]:
    """Convertit les saisies et vérifie les plages définies."""
    validated = {}

    for key, value in user_data.items():
        if key not in SCHEMA:
            raise InputValidationError(f"Paramètre inconnu : {key}")

        config = SCHEMA[key]
        label = config["prompt"].split(":")[0]

        if config["type"] == "float":
            try:
                number = float(value)
            except (TypeError, ValueError):
                raise InputValidationError(
                    f"{label} : valeur numérique invalide ({value!r})"
                ) from None

            limits = VALIDATION_RULES.get(key)
            if limits is not None:
                minimum, maximum = limits
                if not minimum <= number <= maximum:
                    raise InputValidationError(
                        f"{label} : doit être entre {minimum} et {maximum} "
                        f"(reçu {number})"
                    )

            validated[key] = number

        elif config["type"] == "integer":
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise InputValidationError(
                    f"{label} : valeur entière invalide ({value!r})"
                ) from None

            if number <= 0:
                raise InputValidationError("Les dimensions doivent être positives")

            limits = VALIDATION_RULES.get(key)
            if limits is not None:
                minimum, maximum = limits
                if not minimum <= number <= maximum:
                    raise InputValidationError(
                        f"{label} : doit être entre {minimum} et {maximum} "
                        f"(reçu {number})"
                    )

            validated[key] = number

        elif config["type"] == "bool":
            validated[key] = _to_bool(value)

        elif config["type"] == "string":
            validated[key] = str(value).strip()

    return validated


@dataclass
class LouverUIHandler:
    """Logique de saisie et d'orchestration, sans dépendance à une UI précise."""

    version: str
    get_setting: Callable[[str, Any], Any]
    set_setting: Callable[[str, Any], None]
    logger: Any

    def get_defaults(self) -> dict[str, Any]:
        """Récupère les paramètres enregistrés ou utilise les valeurs par défaut."""
        defaults = {}

        for key, config in SCHEMA.items():
            value = self.get_setting(key, DEFAULT_VALUES[key])

            if config["type"] == "bool":
                defaults[key] = "Oui" if _to_bool(value) else "Non"
            else:
                defaults[key] = str(value)

        return defaults

    def apply_configuration(self, params: Mapping[str, Any]) -> None:
        self.logger.debug("Enregistrement de la configuration utilisateur")
        for key, value in params.items():
            self.set_setting(key, value)

    def execute_generation(
        self,
        params: dict[str, Any],
        louver_factory: Callable[..., Any],
        geometry_builder_factory: Callable[[Any], Any],
        show_report: Callable[[Any], None],
        show_error: Callable[[str], None],
    ) -> None:
        """Lance la génération avec les classes fournies par le projet."""
        try:
            self.logger.info(
                "Lancement de la génération avec les paramètres validés"
            )
            louver_data = louver_factory(params=params)
            builder = geometry_builder_factory(louver_data)

            if builder.build():
                show_report(louver_data)

        except Exception as exc:
            self.logger.error(f"Erreur lors de la génération : {exc}")
            show_error(f"Erreur lors de la génération : {exc}")

    def run(
        self,
        user_data: Mapping[str, Any],
        louver_factory: Callable[..., Any],
        geometry_builder_factory: Callable[[Any], Any],
        show_report: Callable[[Any], None],
        show_error: Callable[[str], None],
    ) -> dict[str, Any]:
        """Valide les données, les enregistre et lance la génération."""
        self.logger.debug("Ouverture de la boîte de dialogue de saisie")

        params = validate_and_sanitize(user_data)
        self.apply_configuration(params)
        self.execute_generation(
            params,
            louver_factory,
            geometry_builder_factory,
            show_report,
            show_error,
        )
        return params





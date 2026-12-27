SCHEMA = {
    "origin_x": {"prompt": "Origine X (cm):", "type": "float"},
    "origin_y": {"prompt": "Origine Y (cm):", "type": "float"},
    "origin_z": {"prompt": "Origine Z (cm):", "type": "float"},
    "max_height": {"prompt": "Hauteur totale (cm):", "type": "float"},
    "blade_length": {"prompt": "Longueur des lames (cm):", "type": "float"},
    "blade_thickness": {"prompt": "Épaisseur des lames (cm):", "type": "float"},
    "blade_angle": {"prompt": "Angle (°):", "type": "float"},
    "overlap": {"prompt": "Recouvrement (cm):", "type": "float"},
    "stile_depth": {"prompt": "Profondeur des traverses (cm):", "type": "float"},
    "rail_height": {"prompt": "Hauteur des traverses (cm):", "type": "float"},
    "integrate_blades": {"prompt": "Intégrer les extrémités:", "type": "bool"},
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
    "max_height": "67.5",
    "blade_length": "30.0",
    "blade_thickness": "1.2",
    "blade_angle": "48.192",
    "overlap": "0.7",
    "stile_depth": "3.5",
    "rail_height": "10.0",
    "integrate_blades": "true",
}


class InputValidationError(ValueError):
    """Erreur de validation des paramètres saisis."""


def to_bool(value):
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


def validate_and_sanitize(user_data):
    validated = {}

    for key, value in user_data.items():
        if key not in SCHEMA:
            raise InputValidationError(f"Paramètre inconnu : {key}")

        config = SCHEMA[key]

        if config["type"] == "bool":
            validated[key] = to_bool(value)
            continue

        try:
            number = float(value)
        except (TypeError, ValueError):
            raise InputValidationError(
                f"{config['prompt']} Valeur numérique invalide : {value!r}"
            ) from None

        limits = VALIDATION_RULES.get(key)
        if limits is not None:
            minimum, maximum = limits
            if not minimum <= number <= maximum:
                raise InputValidationError(
                    f"{config['prompt']} Doit être entre {minimum} et {maximum} "
                    f"(reçu {number})"
                )

        validated[key] = number

    return validated

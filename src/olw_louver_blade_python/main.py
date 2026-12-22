# main.py

import tkinter as tk
from tkinter import messagebox, ttk

from logic import Louver
from geometry import show_louver_3d
from ui import (
    DEFAULT_VALUES,
    SCHEMA,
    _to_bool,
    validate_and_sanitize,
    InputValidationError,
)


def main():
    root = tk.Tk()
    root.title("Persienne française — Saisie des paramètres")
    root.resizable(False, False)

    frame = ttk.Frame(root, padding=16)
    frame.grid(row=0, column=0, sticky="nsew")

    variables = {}

    for row, (key, config) in enumerate(SCHEMA.items()):
        ttk.Label(
            frame,
            text=config["prompt"],
            anchor="w",
            width=30,
        ).grid(row=row, column=0, padx=(0, 10), pady=4, sticky="w")

        default = DEFAULT_VALUES[key]

        if config["type"] == "bool":
            variable = tk.StringVar(
                value="Oui" if _to_bool(default) else "Non"
            )
            widget = ttk.Combobox(
                frame,
                textvariable=variable,
                values=("Oui", "Non"),
                state="readonly",
                width=18,
            )
        else:
            variable = tk.StringVar(value=str(default))
            widget = ttk.Entry(
                frame,
                textvariable=variable,
                width=21,
            )

        widget.grid(row=row, column=1, pady=4, sticky="ew")
        variables[key] = variable

    def valider():
        user_data = {
            key: variable.get()
            for key, variable in variables.items()
        }

        try:
            params = validate_and_sanitize(user_data)
            louver = Louver(params)
            show_louver_3d(root, louver)

        except (InputValidationError, ValueError, KeyError) as exc:
            messagebox.showerror(
                "Erreur",
                str(exc),
                parent=root,
            )

    boutons = ttk.Frame(frame)
    boutons.grid(
        row=len(SCHEMA),
        column=0,
        columnspan=2,
        pady=(14, 0),
        sticky="ew",
    )

    ttk.Button(
        boutons,
        text="Valider",
        command=valider,
    ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))

    ttk.Button(
        boutons,
        text="Quitter",
        command=root.destroy,
    ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(5, 0))

    root.mainloop()


if __name__ == "__main__":
    main()

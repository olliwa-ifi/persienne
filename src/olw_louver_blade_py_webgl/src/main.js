import {
  addHistoryEntry,
  clearResults,
  readFormValues,
  setError,
  setGenerateEnabled,
  setStatus,
  showResults,
} from "./ui.js";

import { clearViewer, updateViewer } from "./viewer3d.js";

const PARAMETER_LABELS = {
  origin_x: "Origine X",
  origin_y: "Origine Y",
  origin_z: "Origine Z",
  max_height: "Hauteur totale",
  blade_length: "Longueur des lames",
  blade_thickness: "Épaisseur des lames",
  blade_angle: "Angle des lames",
  overlap: "Recouvrement",
  stile_depth: "Profondeur des traverses",
  rail_height: "Hauteur des traverses",
  integrate_blades: "Intégrer les extrémités des lames",
};

async function loadPython() {
  const pyodide = await loadPyodide();

  for (const [url, target] of [
    ["./python/validation.py", "validation.py"],
    ["./python/logic.py", "logic.py"],
  ]) {
    const response = await fetch(url);

    if (!response.ok) {
      throw new Error(`Impossible de charger ${url}`);
    }

    pyodide.FS.writeFile(target, await response.text());
  }

  pyodide.runPython(`
import json
from validation import validate_and_sanitize
from logic import Louver

def calculate_from_json(raw_json):
    user_data = json.loads(raw_json)
    params = validate_and_sanitize(user_data)
    louver = Louver(params)
    return json.dumps(louver.to_dict())
`);

  return pyodide.globals.get("calculate_from_json");
}

async function start() {
  const form = document.querySelector("#louver-form");
  const clearButton = document.querySelector("#clear-button");
  const calculate = await loadPython();

  let previousValues = null;

  function getParameterChanges(values) {
    if (!previousValues) {
      return Object.entries(values).map(([name, value]) => ({
        label: PARAMETER_LABELS[name] ?? name,
        value: formatValue(name, value),
      }));
    }

    return Object.entries(values)
      .filter(([name, value]) => value !== previousValues[name])
      .map(([name, value]) => ({
        label: PARAMETER_LABELS[name] ?? name,
        value: formatValue(name, value),
      }));
  }

  function generatePreview() {
    setError("");

    const values = readFormValues(form);

    try {
      const input = JSON.stringify(values);
      const resultJson = calculate(input);
      const result = JSON.parse(resultJson);

      updateViewer(result);
      showResults(result);

      const changes = getParameterChanges(values);
      addHistoryEntry("Nouvel aperçu généré.", changes);

      previousValues = { ...values };
    } catch (error) {
      const message = error.message || String(error);
      setError(message);
      addHistoryEntry(`Échec du calcul : ${message}`);
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    generatePreview();
  });

  clearButton.addEventListener("click", () => {
    clearViewer();
    clearResults();
    setError("");
    addHistoryEntry("Aperçu précédent effacé.");

    generatePreview();
  });

  setStatus("Python WebAssembly est prêt.");
  setGenerateEnabled(true);

  form.requestSubmit();
}

function formatValue(name, value) {
  if (name === "integrate_blades") {
    return value ? "Oui" : "Non";
  }

  const units = {
    origin_x: "cm",
    origin_y: "cm",
    origin_z: "cm",
    max_height: "cm",
    blade_length: "cm",
    blade_thickness: "cm",
    blade_angle: "°",
    overlap: "cm",
    stile_depth: "cm",
    rail_height: "cm",
  };

  return `${value} ${units[name] ?? ""}`.trim();
}

start().catch((error) => {
  const message = error.message || String(error);
  setStatus("Le démarrage a échoué.");
  setError(message);
  addHistoryEntry(`Échec du démarrage : ${message}`);
});

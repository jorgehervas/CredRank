"""
volatility3/plugins/windows/credrank.py
────────────────────────────────────────────────────────────────────────────────
Plugin de Volatility 3 para ranking de credenciales en memoria.

Uso básico:
  vol -f volcado.raw windows.credrank \
      --strings-file strings.txt \
      --model-path C:\\ruta\\credential_engine \
      --top-k 100

Aceptar .raw directamente (solo Linux, requiere `strings` instalado):
  vol -f volcado.raw windows.credrank \
      --strings-file volcado.raw \
      --model-path C:\\ruta\\credential_engine

Seleccionar modelos concretos:
  --models passgpt roberta

Ensemble alternativo:
  --ensemble max

Guardar scores completos:
  --save-scores resultados.parquet
"""

import logging
import os
import sys
import time
from typing import Iterator, List, Optional

from volatility3.framework import interfaces, renderers
from volatility3.framework.configuration import requirements
from volatility3.framework.renderers import format_hints

vollog = logging.getLogger(__name__)


class CredRank(interfaces.plugins.PluginInterface):
    """
    Ranking de credenciales en memoria mediante modelos transformer.

    El plugin acepta un fichero de strings ya extraído (.txt) o un volcado
    crudo (.raw). Para volcados .raw en Linux extrae los strings
    automáticamente; en Windows es necesario pasar el .txt generado
    previamente con strings.exe (Sysinternals).

    Argumentos
    ----------
    --strings-file  : Ruta al .txt de strings o al .raw del volcado.
    --model-path    : Carpeta raíz con la subcarpeta 'models/' que contiene
                      los modelos fine-tuned (passgpt/, bert/, roberta/, canine/).
    --models        : Modelos a cargar, separados por comas.
                      Por defecto: passgpt,bert,roberta,canine
    --top-k         : Número de resultados a mostrar (default: 100).
    --min-score     : Score mínimo para incluir en resultados (default: 0.0).
    --ensemble      : Método de combinación de scores: "mean" o "max"
                      (default: mean).
    --save-scores   : Ruta opcional donde guardar el .parquet con todos los
                      scores individuales y heurísticas.
    """

    _required_framework_version = (2, 0, 0)
    _version = (2, 0, 0)

    # Modelos soportados — mismo orden que en scorer.py
    SUPPORTED_MODELS = ["passgpt", "bert", "roberta", "canine"]

    @classmethod
    def get_requirements(cls):
        return [
            requirements.StringRequirement(
                name="strings_file",
                description=(
                    "Ruta al fichero de strings (.txt) o al volcado crudo (.raw). "
                    "Si se pasa un .raw, en Linux se extraen los strings "
                    "automáticamente; en Windows hay que pasar el .txt generado "
                    "con strings.exe (Sysinternals)."
                ),
                optional=False,
            ),
            requirements.StringRequirement(
                name="model_path",
                description=(
                    "Ruta a la carpeta credential_engine que contiene la "
                    "subcarpeta 'models/' con los modelos fine-tuned."
                ),
                optional=False,
            ),
            requirements.StringRequirement(
                name="models",
                description=(
                    "Modelos a cargar, separados por comas. "
                    "Opciones: passgpt, bert, roberta, canine. "
                    "Por defecto se cargan los 4."
                ),
                default="passgpt,bert,roberta,canine",
                optional=True,
            ),
            requirements.IntRequirement(
                name="top_k",
                description="Número de resultados a mostrar (default: 100).",
                default=100,
                optional=True,
            ),
            requirements.StringRequirement(
                name="min_score",
                description="Score mínimo para incluir en resultados (default: 0.0).",
                default="0.0",
                optional=True,
            ),
            requirements.StringRequirement(
                name="ensemble",
                description=(
                    "Método de combinación de scores de los modelos: "
                    "'mean' (media) o 'max' (máximo). Default: mean."
                ),
                default="mean",
                optional=True,
            ),
            requirements.StringRequirement(
                name="save_scores",
                description=(
                    "Ruta opcional donde guardar el .parquet con todos los "
                    "scores por modelo, heurísticas y ensemble score. "
                    "Si la ruta termina en .csv se guarda en ese formato."
                ),
                default="",
                optional=True,
            ),
            # ── NUEVO ARGUMENTO AÑADIDO ────────────────────────────────
            requirements.IntRequirement(
                name="sample_ratio",
                description="Porcentaje (1-100) de strings candidatos a evaluar para depuración ágil.",
                default=100,
                optional=True,
            ),
        ]

    # ── run ────────────────────────────────────────────────────

    def run(self):
        return renderers.TreeGrid(
            [
                ("Rank",   int),
                ("Score",  float),
                ("String", str),
            ],
            self._generator(),
        )

    # ── _generator ─────────────────────────────────────────────

    def _generator(self) -> Iterator:
        t_inicio = time.time()

        # ── Leer configuración ────────────────────────────────
        strings_file = self.config["strings_file"]
        model_path   = self.config["model_path"]
        top_k        = self.config["top_k"]
        min_score    = float(self.config["min_score"])
        ensemble     = self.config["ensemble"].strip().lower()
        save_scores  = self.config.get("save_scores", "").strip()
        # Capturamos el porcentaje y lo transformamos a un float en escala [0.0, 1.0]
        sample_pct   = self.config.get("sample_ratio", 100)
        sample_ratio = float(sample_pct) / 100.0

        # Parsear modelos solicitados
        raw_models = self.config.get("models", "passgpt,bert,roberta,canine")
        model_keys: List[str] = [
            m.strip().lower()
            for m in raw_models.split(",")
            if m.strip()
        ]
        invalid = [m for m in model_keys if m not in self.SUPPORTED_MODELS]
        if invalid:
            vollog.error(
                f"Modelos no reconocidos: {invalid}. "
                f"Opciones válidas: {self.SUPPORTED_MODELS}"
            )
            return

        if ensemble not in ("mean", "max"):
            vollog.warning(
                f"Ensemble '{ensemble}' no reconocido — usando 'mean'."
            )
            ensemble = "mean"

        # ── 1. Cargar scorer ──────────────────────────────────
        print(f"\n[1/4] Cargando modelos: {model_keys} ...")
        engine_dir = os.path.dirname(os.path.abspath(model_path))
        sys.path.insert(0, engine_dir)

        # Forzar recarga por si el módulo está cacheado
        for mod in ["credential_engine", "credential_engine.scorer"]:
            sys.modules.pop(mod, None)

        try:
            from credential_engine.scorer import CredentialScorer
            scorer = CredentialScorer(
                model_path=model_path,
                model_keys=model_keys,
            )
            print("[1/4] ✓ Modelos cargados")
        except Exception as exc:
            vollog.error(f"Error cargando CredentialScorer: {exc}")
            return

        # ── 2. Resolver fichero de strings (.raw → .txt si necesario) ──
        print("[2/4] Preparando fichero de strings...")
        resolved_txt = self._resolve_input(strings_file)
        if not resolved_txt:
            return
        print(f"[2/4] ✓ Fichero listo: {resolved_txt}")

        # ── 3. Cargar y filtrar strings ────────────────────────
        print("[3/4] Filtrando strings...")
        from credential_engine.scorer import load_and_filter_dump
        strings = load_and_filter_dump(resolved_txt, sample_ratio=sample_ratio)

        if not strings:
            vollog.warning("No se encontraron strings válidos tras el filtrado.")
            return
        print(f"[3/4] ✓ {len(strings):,} strings listos para scoring")

        # ── 4. Scoring ────────────────────────────────────────
        print(f"[4/4] Calculando scores con ensemble='{ensemble}' "
              f"({len(strings):,} strings) ...")
        try:
            ranking, per_model = scorer.rank(
                texts=strings,
                top_k=top_k,
                ensemble=ensemble,
            )
        except Exception as exc:
            vollog.error(f"Error durante el scoring: {exc}")
            return
        print("[4/4] ✓ Scoring completado")

        # ── Guardar scores opcionales ─────────────────────────
        if save_scores:
            try:
                # Necesitamos el array combinado completo (no solo top_k)
                combined, per_model_full = scorer.score(strings, ensemble=ensemble)
                scorer.save_scores(
                    texts=strings,
                    per_model=per_model_full,
                    combined=combined,
                    output_path=save_scores,
                )
            except Exception as exc:
                vollog.warning(f"No se pudieron guardar los scores: {exc}")

        # ── Resultados ────────────────────────────────────────
        t_total = time.time() - t_inicio
        print(f"\n⏱  Tiempo total: {t_total:.1f} s ({t_total/60:.1f} min)")
        print(f"   Top {top_k} resultados con score ≥ {min_score}\n")

        for rank, (string, score) in enumerate(ranking, 1):
            if score >= min_score:
                yield (0, [rank, round(float(score), 4), string])

    # ── helpers ────────────────────────────────────────────────

    def _resolve_input(self, path: str) -> Optional[str]:
        """
        Resuelve el fichero de entrada:
          - .txt → lo devuelve tal cual.
          - .raw → intenta extraer strings (Linux) o avisa (Windows).

        Retorna la ruta al .txt listo para filtrar, o None si hay error.
        """
        if not os.path.exists(path):
            vollog.error(f"Fichero no encontrado: {path}")
            return None

        ext = os.path.splitext(path)[1].lower()

        if ext in (".txt", ""):
            return path

        if ext == ".raw":
            from credential_engine.scorer import extract_strings_from_raw
            output_txt = path.replace(".raw", "_strings.txt")
            result = extract_strings_from_raw(path, output_txt)
            if not result:
                vollog.error(
                    "No se pudo extraer strings del .raw. "
                    "En Windows usa strings.exe y pasa el .txt resultante."
                )
                return None
            return result

        # Extensión desconocida: intentar tratar como texto
        vollog.warning(
            f"Extensión '{ext}' no reconocida — se intentará tratar como .txt."
        )
        return path
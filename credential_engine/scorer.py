"""
credential_engine/scorer.py
────────────────────────────────────────────────────────────────────────────────
Motor de scoring de credenciales para el plugin CredRank de Volatility 3.

Cambios respecto a v1:
  - 4 modelos: passgpt, bert, roberta, canine  (configurables con --models)
  - Filtrado mejorado: blocklists más extensas, CamelCase, ratio ASCII/símbolos
  - freq_threshold bajado a 15 (era 50)
  - max_length subido a 35 (era 20)
  - Ensemble mean/max sobre los modelos cargados (sin XGBoost)
  - Guardado opcional de .parquet con scores individuales + heurísticas
  - Extracción de strings del .raw via subprocess (Linux) o aviso (Windows)
"""

import os
import re
import sys
import logging
import subprocess
import platform
import numpy as np
from collections import Counter
from typing import List, Tuple, Dict, Optional

logger = logging.getLogger(__name__)

try:
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    logger.warning("PyTorch/Transformers no disponible")

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False

# ═══════════════════════════════════════════════════════════════
#  LISTAS DE BLOQUEO
# ═══════════════════════════════════════════════════════════════

BLOCKLIST_SUBSTRINGS = [
    # Rutas y sistema Windows
    'C:\\', 'System32', '.dll', '.exe', '.sys', '.mui', '.log',
    'Microsoft', 'Windows', 'HKEY_', 'SOFTWARE\\',
    'AppData', 'Program Files', 'registry', 'kernel32', 'ntdll',
    'SYSTEM\\', 'CurrentVersion', 'RunOnce', '.lnk', '.tmp',
    # Web / red
    'http', 'www.', 'ftp://', 'mailto:',
    # Chromium / Mojom / IPC
    '.mojom', '.css', '.json', 'blink.', 'edge-hub', 'CrBrowser',
    'MessageHeader', 'PipeControl',
    # Nombres de clase / código
    'Handler', 'Validator', 'Exception', 'Controller',
    'Manager', 'Parser', 'Expression', 'Attribute',
    'Collection', 'Callback', 'Descriptor', 'Formatter',
    'Serializer', 'Dispatcher', 'Listener', 'Observer',
    # Fragmentos de scripts ofuscados
    'fromcharcode', 'parseint', 'outertext', 'documentelement',
    'currentdirectory', 'urldownload', 'shellexecute',
]

BLOCKLIST_PREFIXES = [
    '!#SCPT:', '!#SCRIPT:', '!#ALF:', '!#SLF:',
    '!#INTF:', '!#TEL:',
    'glyph', 'uni0', 'uni1', 'uni2', 'uni3',
    'scan_',
]

BLOCKLIST_EXACT = {
    'localhost', 'SYSTEM', 'Administrator', 'Everyone',
    'NULL', 'True', 'False', 'None', 'null', 'true', 'false',
    'object', 'string', 'return', 'function', 'undefined',
}

# ═══════════════════════════════════════════════════════════════
#  HEURÍSTICAS
# ═══════════════════════════════════════════════════════════════

def extract_heuristic_features(text: str) -> List[float]:
    """Devuelve 8 features heurísticas para un string."""
    n = len(text)
    if n == 0:
        return [0.0] * 8
    digits     = sum(c.isdigit()            for c in text) / n
    upper      = sum(c.isupper()            for c in text) / n
    lower      = sum(c.islower()            for c in text) / n
    special    = sum(c in '!@#$%^&*_-+=.'  for c in text) / n
    counts     = np.array(list(Counter(text).values()), dtype=float)
    probs      = counts / counts.sum()
    entropy    = -np.sum(probs * np.log2(probs + 1e-9))
    leet       = int(any(c in '@031!$'      for c in text))
    ends_digit = int(text[-1].isdigit())
    mixed      = int(
        any(c.isupper() for c in text) and
        any(c.islower() for c in text) and
        any(c.isdigit() for c in text)
    )
    return [digits, upper, lower, special, entropy, leet, ends_digit, mixed]


def _entropia(s: str) -> float:
    counts = np.array(list(Counter(s).values()), dtype=float)
    probs  = counts / counts.sum()
    return -np.sum(probs * np.log2(probs + 1e-9))


def es_candidato(s: str) -> bool:
    """Filtro heurístico completo. True → el string merece scoring."""
    if s in BLOCKLIST_EXACT:
        return False
    if any(s.startswith(p) for p in BLOCKLIST_PREFIXES):
        return False
    s_lower = s.lower()
    if any(p.lower() in s_lower for p in BLOCKLIST_SUBSTRINGS):
        return False
    # Solo letras minúsculas: texto natural
    if re.fullmatch(r'[a-z]{6,}', s):
        return False
    # GUIDs / hashes hex puros
    if re.fullmatch(r'[0-9a-fA-F\-]{6,}', s):
        return False
    # Solo dígitos
    if s.isdigit():
        return False
    # Espacios → texto natural
    if ' ' in s:
        return False
    # CamelCase / PascalCase sin dígitos ni símbolos (ej. "MemoryInfraValidator")
    if re.fullmatch(r'[A-Z][a-z]+(?:[A-Z][a-z]+){2,}', s):
        return False
    # Ratio ASCII imprimible < 85% → binario compilado
    printable = sum(32 <= ord(c) < 127 for c in s)
    if printable / len(s) < 0.85:
        return False
    # Símbolos excesivos > 40% → ruido de scripts
    simbolos = sum(not c.isalnum() for c in s)
    if simbolos / len(s) > 0.40:
        return False
    # Mínimo 2 tipos de caracteres
    tipos = sum([
        any(c.isupper() for c in s),
        any(c.islower() for c in s),
        any(c.isdigit() for c in s),
        any(c in '!@#$%^&*_-+=.' for c in s)
    ])
    return tipos >= 2


# ═══════════════════════════════════════════════════════════════
#  EXTRACCIÓN DE STRINGS DESDE .RAW
# ═══════════════════════════════════════════════════════════════

def extract_strings_from_raw(raw_path: str, output_txt: str) -> str:
    """
    Extrae strings ASCII + Unicode (UTF-16LE) de un volcado .raw usando
    el binario `strings` de Linux. En Windows emite un aviso y devuelve
    una ruta vacía.

    Parámetros
    ----------
    raw_path   : ruta al fichero .raw
    output_txt : ruta donde guardar el .txt combinado

    Retorna la ruta del .txt generado, o '' si falla.
    """
    if platform.system() == "Windows":
        logger.error(
            "Extracción automática desde .raw no disponible en Windows. "
            "Usa strings.exe (Sysinternals) para generar el .txt previamente:\n"
            "  strings.exe -a -n 6 volcado.raw > strings.txt\n"
            "  strings.exe -a -n 6 -u volcado.raw >> strings.txt\n"
            "Luego pasa el .txt al plugin con --strings-file."
        )
        return ""

    ascii_tmp  = output_txt.replace(".txt", "_ascii.txt")
    unicode_tmp = output_txt.replace(".txt", "_unicode.txt")

    try:
        print("[RAW] Extrayendo cadenas ASCII...")
        subprocess.run(
            ["strings", "-a", "-n", "6", raw_path],
            stdout=open(ascii_tmp, "w"), check=True
        )
        print("[RAW] Extrayendo cadenas Unicode (UTF-16LE)...")
        subprocess.run(
            ["strings", "-a", "-n", "6", "-el", raw_path],
            stdout=open(unicode_tmp, "w"), check=True
        )
        print("[RAW] Combinando ficheros...")
        with open(output_txt, "w", encoding="utf-8") as fout:
            for tmp in [ascii_tmp, unicode_tmp]:
                with open(tmp, "r", encoding="latin-1", errors="ignore") as fin:
                    fout.write(fin.read())
        # Limpieza de temporales
        for tmp in [ascii_tmp, unicode_tmp]:
            if os.path.exists(tmp):
                os.remove(tmp)
        print(f"[RAW] ✓ Strings extraídos → {output_txt}")
        return output_txt
    except FileNotFoundError:
        logger.error("Binario `strings` no encontrado. Instálalo con: apt install binutils")
        return ""
    except subprocess.CalledProcessError as e:
        logger.error(f"Error ejecutando strings: {e}")
        return ""


# ═══════════════════════════════════════════════════════════════
#  CARGA Y FILTRADO DEL VOLCADO
# ═══════════════════════════════════════════════════════════════

def load_and_filter_dump(
    path: str,
    entropy_threshold: float = 2.5,
    freq_threshold: int = 15,
    sample_ratio: float = 1.0,
) -> List[str]:
    """
    Carga un fichero de strings (.txt), aplica el pipeline de filtrado
    y devuelve la lista de candidatos a credencial.

    Pipeline:
      1. Carga con detección de encoding (utf-16 → latin-1 → utf-8)
      2. Longitud 6-35 caracteres
      3. [Opcional] Muestreo aleatorio
      4. Filtro de frecuencia (artefactos del SO que se repiten mucho)
      5. Deduplicación
      6. Filtro heurístico (es_candidato)
      7. Umbral de entropía de Shannon
    """
    import random

    # ── 1. Carga con detección de encoding ───────────────────────
    raw_lines = None
    for enc in ["utf-16", "latin-1", "utf-8"]:
        try:
            with open(path, "r", encoding=enc) as f:
                raw_lines = [l.strip() for l in f if 6 <= len(l.strip()) <= 35]
            print(f"[FILTRADO] Cargado con encoding: {enc}")
            break
        except (UnicodeError, UnicodeDecodeError):
            pass

    if raw_lines is None:
        with open(path, "r", encoding="latin-1", errors="ignore") as f:
            raw_lines = [l.strip() for l in f if 6 <= len(l.strip()) <= 35]
        print("[FILTRADO] Cargado con fallback latin-1 + errors=ignore")

    total_raw = len(raw_lines)

    # ── 2. Muestreo opcional ──────────────────────────────────────
    #if sample_ratio < 1.0:
     #   n_sample = int(total_raw * sample_ratio)
      #  raw_lines = random.sample(raw_lines, n_sample)
       # print(f"[FILTRADO] Muestreo {sample_ratio*100:.0f}%: "
        #      f"{total_raw:,} → {len(raw_lines):,} strings")

    # ── 3. Filtro de frecuencia (antes de deduplicar) ─────────────
    frecuencia = Counter(raw_lines)
    raw_lines  = [s for s in raw_lines if frecuencia[s] <= freq_threshold]
    tras_frecuencia = len(raw_lines)

    # ── 4. Deduplicar ─────────────────────────────────────────────
    unique = list(set(raw_lines))

    # ── 5. Filtro heurístico ──────────────────────────────────────
    candidatos = [s for s in unique if es_candidato(s)]

    # ── 6. Filtro entropía ────────────────────────────────────────
    filtrados = [s for s in candidatos if _entropia(s) > entropy_threshold]

    # ── NUEVO BLOQUE: MUESTREO DE DESARROLLO POST-FILTRADO ───────
    if 0.0 < sample_ratio < 1.0:
        n_final = int(len(filtrados) * sample_ratio)
        n_final = max(1, n_final) # Garantizar mínimo 1 string
        # Usamos una semilla constante para mantener la reproducibilidad científica del TFG
        random.seed(42)
        filtrados = random.sample(filtrados, n_final)
        print(f"[DESARROLLO] Submuestreo activo ({sample_ratio*100:.1f}%): evaluando solo {len(filtrados):,} candidatos.")
    # ─────────────────────────────────────────────────────────────

    print(f"\n[FILTRADO] Pipeline:")
    print(f"  Raw (longitud 6-35)       : {total_raw:>8,}")
    print(f"  Tras frecuencia ≤{freq_threshold:<3}       : {tras_frecuencia:>8,}  "
          f"({100*tras_frecuencia/max(total_raw,1):.1f}%)")
    print(f"  Tras deduplicar           : {len(unique):>8,}  "
          f"({100*len(unique)/max(total_raw,1):.1f}%)")
    print(f"  Tras heuristicos           : {len(candidatos):>8,}  "
          f"({100*len(candidatos)/max(total_raw,1):.1f}%)")
    print(f"  Candidatos Finales        : {len(filtrados):>8,}  "
          f"({100*len(filtrados)/max(total_raw,1):.1f}%)")
    print(f"\n  Reducción total: {total_raw:,} → {len(filtrados):,} strings\n")

    return filtrados


# ═══════════════════════════════════════════════════════════════
#  CREDENTIALSCORER
# ═══════════════════════════════════════════════════════════════

class CredentialScorer:
    """
    Carga los modelos transformer indicados y puntúa strings de memoria.

    Parámetros
    ----------
    model_path  : carpeta raíz que contiene la subcarpeta 'models/'
    model_keys  : lista de modelos a cargar, subconjunto de
                  ["passgpt", "bert", "roberta", "canine"]
                  Por defecto se cargan los 4.
    """

    SUPPORTED_MODELS = ["passgpt", "bert", "roberta", "canine"]

    def __init__(
        self,
        model_path: str,
        model_keys: Optional[List[str]] = None,
    ):
        self.model_path = model_path
        self.model_keys = model_keys or self.SUPPORTED_MODELS
        # Validar
        for k in self.model_keys:
            if k not in self.SUPPORTED_MODELS:
                raise ValueError(
                    f"Modelo desconocido: '{k}'. "
                    f"Opciones válidas: {self.SUPPORTED_MODELS}"
                )
        self.device = (
            torch.device("cuda" if torch.cuda.is_available() else "cpu")
            if TRANSFORMERS_AVAILABLE else None
        )
        self.models:     Dict = {}
        self.tokenizers: Dict = {}
        self._load_models()

    # ── Carga de modelos ────────────────────────────────────────

    def _load_models(self):
        if not TRANSFORMERS_AVAILABLE:
            logger.error("PyTorch/Transformers no disponible. No se pueden cargar modelos.")
            return

        models_dir = os.path.join(self.model_path, "models")
        for name in self.model_keys:
            path = os.path.join(models_dir, name)
            if not os.path.isdir(path):
                logger.warning(f"Modelo '{name}' no encontrado en {path} — se omite")
                continue
            logger.info(f"Cargando {name} desde {path}")
            tok = AutoTokenizer.from_pretrained(path)
            if tok.pad_token is None:
                tok.pad_token = tok.eos_token
            mdl = (
                AutoModelForSequenceClassification
                .from_pretrained(path)
                .to(self.device)
            )
            mdl.eval()
            self.tokenizers[name] = tok
            self.models[name]     = mdl
            print(f"  ✓ {name} cargado ({self.device})")

        if not self.models:
            logger.error("No se cargó ningún modelo. Revisa la ruta --model-path.")

    # ── Scoring por modelo ──────────────────────────────────────

    def _score_transformer(
        self,
        texts: List[str],
        model_name: str,
        batch_size: int = 64,
    ) -> np.ndarray:
        if model_name not in self.models:
            return np.zeros(len(texts))

        model     = self.models[model_name]
        tokenizer = self.tokenizers[model_name]
        scores    = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            enc   = tokenizer(
                batch,
                truncation=True,
                padding=True,
                max_length=35,
                return_tensors="pt",
            ).to(self.device)
            with torch.no_grad():
                logits = model(**enc).logits
                probs  = torch.softmax(logits, dim=-1)[:, 1]
            scores.extend(probs.cpu().numpy())

        return np.array(scores)

    # ── Scoring ensemble ────────────────────────────────────────

    def score(
        self,
        texts: List[str],
        ensemble: str = "mean",   # "mean" | "max"
    ) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
        """
        Devuelve (ensemble_scores, per_model_scores).

        ensemble_scores : array (N,) con el score combinado
        per_model_scores: dict {model_name: array (N,)}
        """
        per_model: Dict[str, np.ndarray] = {}
        for name in self.model_keys:
            if name in self.models:
                per_model[name] = self._score_transformer(texts, name)

        if not per_model:
            # Fallback: entropía normalizada
            heur = np.array([extract_heuristic_features(t) for t in texts])
            ent  = heur[:, 4]
            return ent / (ent.max() + 1e-9), {}

        stack = np.stack(list(per_model.values()), axis=0)  # (n_models, N)
        if ensemble == "max":
            combined = stack.max(axis=0)
        else:
            combined = stack.mean(axis=0)

        return combined, per_model

    # ── Ranking ─────────────────────────────────────────────────

    def rank(
        self,
        texts: List[str],
        top_k: int = 100,
        ensemble: str = "mean",
    ) -> Tuple[List[Tuple[str, float]], Dict[str, np.ndarray]]:
        """
        Devuelve (ranking, per_model_scores).

        ranking : lista de (string, ensemble_score) ordenada desc, top_k
        """
        if not texts:
            return [], {}
        combined, per_model = self.score(texts, ensemble=ensemble)
        ranked = sorted(
            zip(texts, combined),
            key=lambda x: x[1],
            reverse=True,
        )
        return ranked[:top_k], per_model

    # ── Guardado de resultados ──────────────────────────────────

    def save_scores(
        self,
        texts: List[str],
        per_model: Dict[str, np.ndarray],
        combined: np.ndarray,
        output_path: str,
    ):
        """
        Guarda los resultados. Soporta .parquet, .xlsx y .csv de fallback.
        """
        heur = np.array([extract_heuristic_features(s) for s in texts])
        heur_cols = [
            "ratio_digit", "ratio_upper", "ratio_lower", "ratio_symbol",
            "entropy", "has_leet", "ends_digit", "mixed_charset",
        ]

        data = {"string": texts}
        for name, scores in per_model.items():
            data[f"score_{name}"] = scores
        data["ensemble_score"] = combined

        # Forzamos la comprobación de pandas para formatos estructurados
        import importlib
        has_pd = importlib.util.find_spec("pandas") is not None

        if has_pd:
            import pandas as pd
            df = pd.DataFrame(data)
            df[heur_cols] = heur
            for model in per_model:
                df[f"rank_{model}"] = df[f"score_{model}"].rank(ascending=False, method="first")
            
            if per_model:
                df["avg_rank"] = df[[f"rank_{m}" for m in per_model]].mean(axis=1)
                df["min_rank"] = df[[f"rank_{m}" for m in per_model]].min(axis=1)

            # ── NUEVA LÓGICA DE DETECCIÓN DE FORMATO EXCEL ──────────────────
            if output_path.endswith(".xlsx"):
                try:
                    df.to_excel(output_path, index=False, engine="openpyxl")
                    print(f"[GUARDADO] Excel creado con éxito → {output_path} ({df.shape})")
                    return
                except Exception as e:
                    print(f"[ERROR] Falló escritura Excel ({e}). Pasando a CSV...")
                    output_path = output_path.replace(".xlsx", ".csv")
            # ────────────────────────────────────────────────────────────────

            try:
                if output_path.endswith(".parquet"):
                    df.to_parquet(output_path, index=False)
                    print(f"[GUARDADO] Parquet → {output_path}  ({df.shape})")
                else:
                    df.to_csv(output_path, index=False)
                    print(f"[GUARDADO] CSV via Pandas → {output_path}")
            except Exception as e:
                csv_path = output_path.replace(".parquet", "_fallback.csv").replace(".xlsx", "_fallback.csv")
                df.to_csv(csv_path, index=False)
                print(f"[GUARDADO] Fallo catastrófico ({e}), guardado como CSV → {csv_path}")
        else:
            # Fallback manual en texto plano sin pandas
            import csv
            csv_path = output_path.replace(".parquet", ".csv").replace(".xlsx", ".csv")
            fieldnames = ["string"] + [f"score_{m}" for m in per_model] + ["ensemble_score"] + heur_cols
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                for i, s in enumerate(texts):
                    row = {"string": s, "ensemble_score": combined[i]}
                    for name, scores in per_model.items():
                        row[f"score_{name}"] = scores[i]
                    for j, col in enumerate(heur_cols):
                        row[col] = heur[i, j]
                    writer.writerow(row)
            print(f"[GUARDADO] Fallback CSV manual (pandas no disponible) → {csv_path}")

    # ── Entrada desde fichero (compatibilidad con plugin) ────────

    def load_strings(self, path: str) -> List[str]:
        """Alias para load_and_filter_dump usado por el plugin."""
        return load_and_filter_dump(path)
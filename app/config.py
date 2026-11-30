import os
import json
from pathlib import Path
from typing import Literal, Optional
from pydantic import BaseModel, Field

# Base directories
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
STUDIES_DIR = BASE_DIR / "studies"
DATASET_DIR = BASE_DIR / "dataset"
THUMBNAILS_DIR = DATASET_DIR / "thumbnails"
EXT_DIR = BASE_DIR / "external_datasets"
CACHE_DIR = BASE_DIR / "cache"
CONFIG_DIR = BASE_DIR / "config"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)

DATASET_INDEX_FILE = DATASET_DIR / "dataset_index.json"
LLM_CONFIG_FILE = CONFIG_DIR / "llm_config.json"
INGESTION_CONFIG_FILE = CONFIG_DIR / "ingestion_config.json"
FOOTPRINTS_CACHE_DIR = CACHE_DIR / "footprints"
FOOTPRINTS_INDEX_FILE = CACHE_DIR / "footprints_index.json"

# KiCad 3D Footprint upstream CDN (Part-DB / KiCad official previews)
FOOTPRINTS_CDN_URL = os.environ.get(
    "FOOTPRINTS_CDN_URL",
    "https://raw.githubusercontent.com/Part-DB/kicad-footprint-images/master/previews_optimized"
)
FOOTPRINTS_CDN_FALLBACK = "https://cdn.jsdelivr.net/gh/Part-DB/kicad-footprint-images@master/previews_optimized"

# Optional legacy Part-DB URL from environment (fallback if set)
PARTDB_BASE_URL = os.environ.get("PARTDB_URL", "")

CLASSES_CONFIG_FILE = CONFIG_DIR / "classes.yaml"

DEFAULT_CLASS_NAMES = [
    "resistor",         # 0
    "capacitor",        # 1
    "inductor",         # 2
    "diode",            # 3
    "led",              # 4
    "transistor",       # 5
    "ic",               # 6
    "potentiometer",    # 7
    "switch_button",    # 8
    "relay",            # 9
    "connector",        # 10
    "display",          # 11
    "board_mcu_stick",  # 12
    "board_mini_stamp", # 13
    "board_standard",   # 14
    "board_module",     # 15
    "oscillator",       # 16
    "motor_actuator",   # 17
    "speaker_buzzer",   # 18
    "other"             # 19
]

def load_class_names() -> list[str]:
    """Laedt Klassennamen dynamisch aus config/classes.yaml oder liefert Standard-Klassen."""
    if CLASSES_CONFIG_FILE.exists():
        try:
            import yaml
            with open(CLASSES_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                if isinstance(data, dict) and "names" in data:
                    names_data = data["names"]
                    if isinstance(names_data, dict):
                        sorted_items = sorted(names_data.items(), key=lambda x: int(x[0]))
                        return [str(v).split("#")[0].strip() for _, v in sorted_items]
                    elif isinstance(names_data, list):
                        return [str(v).split("#")[0].strip() for v in names_data]
        except Exception as e:
            print(f"[Config] Fehler beim Laden von classes.yaml: {e}")
    return list(DEFAULT_CLASS_NAMES)

CLASS_NAMES = load_class_names()
CLASS_TO_ID = {name: idx for idx, name in enumerate(CLASS_NAMES)}

def reload_class_names() -> list[str]:
    global CLASS_NAMES, CLASS_TO_ID
    CLASS_NAMES = load_class_names()
    CLASS_TO_ID = {name: idx for idx, name in enumerate(CLASS_NAMES)}
    return CLASS_NAMES

# Pydantic Schemas
class DetectedComponent(BaseModel):
    label: str = Field(default="other", description="Component category")
    ymin: float = Field(default=0.0, description="Normalized top edge [0.0 - 1.0]")
    xmin: float = Field(default=0.0, description="Normalized left edge [0.0 - 1.0]")
    ymax: float = Field(default=1.0, description="Normalized bottom edge [0.0 - 1.0]")
    xmax: float = Field(default=1.0, description="Normalized right edge [0.0 - 1.0]")
    confidence: Optional[float] = Field(default=0.95, description="Confidence score")
    part_marking: Optional[str] = Field(default=None, description="Component marking (OCR)")
    ic_subgroup: Optional[str] = Field(default=None, description="IC subtype: 'logic', 'analog', 'mcu', 'special'")
    footprint: Optional[str] = Field(default=None, description="Part-DB footprint")
    footprint_path: Optional[str] = Field(default=None, description="Footprint SVG path")

class AutoLabelRequest(BaseModel):
    image_base64: str
    provider: Optional[Literal['gemini', 'openai', 'lmstudio', 'ollama']] = None
    model_name: Optional[str] = None
    # api_key is optional for backward compatibility, but server keys take precedence
    api_key: Optional[str] = None
    openai_url: Optional[str] = None
    ollama_url: Optional[str] = None
    lmstudio_url: Optional[str] = None
    custom_prompt: Optional[str] = None
    detect_footprint: Optional[bool] = True
    detect_part_marking: Optional[bool] = True
    detect_ic_subgroup: Optional[bool] = True

class AutoLabelResponse(BaseModel):
    components: list[DetectedComponent]
    provider: str
    model: str
    latency_ms: int
    suggested_split: Optional[str] = "train"
    suggested_split_reason: Optional[str] = None
    suggested_split_code: Optional[str] = None
    suggested_split_params: Optional[dict] = None
    prompt_tokens: Optional[int] = 0
    completion_tokens: Optional[int] = 0
    total_tokens: Optional[int] = 0
    token_details: Optional[dict] = None

class SaveSampleRequest(BaseModel):
    image_base64: str
    boxes: list[DetectedComponent]
    split: Literal['train', 'val'] = 'train'
    dataset_name: Optional[str] = 'workshop_dataset'
    tags: Optional[list[str]] = None

class DatasetStatsResponse(BaseModel):
    train_images: int
    val_images: int
    total_annotations: int
    class_counts: dict[str, int]
    classes: list[str]
    unreviewed_count: int = 0

class LLMSettingsUpdate(BaseModel):
    gemini_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    provider: Optional[str] = None
    default_provider: Optional[str] = None
    model: Optional[str] = None
    default_model: Optional[str] = None
    gemini_model: Optional[str] = None
    openai_model: Optional[str] = None
    ollama_model: Optional[str] = None
    custom_url: Optional[str] = None
    openai_url: Optional[str] = None
    ollama_url: Optional[str] = None
    lmstudio_url: Optional[str] = None
    options: Optional[dict] = None

class IngestionSettingsUpdate(BaseModel):
    quiet_period_sec: Optional[float] = None
    max_wait_sec: Optional[float] = None
    stability_delay_sec: Optional[float] = None
    auto_label_enabled: Optional[bool] = None
    default_split: Optional[str] = None
    default_tags: Optional[list[str]] = None
    detect_footprint: Optional[bool] = None
    detect_part_marking: Optional[bool] = None
    detect_ic_subgroup: Optional[bool] = None

# Server-side Ingestion Configuration Storage
def load_ingestion_config() -> dict:
    default_config = {
        "quiet_period_sec": float(os.environ.get("INGESTION_QUIET_PERIOD_SEC", "300.0")),
        "max_wait_sec": float(os.environ.get("INGESTION_MAX_WAIT_SEC", "900.0")),
        "stability_delay_sec": float(os.environ.get("FILE_STABILITY_DELAY_SEC", "10.0")),
        "auto_label_enabled": True,
        "default_split": "train",
        "default_tags": [t.strip() for t in os.environ.get("DEFAULT_TAGS", "needs-review,watch-import").split(",") if t.strip()],
        "detect_footprint": True,
        "detect_part_marking": True,
        "detect_ic_subgroup": True
    }
    if INGESTION_CONFIG_FILE.exists():
        try:
            saved = json.loads(INGESTION_CONFIG_FILE.read_text(encoding="utf-8"))
            for k, v in saved.items():
                if v is not None:
                    default_config[k] = v
        except Exception as e:
            print(f"Warning: could not read ingestion_config.json: {e}", flush=True)
    return default_config

def save_ingestion_config(updates: dict) -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    current = load_ingestion_config()
    for k, v in updates.items():
        if v is not None:
            current[k] = v
    try:
        temp_file = INGESTION_CONFIG_FILE.with_suffix(".tmp")
        temp_file.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
        temp_file.replace(INGESTION_CONFIG_FILE)
    except Exception as e:
        print(f"Error saving ingestion_config.json: {e}", flush=True)
        raise IOError(f"Konnte ingestion_config.json auf dem Server nicht schreiben ({e}).") from e
    return current

# Server-side LLM Configuration Storage
def load_llm_config() -> dict:
    config = {
        "gemini_api_key": os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "",
        "openai_api_key": os.environ.get("OPENAI_API_KEY") or "",
        "default_provider": os.environ.get("DEFAULT_LLM_PROVIDER") or "gemini",
        "default_model": os.environ.get("DEFAULT_LLM_MODEL") or "gemini-2.0-flash",
        "gemini_model": os.environ.get("GEMINI_MODEL") or "gemini-2.0-flash",
        "openai_model": os.environ.get("OPENAI_MODEL") or "qwen2-vl-7b-instruct",
        "ollama_model": os.environ.get("OLLAMA_MODEL") or "qwen2-vl",
        "openai_url": os.environ.get("OPENAI_URL") or "http://host.docker.internal:1234/v1",
        "ollama_url": os.environ.get("OLLAMA_URL") or "http://host.docker.internal:11434/v1",
        "lmstudio_url": os.environ.get("LMSTUDIO_URL") or "http://host.docker.internal:1234/v1"
    }
    if LLM_CONFIG_FILE.exists():
        try:
            saved = json.loads(LLM_CONFIG_FILE.read_text(encoding="utf-8"))
            for k, v in saved.items():
                if v is not None and str(v).strip():
                    config[k] = v
        except Exception as e:
            print(f"Warning: could not read llm_config.json: {e}", flush=True)
    return config

def save_llm_config(updates: dict) -> dict:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    current = load_llm_config()
    for k, v in updates.items():
        if v is not None:
            current[k] = v
    try:
        temp_file = LLM_CONFIG_FILE.with_suffix(".tmp")
        temp_file.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
        temp_file.replace(LLM_CONFIG_FILE)
    except Exception as e:
        print(f"Error saving llm_config.json: {e}", flush=True)
        raise IOError(f"Konnte llm_config.json auf dem Server nicht schreiben ({e}). Bitte Verzeichnisrechte auf {CONFIG_DIR} prüfen.") from e
    return current

def get_llm_public_settings() -> dict:
    cfg = load_llm_config()
    return {
        "has_gemini_key": bool(cfg.get("gemini_api_key", "").strip()),
        "has_openai_key": bool(cfg.get("openai_api_key", "").strip()),
        "default_provider": cfg.get("default_provider", "gemini"),
        "default_model": cfg.get("default_model", "gemini-2.0-flash"),
        "gemini_model": cfg.get("gemini_model", "gemini-2.0-flash"),
        "openai_model": cfg.get("openai_model", "qwen2-vl-7b-instruct"),
        "ollama_model": cfg.get("ollama_model", "qwen2-vl"),
        "openai_url": cfg.get("openai_url", "http://host.docker.internal:1234/v1"),
        "ollama_url": cfg.get("ollama_url", "http://host.docker.internal:11434/v1"),
        "lmstudio_url": cfg.get("lmstudio_url", "http://host.docker.internal:1234/v1")
    }

def get_api_key_for_provider(provider: str) -> Optional[str]:
    cfg = load_llm_config()
    if provider == "gemini":
        key = cfg.get("gemini_api_key", "").strip()
        return key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    elif provider in ("openai", "lmstudio"):
        key = cfg.get("openai_api_key", "").strip()
        return key or os.environ.get("OPENAI_API_KEY")
    return None

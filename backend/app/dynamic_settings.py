
import json
import os
from typing import Dict, Any

SETTINGS_FILE = "settings.json"

class DynamicSettings:
    @staticmethod
    def _default_settings() -> Dict[str, Any]:
        return {
            "day_mode": os.getenv("DAY_MODE", "false").lower() == "true",
            "morning_shield_enabled": False,
            "execution_experiments": {},
            "ml_active_mode": False,
            "ml_v2_active_mode": False,
        }

    @staticmethod
    def _load_settings() -> Dict[str, Any]:
        if not os.path.exists(SETTINGS_FILE):
            # Default State if file missing
            return DynamicSettings._default_settings()
        try:
            with open(SETTINGS_FILE, "r") as f:
                loaded = json.load(f)
                if not isinstance(loaded, dict):
                    return DynamicSettings._default_settings()
                merged = DynamicSettings._default_settings()
                merged.update(loaded)
                if not isinstance(merged.get("execution_experiments"), dict):
                    merged["execution_experiments"] = {}
                return merged
        except Exception:
            return DynamicSettings._default_settings()

    @staticmethod
    def _save_settings(settings: Dict[str, Any]):
        with open(SETTINGS_FILE, "w") as f:
            json.dump(settings, f, indent=4)

    @classmethod
    def get_day_mode(cls) -> bool:
        """
        Reads the DAY_MODE status. 
        Priority: 
        1. JSON Dynamic Settings
        2. Environment Variable (.env)
        """
        settings = cls._load_settings()
        # Ensure we return a boolean. If key missing, fallback to env.
        if "day_mode" in settings:
            return bool(settings["day_mode"])
        
        # Fallback to env default
        return os.getenv("DAY_MODE", "false").lower() == "true"

    @classmethod
    def set_day_mode(cls, enabled: bool):
        settings = cls._load_settings()
        settings["day_mode"] = enabled
        cls._save_settings(settings)

    @classmethod
    def get_morning_shield_enabled(cls) -> bool:
        settings = cls._load_settings()
        if "morning_shield_enabled" in settings:
            return bool(settings["morning_shield_enabled"])
        return False

    @classmethod
    def set_morning_shield_enabled(cls, enabled: bool):
        settings = cls._load_settings()
        settings["morning_shield_enabled"] = enabled
        cls._save_settings(settings)

    @classmethod
    def get_ml_active_mode(cls) -> bool:
        settings = cls._load_settings()
        if "ml_active_mode" in settings:
            return bool(settings["ml_active_mode"])
        return False

    @classmethod
    def set_ml_active_mode(cls, enabled: bool):
        settings = cls._load_settings()
        settings["ml_active_mode"] = enabled
        cls._save_settings(settings)

    @classmethod
    def get_ml_v2_active_mode(cls) -> bool:
        """Punto 5 (2026-07-07): reservado para el futuro. Inerte — no se
        conecta a ningún bloqueo de ejecución todavía."""
        settings = cls._load_settings()
        if "ml_v2_active_mode" in settings:
            return bool(settings["ml_v2_active_mode"])
        return False

    @classmethod
    def set_ml_v2_active_mode(cls, enabled: bool):
        settings = cls._load_settings()
        settings["ml_v2_active_mode"] = enabled
        cls._save_settings(settings)

    @classmethod
    def get_execution_experiments(cls) -> Dict[str, Any]:
        settings = cls._load_settings()
        value = settings.get("execution_experiments", {})
        return value if isinstance(value, dict) else {}

    @classmethod
    def set_execution_experiments(cls, updates: Dict[str, Any]):
        settings = cls._load_settings()
        current = settings.get("execution_experiments", {})
        if not isinstance(current, dict):
            current = {}
        current.update(updates or {})
        settings["execution_experiments"] = current
        cls._save_settings(settings)

# Initialization check
if not os.path.exists(SETTINGS_FILE):
    # Initialize with current ENV state so we don't start disconnected
    initial_state = os.getenv("DAY_MODE", "false").lower() == "true"
    DynamicSettings.set_day_mode(initial_state)

import os
import pickle
import pandas as pd

# Punto 5 (2026-07-07): motor paralelo a ml_engine.py (v1), que queda intacto.
# Modelo entrenado solo sobre execution_type='SWING_MODE' con las features
# validadas en tools/analyze_hard_filters_predictive_value.py (RSI direccional,
# distancia % a VWAP, hora UTC) — ver tools/ml_train_model_v2.py.
MODEL_PATH_V2 = "models/entry_score_model_v2.pkl"


class MLEngineV2:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MLEngineV2, cls).__new__(cls)
            cls._instance.model = None
            cls._instance.feature_columns = None
            cls._instance._load_model()
        return cls._instance

    def _load_model(self):
        try:
            if os.path.exists(MODEL_PATH_V2):
                with open(MODEL_PATH_V2, 'rb') as f:
                    self.model = pickle.load(f)

                if hasattr(self.model, "feature_names_in_"):
                    self.feature_columns = list(self.model.feature_names_in_)
                else:
                    print("⚠️ [ML ENGINE v2] El modelo cargado no tiene 'feature_names_in_'.")

                print(f"✅ [ML ENGINE v2] Modelo predictivo cargado exitosamente de {MODEL_PATH_V2}")
            else:
                print(f"⚠️ [ML ENGINE v2] Archivo de modelo no encontrado en {MODEL_PATH_V2}. Shadow v2 inactivo.")
        except Exception as e:
            print(f"❌ [ML ENGINE v2] Error cargando el modelo: {e}")

    def predict_v2(self, features: dict):
        """
        features: dict genérico (ej. v2_features de worker_bot.py) — no se fija
        una firma por argumento como en v1 para no tener que tocar el call site
        cada vez que cambie el set de features entrenado.
        Devuelve probabilidad (0.0-1.0) de éxito, o None si el modelo no está
        cargado o falla la predicción (nunca lanza excepción hacia el llamador).
        """
        if self.model is None or self.feature_columns is None:
            return None

        try:
            df_input = pd.DataFrame([features])

            for col in self.feature_columns:
                if col not in df_input.columns:
                    df_input[col] = 0.0

            df_input = df_input[self.feature_columns].fillna(0.0)

            proba = self.model.predict_proba(df_input)
            return float(proba[0][1])
        except Exception as e:
            print(f"❌ [ML ENGINE v2] Error en la predicción en vivo: {e}")
            return None


ml_engine_v2 = MLEngineV2()

import os
import pickle
import pandas as pd
import numpy as np

# Ruta al modelo entrenado (relativa al directorio raíz del proyecto)
MODEL_PATH = "models/xgboost_model_v1.pkl"

class MLEngine:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MLEngine, cls).__new__(cls)
            cls._instance.model = None
            cls._instance.feature_columns = None
            cls._instance._load_model()
        return cls._instance

    def _load_model(self):
        try:
            if os.path.exists(MODEL_PATH):
                with open(MODEL_PATH, 'rb') as f:
                    self.model = pickle.load(f)
                
                # Asumimos que el modelo es de scikit-learn (RandomForest)
                # y necesitamos saber las columnas exactas que usó.
                # Como guardamos un modelo sklearn, las columnas están en self.model.feature_names_in_
                if hasattr(self.model, "feature_names_in_"):
                    self.feature_columns = list(self.model.feature_names_in_)
                else:
                    print("⚠️ [ML ENGINE] El modelo cargado no tiene la propiedad 'feature_names_in_'.")
                
                print(f"✅ [ML ENGINE] Modelo predictivo cargado exitosamente de {MODEL_PATH}")
            else:
                print(f"⚠️ [ML ENGINE] Archivo de modelo no encontrado en {MODEL_PATH}. El bot correrá sin IA predictiva.")
        except Exception as e:
            print(f"❌ [ML ENGINE] Error cargando el modelo: {e}")

    def predict_success(self, scores_dict, rsi_14, ema_9, ema_21, ema_200, current_price):
        """
        Recibe las variables en vivo y devuelve la probabilidad (0.0 a 1.0) de que sea TP_HIT.
        """
        if self.model is None or self.feature_columns is None:
            return None
            
        try:
            # Construir el diccionario con exactamente los nombres de las features
            features = {
                'RSI_14': rsi_14,
                'EMA_9': ema_9,
                'EMA_21': ema_21,
                'EMA_200': ema_200,
                'signal_close_price': current_price
            }
            
            # Incorporar los scores
            # scores_dict tiene formato {"Macro Trend": 1.5, "FVG Tap": 2.0}
            # Las columnas del modelo son "score_macro_trend", "score_fvg_tap"
            for k, v in scores_dict.items():
                col_name = f"score_{k.replace(' ', '_').lower()}"
                features[col_name] = v
                
            # Crear un dataframe con 1 fila asegurando que tenga exactamente
            # las mismas columnas que el modelo entrenado (rellenando faltantes con 0)
            df_input = pd.DataFrame([features])
            
            for col in self.feature_columns:
                if col not in df_input.columns:
                    df_input[col] = 0.0
                    
            df_input = df_input[self.feature_columns] # Reordenar y filtrar
            
            # Predecir (predict_proba devuelve array de probabilidades [prob_0, prob_1])
            proba = self.model.predict_proba(df_input)
            prob_success = float(proba[0][1]) # Probabilidad de la clase 1 (TP_HIT)
            
            return prob_success
            
        except Exception as e:
            print(f"❌ [ML ENGINE] Error en la predicción en vivo: {e}")
            return None

# Instancia global para ser importada
ml_engine = MLEngine()

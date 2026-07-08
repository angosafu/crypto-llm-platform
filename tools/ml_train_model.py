import os
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, roc_auc_score
import pickle

DATA_PATH = "data/ml_dataset.csv"
MODEL_DIR = "models"
MODEL_PATH = os.path.join(MODEL_DIR, "xgboost_model_v1.pkl")

def train_model():
    if not os.path.exists(DATA_PATH):
        print(f"Error: Dataset no encontrado en {DATA_PATH}")
        return

    print("Cargando dataset...")
    df = pd.read_csv(DATA_PATH)
    
    if len(df) == 0:
        print("El dataset está vacío.")
        return

    print(f"Total registros cargados: {len(df)}")

    # Identificar las variables de entrada (Features)
    # Seleccionamos todos los scores y los indicadores brutos
    feature_cols = [c for c in df.columns if c.startswith('score_')]
    feature_cols += ['RSI_14', 'EMA_9', 'EMA_21', 'EMA_200', 'signal_close_price']
    
    # Algunas filas podrían no tener indicadores si estaban al inicio de la serie (NaNs)
    # Rellenamos NaNs para XGBoost, aunque XGBoost puede manejar NaNs nativamente
    X = df[feature_cols].copy()
    y = df['target_success'].copy()

    # Split: 80% entrenamiento, 20% prueba
    # Usamos orden cronológico para no espiar al futuro si tuviéramos las fechas precisas
    # Dado que los datos pueden estar mezclados, haremos un split random por simplicidad
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    print(f"Entrenando con {len(X_train)} ejemplos. Evaluando con {len(X_test)} ejemplos.")

    # Inicializar y entrenar RandomForest Classifier
    print("Entrenando modelo RandomForest (ML)...")
    from sklearn.ensemble import RandomForestClassifier
    model = RandomForestClassifier(
        n_estimators=150,
        max_depth=5,
        random_state=42
    )
    
    model.fit(X_train, y_train)
    
    # Predicciones
    y_pred = model.predict(X_test)
    y_pred_proba = model.predict_proba(X_test)[:, 1]

    # Evaluación
    print("\n" + "="*50)
    print("RESULTADOS DE LA EVALUACIÓN DEL MODELO")
    print("="*50)
    
    acc = accuracy_score(y_test, y_pred)
    auc = roc_auc_score(y_test, y_pred_proba)
    print(f"Accuracy (Precisión Global): {acc:.4f}")
    print(f"ROC AUC (Capacidad de Discriminación): {auc:.4f}\n")
    
    print("Reporte de Clasificación (0 = SL_HIT, 1 = TP_HIT):")
    print(classification_report(y_test, y_pred))

    # Importancia de las variables
    print("\n" + "="*50)
    print("TOP 10 INDICADORES MÁS IMPORTANTES (Feature Importance)")
    print("="*50)
    
    importances = pd.DataFrame({
        'Feature': feature_cols,
        'Importance': model.feature_importances_
    }).sort_values(by='Importance', ascending=False)
    
    for i, row in importances.head(10).iterrows():
        print(f"{row['Feature']:>25} : {row['Importance']:.4f}")

    # Simulación de Backtest Predictivo
    print("\n" + "="*50)
    print("SIMULACIÓN: ¿Qué pasaría si el bot solo tomara operaciones altamente seguras?")
    print("="*50)
    
    threshold = 0.65 # Solo operar si ML da > 65% de probabilidad
    
    df_test = X_test.copy()
    df_test['Actual'] = y_test
    df_test['Predicted_Proba'] = y_pred_proba
    
    total_trades_test = len(df_test)
    original_wins = df_test['Actual'].sum()
    original_win_rate = original_wins / total_trades_test
    
    filtered_trades = df_test[df_test['Predicted_Proba'] >= threshold]
    new_wins = filtered_trades['Actual'].sum()
    new_win_rate = new_wins / len(filtered_trades) if len(filtered_trades) > 0 else 0
    
    print(f"Win Rate Original en el Test Set : {original_win_rate*100:.1f}% ({original_wins}/{total_trades_test} trades)")
    print(f"Win Rate usando filtro ML >{int(threshold*100)}%: {new_win_rate*100:.1f}% ({new_wins}/{len(filtered_trades)} trades)")
    
    if new_win_rate > original_win_rate:
        print(f"\n¡ÉXITO! El filtro de ML mejoró el Win Rate en {(new_win_rate - original_win_rate)*100:.1f} puntos porcentuales,")
        print(f"descartando {total_trades_test - len(filtered_trades)} operaciones dudosas.")
    
    # Guardar modelo
    os.makedirs(MODEL_DIR, exist_ok=True)
    with open(MODEL_PATH, 'wb') as f:
        pickle.dump(model, f)
    
    print(f"\nModelo RandomForest empaquetado y guardado exitosamente en: {MODEL_PATH}")
    print("Listo para ser utilizado en el motor de ejecución en vivo (Fase 3).")

if __name__ == "__main__":
    train_model()

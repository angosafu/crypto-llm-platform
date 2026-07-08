"""
Punto 5 (2026-07-07): entrenamiento del módulo predictivo v2.

Paralelo a tools/ml_train_model.py, que queda congelado (v1 sigue
reproducible tal cual). Corrige el sesgo de mirar al futuro que el propio
comentario de ml_train_model.py reconocía pero no arreglaba: split
CRONOLÓGICO (por entry_time), no aleatorio.

Modelo por defecto: LogisticRegression sobre las 3 features validadas
(rsi_directional, dist_vwap_pct, hour_risk_flag) — con n=502 y pocas
features, evita el riesgo de sobreajuste de otro RandomForest de 150
árboles. Usar --model rf para comparar con un RandomForest chico.

Guarda en models/entry_score_model_v2.pkl (nunca sobreescribe
models/xgboost_model_v1.pkl).
"""
import argparse
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, roc_auc_score
import pickle

DATA_PATH = "data/ml_dataset_v2.csv"
MODEL_PATH = "models/entry_score_model_v2.pkl"
FEATURE_COLS = ["rsi_directional", "dist_vwap_pct", "hour_risk_flag"]


def walk_forward_auc(df, feature_cols, n_folds=4, model_kind="logreg"):
    """Chequeo de estabilidad (no de selección de modelo): AUC en folds
    expansivos ordenados por tiempo. Con pocas filas, reporta variación
    entre folds en vez de tratar un solo split como verdad absoluta."""
    n = len(df)
    fold_size = n // (n_folds + 1)
    aucs = []
    for i in range(1, n_folds + 1):
        train_end = fold_size * i
        test_end = fold_size * (i + 1)
        train = df.iloc[:train_end]
        test = df.iloc[train_end:test_end]
        if len(test) < 10 or train["target_success"].nunique() < 2:
            continue
        model = _build_model(model_kind)
        model.fit(train[feature_cols], train["target_success"])
        proba = model.predict_proba(test[feature_cols])[:, 1]
        if test["target_success"].nunique() < 2:
            continue
        aucs.append(roc_auc_score(test["target_success"], proba))
    return aucs


def _build_model(kind):
    if kind == "rf":
        return RandomForestClassifier(n_estimators=50, max_depth=3, random_state=42)
    return LogisticRegression(max_iter=1000)


def train_model_v2(model_kind="logreg"):
    df = pd.read_csv(DATA_PATH)
    print(f"Total registros cargados: {len(df)}")

    df = df.dropna(subset=FEATURE_COLS + ["target_success"])
    print(f"Registros con features completas: {len(df)}")

    df["entry_time"] = pd.to_datetime(df["entry_time"])
    df = df.sort_values("entry_time").reset_index(drop=True)

    split_idx = int(len(df) * 0.8)
    train_df = df.iloc[:split_idx]
    test_df = df.iloc[split_idx:]
    print(f"Split cronológico: {len(train_df)} train (hasta {train_df['entry_time'].max()}) "
          f"/ {len(test_df)} test (desde {test_df['entry_time'].min()})")

    model = _build_model(model_kind)
    model.fit(train_df[FEATURE_COLS], train_df["target_success"])

    train_proba = model.predict_proba(train_df[FEATURE_COLS])[:, 1]
    test_proba = model.predict_proba(test_df[FEATURE_COLS])[:, 1]

    print("\n" + "=" * 50)
    print(f"RESULTADOS ({model_kind}) — split cronológico")
    print("=" * 50)
    print(f"AUC train: {roc_auc_score(train_df['target_success'], train_proba):.4f}")
    print(f"AUC test:  {roc_auc_score(test_df['target_success'], test_proba):.4f}")
    print("\nReporte de clasificación en test (0=SL_HIT, 1=TP_HIT):")
    print(classification_report(test_df["target_success"], (test_proba >= 0.5).astype(int)))

    if model_kind == "logreg":
        print("Coeficientes (log-odds) por feature:")
        for feat, coef in zip(FEATURE_COLS, model.coef_[0]):
            print(f"  {feat:20s}: {coef:+.4f}")
    else:
        print("Feature importances:")
        for feat, imp in zip(FEATURE_COLS, model.feature_importances_):
            print(f"  {feat:20s}: {imp:.4f}")

    print("\n" + "=" * 50)
    print("WIN RATE POR UMBRAL (test set)")
    print("=" * 50)
    for threshold in (0.55, 0.60, 0.65):
        mask = test_proba >= threshold
        n_sel = mask.sum()
        if n_sel > 0:
            wr = test_df["target_success"][mask].mean() * 100
            print(f"  umbral {threshold}: n={n_sel:3d}  win_rate={wr:.1f}%")
        else:
            print(f"  umbral {threshold}: n=0 (ningún trade supera este umbral)")

    print("\n" + "=" * 50)
    print("WALK-FORWARD (chequeo de estabilidad, no de selección)")
    print("=" * 50)
    aucs = walk_forward_auc(df, FEATURE_COLS, model_kind=model_kind)
    if aucs:
        print(f"AUC por fold: {[round(a, 3) for a in aucs]}")
        print(f"Media: {sum(aucs)/len(aucs):.4f}  (rango {min(aucs):.3f}-{max(aucs):.3f})")
    else:
        print("No hay suficientes folds con ambas clases presentes para reportar.")

    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)
    print(f"\nModelo guardado en {MODEL_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=["logreg", "rf"], default="logreg")
    args = parser.parse_args()
    train_model_v2(model_kind=args.model)

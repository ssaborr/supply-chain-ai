import pandas as pd
import numpy as np
import pickle
import os
from sklearn.model_selection import train_test_split, GridSearchCV, StratifiedKFold, cross_val_predict
from lightgbm import LGBMClassifier
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix
from pymongo import MongoClient

# Features known at order-ingestion time.  ``delay_delta`` (real shipment minus
# scheduled shipment) and ``Order Status`` are outcomes and are deliberately
# excluded: using them at ingestion time is target leakage.
ANOMALY_COLS = ['Order Item Quantity', 'Sales', 'profit_margin', 'discount_ratio']

MODEL_PATH = r"c:\Users\Sabor\Desktop\project\processed_data\lgb_anomaly_model.pkl"
RAW_PATH = r"c:\Users\Sabor\Desktop\project\processed_data\anomaly_features_raw.csv"


def _records_from_mongo(anomaly_cols):
    client = MongoClient('mongodb://localhost:27017', serverSelectionTimeoutMS=2000)
    try:
        db = client['smart_supply_chain']
        products = list(db["products"].find())
        orders = list(db["sales_orders"].find())
    finally:
        client.close()

    if not products or not orders:
        return None

    products_map = {int(p["sku"]): p for p in products}
    records = []
    for doc in orders:
        lines = doc.get("order_lines", [])
        if not lines:
            continue

        total_quantity = sum(line.get("quantity", 0) for line in lines)
        total_sales = sum(line.get("quantity", 0) * line.get("unitPrice", 0.0) for line in lines)
        if total_sales <= 0:
            continue
        profit_margin = doc.get("order_profit", 0.0) / total_sales
        discounts = [products_map[l["product_sku"]]["discount"] for l in lines
                     if l.get("product_sku") in products_map]
        discount_ratio = sum(discounts) / len(discounts) if discounts else 0.0

        # Target only.  Never add ``status`` or ``delay_delta`` to the features.
        is_fraud = 1 if doc.get("status") == "SUSPECTED_FRAUD" else 0

        row = {
            'Order Item Quantity': float(total_quantity),
            'Sales': float(total_sales),
            'profit_margin': float(profit_margin),
            'discount_ratio': float(discount_ratio),
            'is_fraud': int(is_fraud),
        }
        records.append({c: row[c] for c in anomaly_cols + ['is_fraud']})
    return pd.DataFrame(records) if records else None


def _records_from_csv(anomaly_cols, raw_path):
    if not os.path.exists(raw_path):
        return None
    df = pd.read_csv(raw_path)
    if not set(anomaly_cols + ['is_fraud']).issubset(df.columns):
        return None
    return df[anomaly_cols + ['is_fraud']].copy()


def load_training_frame(source="auto"):
    """Load training rows.

    ``auto`` prefers the CSV when it contains a full-sized export, otherwise it
    falls back to MongoDB.  This keeps ad-hoc report training on the full
    DataCo export reproducible while the running app still retrains from its
    own database via ``ML_TRAIN_SOURCE=mongo``.
    """
    source = (source or os.getenv("ML_TRAIN_SOURCE", "auto")).lower()
    csv_df = _records_from_csv(ANOMALY_COLS, RAW_PATH)

    if source == "csv":
        if csv_df is None:
            raise FileNotFoundError(f"CSV training source requested but not usable: {RAW_PATH}")
        return csv_df

    if source == "mongo":
        df = _records_from_mongo(ANOMALY_COLS)
        if df is None:
            raise RuntimeError("MongoDB training source requested but no products/orders were found")
        return df

    # auto: full export wins, because the live DB may only hold a subset.
    if csv_df is not None and len(csv_df) >= 1000:
        return csv_df
    df = _records_from_mongo(ANOMALY_COLS)
    return df if df is not None else csv_df


def optimize_and_train_lgb(source="auto"):
    df = load_training_frame(source)
    if df is None:
        print("No training data found. Run ml_preprocessing.py first or seed MongoDB.")
        return None

    X = df[ANOMALY_COLS]
    y = df['is_fraud']
    print(f"Loaded {len(X)} records ({int(y.sum())} positive / {int((1 - y).sum())} negative).")

    # 1. Split BEFORE any balancing.  The test set must stay untouched until
    #    final evaluation; oversampling is not applied to it at all.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # 2. Let LightGBM handle imbalance with class weights.  Duplicating rows
    #    before splitting/CV was the source of the inflated 99% metrics.
    param_grid = {
        'n_estimators': [50, 100, 200],
        'max_depth': [3, 5, 7, -1],
        'learning_rate': [0.01, 0.05, 0.1],
        'num_leaves': [15, 31, 63],
    }

    print("Running Cross-Validation Grid Search (K-fold = 5) on the training split...")
    grid_search = GridSearchCV(
        LGBMClassifier(random_state=42, verbose=-1, class_weight='balanced'),
        param_grid,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
        scoring='f1',
        n_jobs=-1,
    )
    grid_search.fit(X_train, y_train)

    print("\n--- GRID SEARCH RESULT ---")
    print(f"Best Hyperparameters found: {grid_search.best_params_}")
    print(f"Best CV F1-Score: {grid_search.best_score_:.4f}")

    best_lgb = grid_search.best_estimator_

    # 3. Calibrate the deployment threshold on **training-fold** predictions
    #    only.  Using the holdout to pick the threshold would leak a little of
    #    the test set back into the model-selection process.
    cv_strategy = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    if 0 < y_train.mean() < 1:
        oof_probs = cross_val_predict(
            best_lgb, X_train, y_train, cv=cv_strategy,
            method="predict_proba", n_jobs=-1,
        )[:, 1]
        # Flag the same fraction of orders as the observed fraud prevalence.
        decision_threshold = float(np.quantile(oof_probs, 1 - float(y_train.mean())))
    else:
        decision_threshold = 0.5

    # 4. Evaluate once on the untouched holdout using the deployed decision
    #    rule.  The raw 0.5 cut-off flags ~65% of rows when the model is weak,
    #    so it is not the rule the dashboard actually runs.
    holdout_probs = best_lgb.predict_proba(X_test)[:, 1]
    y_pred = (holdout_probs >= decision_threshold).astype(int)
    acc = accuracy_score(y_test, y_pred)
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])

    print("\n--- MODEL PERFORMANCE ON UNTOUCHED TEST SET ---")
    print(f"Deployment threshold: {decision_threshold:.6f}")
    print(f"Accuracy: {acc * 100:.2f}%")
    print("\nConfusion Matrix (rows=true, cols=pred):")
    print(cm)
    print("\nDetailed Classification Report:")
    print(classification_report(y_test, y_pred, labels=[0, 1], zero_division=0))

    # 4. After evaluation, refit on all rows for deployment.  This does not
    #    invalidate the metrics above because they came from the holdout model.
    print("Re-fitting best model on the full training history for production...")
    lgb_optimized = LGBMClassifier(
        **grid_search.best_params_, random_state=42, verbose=-1, class_weight='balanced'
    )
    lgb_optimized.fit(X, y)

    model_data = {
        "model": lgb_optimized,
        "features": ANOMALY_COLS,
        "target": "is_fraud",
        "cv_score": float(grid_search.best_score_),
        "test_accuracy": float(acc),
        "decision_threshold": decision_threshold,
        "best_params": grid_search.best_params_,
        "leakage_note": "delay_delta and Order Status are excluded from features",
    }

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    tmp_path = MODEL_PATH + ".tmp"
    with open(tmp_path, 'wb') as f:
        pickle.dump(model_data, f)
    os.replace(tmp_path, MODEL_PATH)
    print(f"\nSuccessfully saved leakage-free LightGBM model to {MODEL_PATH}")
    return model_data


if __name__ == "__main__":
    optimize_and_train_lgb()

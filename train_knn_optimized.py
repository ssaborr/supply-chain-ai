import pandas as pd
import pickle
import os
from sklearn.model_selection import train_test_split, GridSearchCV, StratifiedKFold
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import KNeighborsClassifier
from sklearn.metrics import classification_report, accuracy_score, confusion_matrix
from pymongo import MongoClient

# Delay-risk predictors are all known when the order is scheduled.  The
# delivery outcome (``real_shipment`` / ``delay_delta``) is the *label*, never
# an input, otherwise the model would be predicting the answer from itself.
DELAY_COLS = ['scheduled_shipment', 'Order Item Quantity', 'Sales', 'profit_margin', 'discount_ratio']
DELAY_THRESHOLD_DAYS = 3

MODEL_PATH = r"c:\Users\Sabor\Desktop\project\processed_data\knn_anomaly_model.pkl"
RAW_PATH = r"c:\Users\Sabor\Desktop\project\processed_data\anomaly_features_raw.csv"


def _records_from_mongo(cols):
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

        # Target: an observed late delivery.  The delivery outcome must not be
        # present in the feature row.
        delay_delta = doc.get("real_shipment", 0) - doc.get("scheduled_shipment", 0)
        is_delay_anomaly = 1 if delay_delta > DELAY_THRESHOLD_DAYS else 0

        row = {
            'scheduled_shipment': float(doc.get("scheduled_shipment", 0) or 0),
            'Order Item Quantity': float(total_quantity),
            'Sales': float(total_sales),
            'profit_margin': float(profit_margin),
            'discount_ratio': float(discount_ratio),
            'is_delay_anomaly': int(is_delay_anomaly),
        }
        records.append({c: row[c] for c in cols + ['is_delay_anomaly']})
    return pd.DataFrame(records) if records else None


def _records_from_csv(cols, raw_path):
    if not os.path.exists(raw_path):
        return None
    df = pd.read_csv(raw_path)
    required = cols + ['is_delay_anomaly']
    if not set(required).issubset(df.columns):
        return None
    return df[required].copy()


def load_training_frame(source="auto"):
    source = (source or os.getenv("ML_TRAIN_SOURCE", "auto")).lower()
    csv_df = _records_from_csv(DELAY_COLS, RAW_PATH)

    if source == "csv":
        if csv_df is None:
            raise FileNotFoundError(f"CSV training source requested but not usable: {RAW_PATH}")
        return csv_df

    if source == "mongo":
        df = _records_from_mongo(DELAY_COLS)
        if df is None:
            raise RuntimeError("MongoDB training source requested but no products/orders were found")
        return df

    if csv_df is not None and len(csv_df) >= 1000:
        return csv_df
    df = _records_from_mongo(DELAY_COLS)
    return df if df is not None else csv_df


def optimize_and_train_knn(source="auto"):
    df = load_training_frame(source)
    if df is None:
        print("No training data found. Run ml_preprocessing.py first or seed MongoDB.")
        return None

    X = df[DELAY_COLS]
    y = df['is_delay_anomaly']
    print(f"Loaded {len(X)} records ({int(y.sum())} late / {int((1 - y).sum())} on-time).")

    # 1. Split before fitting the scaler or any resampling.
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # 2. Scaler statistics come from the training split only.
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    param_grid = {
        'n_neighbors': [3, 5, 7, 9, 11, 13, 15],
        'weights': ['uniform', 'distance'],
        'metric': ['euclidean', 'manhattan'],
    }

    print("Running Cross-Validation Grid Search (K-fold = 5) on the training split...")
    grid_search = GridSearchCV(
        KNeighborsClassifier(),
        param_grid,
        cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
        scoring='f1',
        n_jobs=-1,
    )
    grid_search.fit(X_train_scaled, y_train)

    print("\n--- GRID SEARCH RESULT ---")
    print(f"Best Hyperparameters found: {grid_search.best_params_}")
    print(f"Best CV F1-Score: {grid_search.best_score_:.4f}")

    best_knn = grid_search.best_estimator_

    # 3. Evaluate on the untouched holdout.
    y_pred = best_knn.predict(X_test_scaled)
    acc = accuracy_score(y_test, y_pred)
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])

    print("\n--- MODEL PERFORMANCE ON UNTOUCHED TEST SET ---")
    print(f"Accuracy: {acc * 100:.2f}%")
    print("\nConfusion Matrix (rows=true, cols=pred):")
    print(cm)
    print("\nDetailed Classification Report:")
    print(classification_report(y_test, y_pred, labels=[0, 1], zero_division=0))

    # 4. Refit on all history after evaluation for deployment.
    print("Re-fitting best model on the full training history for production...")
    scaler_full = StandardScaler()
    X_scaled_full = scaler_full.fit_transform(X)
    knn_optimized = KNeighborsClassifier(**grid_search.best_params_)
    knn_optimized.fit(X_scaled_full, y)

    model_data = {
        "scaler": scaler_full,
        "knn": knn_optimized,
        "features": DELAY_COLS,
        "target": "is_delay_anomaly",
        "threshold_days": DELAY_THRESHOLD_DAYS,
        "cv_score": float(grid_search.best_score_),
        "test_accuracy": float(acc),
        "best_params": grid_search.best_params_,
        "leakage_note": "delay_delta is the label, not a feature",
    }

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    tmp_path = MODEL_PATH + ".tmp"
    with open(tmp_path, 'wb') as f:
        pickle.dump(model_data, f)
    os.replace(tmp_path, MODEL_PATH)
    print(f"\nSuccessfully saved leakage-free KNN delay-risk model to {MODEL_PATH}")
    return model_data


if __name__ == "__main__":
    optimize_and_train_knn()

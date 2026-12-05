# ML Data-Leakage Fix (Training + Dashboard)

This document records the leakage defects found in the supply-chain project and the exact shape of the fix, so the changes can be reproduced or audited later.

## 1. What was leaking

| Location | Leak | Effect |
|---|---|---|
| `train_lgb_optimized.py` | Minority rows were oversampled **before** `train_test_split` and `GridSearchCV`. | Identical rows appeared in train and test, inflating accuracy to 99.47% and CV F1 to 0.9819. |
| `train_lgb_optimized.py`, `train_knn_optimized.py` | `delay_delta` (real shipping days minus scheduled days) and `Order Status == SUSPECTED_FRAUD` were used as model inputs. | Post-outcome/target leakage: the model was fed the outcome or the label. |
| `ml_preprocessing.py`, `BackEnd/app/services/ml_update.py` | `StandardScaler` was fit on the full dataset before splitting. | Test-period means/variances leaked into training. |
| `train_knn_optimized.py` | KNN used `delay_delta` as a feature while the task was delay detection. | The delivery outcome was both feature and label. |
| `delay_features.csv` | `Actual Internal Delay`, `Actual Transport Delay`, `Actual Scheduled Shipment` were derived from real shipping days. | Target-derived feature columns. |
| `BackEnd/seed_db.py`, `forecast_service.py`, `train_global.py`, `orders.py` import | Historical rows stored `forecast = sales * 0.95` or in-sample fitted values. | The dashboard plotted a "forecast" that was the actual value, i.e. target leakage on the chart. |
| `BackEnd/app/routers/orders.py`, `anomaly_sync.py`, `supplier.py` | The anomaly badge was `model_prediction OR status == SUSPECTED_FRAUD`. | The dashboard read the ground-truth label back as a prediction. |
| `train_kmeans.py` | `monthly_volume = qty * 1.5`. | Fabricated dashboard volume. |
| `BackEnd/app/routers/orders.py` | `change = f"{+/-}{(sku % 15) + 5}%"`. | Fabricated month-over-month trend. |
| `BackEnd/app/routers/kpis.py` | Revenue fallback `order_profit / 0.15`. | Invented revenue when line items were missing. |

## 2. The fix pattern

### 2.1 Split first, balance second

```python
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)

# Do NOT resample X_train/X_test together.
# Let LightGBM handle imbalance:
LGBMClassifier(class_weight="balanced", random_state=42)
```

Cross-validation uses the original training split:

```python
GridSearchCV(
    estimator,
    param_grid,
    cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
    scoring="f1",
)
```

### 2.2 Feature contract: outcomes are not inputs

`BackEnd/app/services/ml_features.py` centralises the contract:

```python
FRAUD_FEATURES = ["Order Item Quantity", "Sales", "profit_margin", "discount_ratio"]
DELAY_FEATURES = [
    "scheduled_shipment", "Order Item Quantity", "Sales",
    "profit_margin", "discount_ratio",
]
```

The inference code reads `model_data["features"]` from the pickle, so old 5-feature models and new 4-feature models both load. For a legacy model that still lists `delay_delta`, inference passes `0.0` instead of reading the delivery outcome.

### 2.3 Scale on the past only

```python
split_at = int(len(df) * 0.8)
scaler.fit(df[features].iloc[:split_at])
X_all_scaled = scaler.transform(df[features])
```

### 2.4 KNN delay model: outcome becomes the label

```python
delay_delta = real_shipment - scheduled_shipment
is_delay_anomaly = int(delay_delta > 3)

features = [
    "scheduled_shipment", "Order Item Quantity", "Sales",
    "profit_margin", "discount_ratio",
]
```

### 2.5 No fabricated historical forecasts

Historical rows now store:

```python
{"sales": actual, "forecast": None}
```

Only future rows carry a forecast. `DemandForecastOut.forecast` is `Optional[float]`.

### 2.6 Model-derived badges only

```python
# orders.py / anomaly_sync.py
anomaly_status = (
    "unusual" if is_lgb_fraud == 1
    else "delay anomaly" if delay_risk == 1
    else "valid"
)
```

`Order Status` is not read when computing the badge. Observed delay is exposed separately as `observed_delay_anomaly`.

## 3. How to reproduce

```powershell
# 1. Rebuild datasets from the full DataCo CSV (180,519 rows)
python ml_preprocessing.py

# 2. Retrain the fraud classifier and the delay-risk classifier
python train_lgb_optimized.py
python train_knn_optimized.py

# 3. Optional: retrain from the live MongoDB subset instead of the CSV
$env:ML_TRAIN_SOURCE = "mongo"
python train_lgb_optimized.py
python train_knn_optimized.py

# 4. Restart the API so anomaly_sync rewrites model-derived badges
uvicorn app.main:app --reload --port 8000
```

## 4. Honest metrics after the fix

Full DataCo export, untouched 20% holdout:

| Model | Accuracy | CV F1 | ROC-AUC | Minority-class F1 |
|---|---:|---:|---:|---:|
| LightGBM fraud | 96.35% | 0.0439 | 0.5826 | 0.02 |
| KNN delay risk | 94.70% | 0.1525 | 0.6741 | 0.16 |

The LightGBM test row uses the deployed threshold (`0.5202`, calibrated on training folds to match the 2.25% fraud prevalence). At the default 0.5 cut-off it flags ~65% of orders, which is why the deployed threshold exists.

The old numbers (99.47% / 0.9819 and 94.21% / 0.9523) were leakage artefacts. The LightGBM result is near chance because the four allowed pre-order fields do not separate `SUSPECTED_FRAUD`. The next step is feature enrichment (customer segment, market, shipping mode, category, discount policy), not restoring the leaked fields.

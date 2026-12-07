import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
import os

# Ingestion-time features only.  ``delay_delta`` is kept in the export as an
# outcome/label helper, but it is NOT part of the model feature list.
ANOMALY_COLS = ['Order Item Quantity', 'Sales', 'profit_margin', 'discount_ratio']
DELAY_COLS = ['scheduled_shipment', 'Order Item Quantity', 'Sales', 'profit_margin', 'discount_ratio']
DELAY_THRESHOLD_DAYS = 3

# The DataCo ``SUSPECTED_FRAUD`` status is almost entirely a payment-type
# artifact: every fraud row is a TRANSFER and the order features are otherwise
# statistically indistinguishable.  The deployed screen therefore learns an
# explicit business-policy target that managers can act on.
POLICY_MARGIN_THRESHOLD = -0.02
POLICY_DISCOUNT_THRESHOLD = 0.20


def _fit_scaler_on_train(df, columns, train_fraction=0.8):
    """Fit a scaler on the earliest 80% of rows, then transform everything.

    For a supervised pipeline, fitting ``StandardScaler`` on the full dataset
    lets test-set means/variances leak into training.  The chronological split
    mirrors how the model will be used in production.
    """
    split_at = max(1, int(len(df) * train_fraction))
    scaler = StandardScaler()
    scaler.fit(df[columns].iloc[:split_at])
    return scaler, scaler.transform(df[columns])


def clean_and_prepare_ml_datasets(file_path):
    print("Starting ML Preprocessing Pipeline...")

    print(f"Loading raw dataset from {file_path}...")
    df = pd.read_csv(file_path, encoding='latin-1')
    total_raw_rows = len(df)

    output_dir = "processed_data"
    os.makedirs(output_dir, exist_ok=True)

    # Filter basic invalid rows
    cleaned_df = df[
        (df["Product Price"] > 0) &
        (df["Sales"] >= 0) &
        (df["Order Item Quantity"] > 0)
    ].copy()

    # Flag bulk quantities for consumers
    consumer_outliers = cleaned_df[
        (cleaned_df["Customer Segment"] == "Consumer") &
        (cleaned_df["Order Item Quantity"] > 50)
    ]
    print(f"-> Flagged {len(consumer_outliers)} extreme quantity outliers.")

    # Flag extreme shipping delays (> 30 days deviation)
    delay_outliers = cleaned_df[
        (cleaned_df["Days for shipping (real)"] - cleaned_df["Days for shipment (scheduled)"]).abs() > 30
    ]
    print(f"-> Flagged {len(delay_outliers)} extreme shipping delay anomalies.")

    # Drop anomalies
    outliers_indices = pd.concat([consumer_outliers, delay_outliers]).index.unique()
    cleaned_df = cleaned_df.drop(outliers_indices)

    rows_removed = total_raw_rows - len(cleaned_df)
    print(f"Removed {rows_removed:,} outlier rows ({rows_removed/total_raw_rows:.2%}).")

    # Feature engineering
    cleaned_df['scheduled_shipment'] = cleaned_df['Days for shipment (scheduled)']
    cleaned_df['delay_delta'] = cleaned_df['Days for shipping (real)'] - cleaned_df['Days for shipment (scheduled)']
    cleaned_df['profit_margin'] = cleaned_df['Order Profit Per Order'] / cleaned_df['Sales'].replace(0, np.nan)
    cleaned_df['profit_margin'] = cleaned_df['profit_margin'].fillna(0)
    cleaned_df['discount_ratio'] = cleaned_df['Order Item Discount Rate']

    # Targets (outcomes).  They are labels, never model inputs.
    cleaned_df['is_fraud'] = (cleaned_df['Order Status'] == 'SUSPECTED_FRAUD').astype(int)
    cleaned_df['is_delay_anomaly'] = (cleaned_df['delay_delta'] > DELAY_THRESHOLD_DAYS).astype(int)
    print(f"-> Found {cleaned_df['is_fraud'].sum():,} labeled fraud records ('SUSPECTED_FRAUD').")
    print(f"-> Found {cleaned_df['is_delay_anomaly'].sum():,} late deliveries (>{DELAY_THRESHOLD_DAYS} days).")

    cleaned_df['order_date_parsed'] = pd.to_datetime(cleaned_df['order date (DateOrders)'])
    cleaned_df = cleaned_df.sort_values('order_date_parsed').reset_index(drop=True)

    # DataCo is line-level, but the dashboard scores an order as one row.  Build
    # order-level aggregates so training and serving use the same feature
    # contract: total units, total sales, order margin, and average discount.
    order_df = cleaned_df.groupby('Order Id', sort=False).agg(
        order_quantity=('Order Item Quantity', 'sum'),
        order_sales=('Sales', 'sum'),
        order_profit=('Order Profit Per Order', 'sum'),
        discount_ratio=('Order Item Discount Rate', 'mean'),
        scheduled_shipment=('Days for shipment (scheduled)', 'first'),
        real_shipment=('Days for shipping (real)', 'first'),
        order_status=('Order Status', 'first'),
        order_date_parsed=('order_date_parsed', 'min'),
    ).reset_index()

    order_df['Order Item Quantity'] = order_df['order_quantity'].astype(float)
    order_df['Sales'] = order_df['order_sales'].astype(float)
    order_df['profit_margin'] = (
        order_df['order_profit'] / order_df['Sales'].replace(0, np.nan)
    ).fillna(0)
    order_df['scheduled_shipment'] = order_df['scheduled_shipment'].astype(float)
    order_df['delay_delta'] = order_df['real_shipment'] - order_df['scheduled_shipment']
    order_df['is_fraud'] = (order_df['order_status'] == 'SUSPECTED_FRAUD').astype(int)
    order_df['is_delay_anomaly'] = (order_df['delay_delta'] > DELAY_THRESHOLD_DAYS).astype(int)
    order_df['is_policy_anomaly'] = (
        (order_df['profit_margin'] < POLICY_MARGIN_THRESHOLD) |
        (order_df['discount_ratio'] >= POLICY_DISCOUNT_THRESHOLD)
    ).astype(int)
    order_df = order_df.sort_values('order_date_parsed').reset_index(drop=True)

    print(
        f"-> Aggregated {len(cleaned_df):,} line rows into {len(order_df):,} orders "
        f"({order_df['is_fraud'].sum():,} fraud / {order_df['is_policy_anomaly'].sum():,} policy anomalies / "
        f"{order_df['is_delay_anomaly'].sum():,} late)."
    )

    # --- Dataset 1: Anomaly Detection features ---
    print("Preparing anomaly detection datasets...")
    X_anomaly = order_df[ANOMALY_COLS].fillna(0).copy()

    anomaly_raw_export = X_anomaly.copy()
    # Keep outcome columns for evaluation and for the delay model.  They are
    # explicitly excluded by the training scripts' feature lists.
    anomaly_raw_export['scheduled_shipment'] = order_df['scheduled_shipment'].values
    anomaly_raw_export['delay_delta'] = order_df['delay_delta'].values
    anomaly_raw_export['is_fraud'] = order_df['is_fraud'].values
    anomaly_raw_export['is_delay_anomaly'] = order_df['is_delay_anomaly'].values
    anomaly_raw_export['is_policy_anomaly'] = order_df['is_policy_anomaly'].values
    anomaly_raw_export.to_csv(os.path.join(output_dir, "anomaly_features_raw.csv"), index=False)

    # Scaled export for visualization/reference.  Fit on the earliest 80% only.
    scaler_anomaly, scaled_values = _fit_scaler_on_train(order_df, ANOMALY_COLS)
    anomaly_scaled_export = pd.DataFrame(scaled_values, columns=ANOMALY_COLS)
    anomaly_scaled_export['is_fraud'] = order_df['is_fraud'].values
    anomaly_scaled_export['is_policy_anomaly'] = order_df['is_policy_anomaly'].values
    anomaly_scaled_export.to_csv(os.path.join(output_dir, "anomaly_features_scaled.csv"), index=False)

    # --- Dataset 2: Customer RFM Segmentation ---
    print("Preparing customer segmentation dataset...")
    snapshot_date = cleaned_df['order_date_parsed'].max()

    rfm_df = cleaned_df.groupby('Customer Id').agg(
        Recency=('order_date_parsed', lambda x: (snapshot_date - x.max()).days),
        Frequency=('Order Id', 'nunique'),
        Monetary=('Sales', 'sum')
    ).reset_index()
    rfm_df.to_csv(os.path.join(output_dir, "rfm_features_raw.csv"), index=False)

    # RFM scaling is descriptive/unsupervised, but fitting on a train slice
    # keeps the exported artifact consistent with the supervised pipeline.
    rfm_cols = ['Recency', 'Frequency', 'Monetary']
    scaler_rfm, rfm_scaled_values = _fit_scaler_on_train(rfm_df, rfm_cols)
    rfm_scaled = pd.DataFrame(
        rfm_scaled_values,
        columns=['Recency_scaled', 'Frequency_scaled', 'Monetary_scaled']
    )
    rfm_scaled['Customer Id'] = rfm_df['Customer Id'].values
    rfm_scaled.to_csv(os.path.join(output_dir, "rfm_features_scaled.csv"), index=False)

    # --- Dataset 3: Product-level daily demand (forecasting) ---
    print("Preparing product-level demand forecasting dataset...")
    product_daily_demand = cleaned_df.groupby(
        ['Product Card Id', 'Product Name', cleaned_df['order_date_parsed'].dt.date]
    ).agg(
        y=('Order Item Quantity', 'sum'),
        sales_volume=('Sales', 'sum')
    ).reset_index()

    product_daily_demand.rename(columns={'order_date_parsed': 'ds', 'Product Card Id': 'product_id', 'Product Name': 'product_name'}, inplace=True)
    product_daily_demand.to_csv(os.path.join(output_dir, "product_daily_demand.csv"), index=False)

    # Global daily demand for overview charts
    global_daily_demand = cleaned_df.groupby(cleaned_df['order_date_parsed'].dt.date).agg(
        y=('Order Item Quantity', 'sum'),
        sales_volume=('Sales', 'sum')
    ).reset_index()
    global_daily_demand.rename(columns={'order_date_parsed': 'ds'}, inplace=True)
    global_daily_demand.to_csv(os.path.join(output_dir, "global_daily_demand.csv"), index=False)

    # --- Dataset 4: Stockout Risk features ---
    print("Preparing product features for stockout risk...")
    product_stats = cleaned_df.groupby('Product Card Id').agg(
        demand_mean=('Order Item Quantity', 'mean'),
        demand_std=('Order Item Quantity', 'std'),
        avg_lead_time=('delay_delta', 'mean'),
        price=('Product Price', 'first')
    ).reset_index()

    product_stats['demand_std'] = product_stats['demand_std'].fillna(0)
    product_stats['demand_cv'] = np.where(
        product_stats['demand_mean'] > 0,
        product_stats['demand_std'] / product_stats['demand_mean'],
        0
    )
    product_stats.to_csv(os.path.join(output_dir, "product_ml_features.csv"), index=False)

    # --- Dataset 5: Delay-risk features ---
    # Only scheduling-time inputs.  ``delay_delta`` is the label, not a feature.
    print("Preparing delay-risk dataset...")
    delay_df = order_df[DELAY_COLS + ['is_delay_anomaly']].copy()
    delay_df['order_month'] = order_df['order_date_parsed'].dt.month.values
    delay_df['order_weekday'] = order_df['order_date_parsed'].dt.weekday.values
    delay_df.to_csv(os.path.join(output_dir, "delay_features.csv"), index=False)

    print("\n=== ML PREPROCESSING PIPELINE COMPLETED ===")
    print(f"All outputs saved to: ./{output_dir}")


if __name__ == '__main__':
    csv_path = r"c:\Users\Sabor\Desktop\project\DataCoSupplyChainDataset.csv"
    clean_and_prepare_ml_datasets(csv_path)

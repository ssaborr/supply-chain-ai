"""Shared ML feature contracts for training and inference.

Data-leakage rule
-----------------
Only information that is known *when the order is created* may be used to
score a live order.  Post-delivery fields (``real_shipment``, ``delay_delta``,
``Order Status``) are outcomes, not predictors.  They may be used to build a
label or to show a post-hoc "observed delay" badge, but never as model input.

Keeping the feature list in one place and reading it from the saved pickle
means an old 5-feature model and a new 4-feature model can both be served
without hard-coding column order at every call site.
"""

from __future__ import annotations

import pandas as pd

# Features available at order-ingestion time.
POLICY_FEATURES = [
    "Order Item Quantity",
    "Sales",
    "profit_margin",
    "discount_ratio",
]
# Backward-compatible alias for callers that still import the old name.
FRAUD_FEATURES = POLICY_FEATURES

# Features available when an order is scheduled (no delivery outcome yet).
DELAY_FEATURES = [
    "scheduled_shipment",
    "Order Item Quantity",
    "Sales",
    "profit_margin",
    "discount_ratio",
]


def _feature_frame(model_data: dict, values: dict) -> pd.DataFrame:
    features = model_data.get("features") or FRAUD_FEATURES
    missing = [f for f in features if f not in values]
    if missing:
        raise ValueError(f"Model expects unknown feature(s): {missing}")
    return pd.DataFrame([[float(values[f]) for f in features]], columns=features)


def build_fraud_features(
    model_data: dict,
    *,
    quantity: float,
    sales: float,
    profit_margin: float,
    discount_ratio: float,
    delay_delta: float | None = None,
) -> pd.DataFrame:
    """Build the policy-anomaly model input row in the order stored in the pickle.

    ``delay_delta`` is accepted only for backward compatibility with legacy
    pickles.  New models never list it, and callers should not pass it for
    live scoring.  When a legacy model asks for it and the value is unknown we
    use 0.0 rather than reading the delivery outcome.
    """
    values = {
        "Order Item Quantity": quantity,
        "Sales": sales,
        "profit_margin": profit_margin,
        "discount_ratio": discount_ratio,
        "delay_delta": delay_delta if delay_delta is not None else 0.0,
    }
    return _feature_frame(model_data, values)


def build_delay_features(
    model_data: dict,
    *,
    scheduled_shipment: float,
    quantity: float,
    sales: float,
    profit_margin: float,
    discount_ratio: float,
) -> pd.DataFrame:
    """Build the delay-risk model input row (pre-shipment features only)."""
    values = {
        "scheduled_shipment": scheduled_shipment,
        "Order Item Quantity": quantity,
        "Sales": sales,
        "profit_margin": profit_margin,
        "discount_ratio": discount_ratio,
    }
    return _feature_frame(model_data, values)

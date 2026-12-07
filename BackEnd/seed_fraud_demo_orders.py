"""Insert synthetic fraud demo orders for presentations.

These rows are synthetic and are explicitly marked with ``is_demo=True``.
They use real catalog SKUs and prices, but their quantities, margins, and
target label are constructed so that the current LightGBM bundle flags them.
They are not evidence of real fraud and should not be mixed into model
evaluation results.

Usage (from ``BackEnd``):
    python seed_fraud_demo_orders.py
    python seed_fraud_demo_orders.py --sync
    python seed_fraud_demo_orders.py --remove
"""

from __future__ import annotations

import argparse
import pickle
from datetime import datetime, timedelta
from pathlib import Path

from pymongo import MongoClient

from app.core.config import settings
from app.services.ml_features import build_fraud_features

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_ROOT / "processed_data" / "lgb_anomaly_model.pkl"

DEMO_START_ID = 9_900_001
# (SKU with ~16% discount, SKU with ~17% discount, quantity A, quantity B)
DEMO_PAIRS = [
    (647, 677, 10, 10),
    (982, 786, 10, 10),
    (730, 677, 15, 15),
    (771, 786, 15, 15),
    (828, 647, 15, 15),
    (793, 786, 15, 15),
    (924, 677, 15, 15),
    (797, 677, 15, 15),
    (810, 786, 15, 15),
    (647, 786, 10, 10),
]
DEMO_MARGIN = 0.30
DEMO_STATUS = "SUSPECTED_FRAUD"


def _load_model() -> dict:
    with MODEL_PATH.open("rb") as handle:
        return pickle.load(handle)  # nosec B301 - trusted local artifact


def _demo_ids() -> list[int]:
    return [DEMO_START_ID + i for i in range(len(DEMO_PAIRS))]


def _remove_demo_orders(db) -> None:
    ids = _demo_ids()
    orders = db["sales_orders"].delete_many({"id": {"$in": ids}})
    anomalies = db["anomalies"].delete_many({"sales_order_id": {"$in": ids}})
    print(f"Removed {orders.deleted_count} demo orders and {anomalies.deleted_count} demo anomalies.")


def _build_demo_orders(db, model_data: dict) -> list[dict]:
    skus = {sku for a, b, _, _ in DEMO_PAIRS for sku in (a, b)}
    products = {int(p["sku"]): p for p in db["products"].find({"sku": {"$in": list(skus)}})}
    missing = sorted(skus - products.keys())
    if missing:
        raise RuntimeError(f"Missing product SKUs in MongoDB: {missing}")

    client_ids = [
        str(doc["_id"])
        for doc in db["sales_orders"].aggregate(
            [{"$group": {"_id": "$client_id"}}, {"$sort": {"_id": 1}}, {"$limit": len(DEMO_PAIRS)}]
        )
    ]
    while len(client_ids) < len(DEMO_PAIRS):
        client_ids.append("1222")

    threshold = float(model_data["decision_threshold"])
    orders = []
    for index, (sku_a, sku_b, qty_a, qty_b) in enumerate(DEMO_PAIRS):
        product_a = products[sku_a]
        product_b = products[sku_b]
        total_quantity = qty_a + qty_b
        total_sales = qty_a * float(product_a["price"]) + qty_b * float(product_b["price"])
        discount_ratio = (float(product_a["discount"]) + float(product_b["discount"])) / 2.0
        order_profit = total_sales * DEMO_MARGIN

        features = build_fraud_features(
            model_data,
            quantity=total_quantity,
            sales=total_sales,
            profit_margin=DEMO_MARGIN,
            discount_ratio=discount_ratio,
            delay_delta=None,
        )
        probability = float(model_data["model"].predict_proba(features)[0][1])
        if probability < threshold:
            raise RuntimeError(
                f"Demo order {index + 1} scores {probability:.4f}, below threshold {threshold:.4f}. "
                "Regenerate the demo feature vectors against the current model."
            )

        order_date = datetime(2024, 9, 15, 10, 0) + timedelta(days=index)
        orders.append(
            {
                "id": DEMO_START_ID + index,
                "client_id": client_ids[index],
                "order_date": order_date.strftime("%m/%d/%Y %H:%M"),
                "status": DEMO_STATUS,
                "order_profit": round(order_profit, 2),
                "scheduled_shipment": 4,
                "real_shipment": 4,
                "internalDelay": 0,
                "transportDelay": 0,
                "order_lines": [
                    {
                        "quantity": qty_a,
                        "unitPrice": float(product_a["price"]),
                        "product_sku": sku_a,
                    },
                    {
                        "quantity": qty_b,
                        "unitPrice": float(product_b["price"]),
                        "product_sku": sku_b,
                    },
                ],
                "is_demo": True,
                "demo_note": "Synthetic model-positive fraud example for presentation; not real fraud data.",
                "demo_probability": round(probability, 4),
            }
        )
    return orders


def _sync_badges() -> None:
    import asyncio

    from motor.motor_asyncio import AsyncIOMotorClient

    from app.services.anomaly_sync import sync_anomalies_to_db

    async def _run() -> None:
        client = AsyncIOMotorClient(settings.MONGODB_URI)
        try:
            await sync_anomalies_to_db(client[settings.DATABASE_NAME])
        finally:
            client.close()

    asyncio.run(_run())


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic fraud demo orders.")
    parser.add_argument("--remove", action="store_true", help="Delete the demo orders and anomalies only.")
    parser.add_argument("--sync", action="store_true", help="Recompute model badges after insertion.")
    args = parser.parse_args()

    client = MongoClient(settings.MONGODB_URI)
    db = client[settings.DATABASE_NAME]
    try:
        if args.remove:
            _remove_demo_orders(db)
            return

        model_data = _load_model()
        orders = _build_demo_orders(db, model_data)
        _remove_demo_orders(db)
        db["sales_orders"].insert_many(orders)
        print(f"Inserted {len(orders)} synthetic fraud demo orders (IDs {DEMO_START_ID}-{DEMO_START_ID + len(orders) - 1}).")
        for order in orders:
            print(f"  SO{order['id']}: model probability {order['demo_probability']:.4f}")
    finally:
        client.close()

    if args.sync:
        _sync_badges()
        print("Model badges synchronized.")


if __name__ == "__main__":
    main()

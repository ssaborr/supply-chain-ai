import os
import pickle
import logging

from app.services.ml_features import build_fraud_features, build_delay_features

logger = logging.getLogger("anomaly_sync")

LGB_MODEL_DATA = None
LGB_MODEL_MTIME = 0
KNN_MODEL_DATA = None
KNN_MODEL_MTIME = 0


def _load_pickle(model_path, current_data, current_mtime):
    if not os.path.exists(model_path):
        return current_data, current_mtime
    try:
        mtime = os.path.getmtime(model_path)
        if current_data is None or mtime > current_mtime:
            with open(model_path, "rb") as f:
                current_data = pickle.load(f)  # nosec B301
            current_mtime = mtime
    except Exception as e:
        logger.error(f"Failed to load model {model_path}: {e}")
    return current_data, current_mtime


def load_lgb_model():
    global LGB_MODEL_DATA, LGB_MODEL_MTIME
    LGB_MODEL_DATA, LGB_MODEL_MTIME = _load_pickle(
        r"c:\Users\Sabor\Desktop\project\processed_data\lgb_anomaly_model.pkl",
        LGB_MODEL_DATA,
        LGB_MODEL_MTIME,
    )
    if LGB_MODEL_DATA:
        logger.info("Successfully loaded/reloaded LightGBM anomaly model for background synchronization.")
    return LGB_MODEL_DATA


def load_knn_model():
    global KNN_MODEL_DATA, KNN_MODEL_MTIME
    KNN_MODEL_DATA, KNN_MODEL_MTIME = _load_pickle(
        r"c:\Users\Sabor\Desktop\project\processed_data\knn_anomaly_model.pkl",
        KNN_MODEL_DATA,
        KNN_MODEL_MTIME,
    )
    return KNN_MODEL_DATA


async def sync_anomalies_to_db(db):
    logger.info("Starting asynchronous anomaly database synchronization...")
    model_data = load_lgb_model()
    knn_data = load_knn_model()
    if not model_data:
        logger.warning("LightGBM anomaly model could not be loaded. Skipping policy flags.")

    try:
        # grab catalog categories to compute discount distributions
        products_map = {
            int(p["sku"]): {
                "category": p.get("category", "Unknown"),
                "discount": p.get("discount", 0.0)
            }
            async for p in db["products"].find()
        }

        cursor = db["sales_orders"].find({})
        count = 0
        async for doc in cursor:
            lines = doc.get("order_lines", [])
            total_quantity = sum(line.get("quantity", 0) for line in lines)
            total_sales = sum(line.get("quantity", 0) * line.get("unitPrice", 0.0) for line in lines) or 0.0
            profit_margin = doc.get("order_profit", 0.0) / total_sales if total_sales != 0 else 0.0
            scheduled_shipment = float(doc.get("scheduled_shipment", 0) or 0)

            discounts = [products_map[l["product_sku"]]["discount"] for l in lines if l.get("product_sku") in products_map]
            discount_ratio = sum(discounts) / len(discounts) if discounts else 0.0

            # Post-delivery outcome, used only for the human-readable delay
            # description and the observed-delay flag.  It is never a feature.
            delay_delta = doc.get("real_shipment", 0) - doc.get("scheduled_shipment", 0)

            is_policy_anomaly = 0
            policy_probability = 0.0
            if model_data:
                try:
                    features = build_fraud_features(
                        model_data,
                        quantity=total_quantity,
                        sales=total_sales,
                        profit_margin=profit_margin,
                        discount_ratio=discount_ratio,
                        delay_delta=None,
                    )
                    if hasattr(model_data["model"], "predict_proba"):
                        policy_probability = float(model_data["model"].predict_proba(features)[0][1])
                        threshold = float(model_data.get("decision_threshold", 0.5))
                        is_policy_anomaly = int(policy_probability >= threshold)
                    else:
                        is_policy_anomaly = int(model_data["model"].predict(features)[0])
                except Exception:
                    pass

            delay_risk = 0
            delay_probability = 0.0
            if knn_data and knn_data.get("target") == "is_delay_anomaly":
                try:
                    delay_features = build_delay_features(
                        knn_data,
                        scheduled_shipment=scheduled_shipment,
                        quantity=total_quantity,
                        sales=total_sales,
                        profit_margin=profit_margin,
                        discount_ratio=discount_ratio,
                    )
                    scaled = knn_data["scaler"].transform(delay_features)
                    delay_risk = int(knn_data["knn"].predict(scaled)[0])
                    if hasattr(knn_data["knn"], "predict_proba"):
                        delay_probability = float(knn_data["knn"].predict_proba(scaled)[0][1])
                except Exception:
                    pass

            # Model-derived only.  ``Order Status`` is the label and must not
            # be OR-ed into the prediction.
            anomaly_status = "unusual" if is_policy_anomaly == 1 else ("delay anomaly" if delay_risk == 1 else "valid")

            await db["sales_orders"].update_one(
                {"_id": doc["_id"]},
                {"$set": {
                    "anomaly_status": anomaly_status,
                    "delay_delta": delay_delta,
                    "delay_risk": delay_risk,
                    "observed_delay_anomaly": bool(delay_delta > 3),
                    "anomaly_probability": round(policy_probability, 4),
                    "fraud_probability": round(policy_probability, 4),
                    "delay_probability": round(delay_probability, 4),
                    "total_quantity": total_quantity,
                    "total_sales": round(total_sales, 2),
                    "profit_margin": round(profit_margin, 4),
                    "discount_ratio": round(discount_ratio, 4)
                }}
            )

            # Sync model decisions back to MongoDB.  Upsert so a changed
            # classification replaces a stale anomaly, and delete the record
            # when the order is now valid.
            if anomaly_status != "valid":
                anomaly_type = "fraud" if anomaly_status == "unusual" else "delay"
                anomaly_name = "Business Policy Anomaly" if anomaly_type == "fraud" else "Critical Shipping Delay"
                anomaly_score = -round(policy_probability if anomaly_type == "fraud" else delay_probability, 4)
                if anomaly_type == "fraud":
                    anomaly_desc = (
                        f"Model flagged a policy anomaly with probability {policy_probability:.2%} "
                        f"(loss margin below -2% or catalog discount at/above 20%)."
                    )
                else:
                    anomaly_desc = f"Model predicted a late-delivery risk of {delay_probability:.2%}; observed {doc.get('real_shipment', 0)} days vs {scheduled_shipment:.0f} promised."

                await db["anomalies"].update_one(
                    {"sales_order_id": doc["id"]},
                    {"$set": {
                        "anomaly": anomaly_name,
                        "score": anomaly_score,
                        "type": anomaly_type,
                        "timestamp": doc.get("order_date"),
                        "description": anomaly_desc,
                        "sales_order_id": doc["id"]
                    }},
                    upsert=True
                )
            else:
                await db["anomalies"].delete_one({"sales_order_id": doc["id"]})

            count += 1

        logger.info(f"Asynchronous anomaly sync successfully completed. Synced {count} orders.")
    except Exception as e:
        logger.error(f"Error during background anomaly database sync: {e}")

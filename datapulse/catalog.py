"""Source contract. Types and keys are shared by extraction, validation and DDL."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Source:
    file: str
    target: str
    keys: tuple
    fields: dict
    optional: tuple = ()
    parents: dict = field(default_factory=dict)


def fields(text="", integer="", money="", timestamp=""):
    return {
        name: kind
        for names, kind in [
            (text, "text"),
            (integer, "integer"),
            (money, "numeric(16,2)"),
            (timestamp, "timestamp"),
        ]
        for name in names.split()
    }


SOURCES = {
    "customers": Source(
        "olist_customers_dataset.csv",
        "dim_customers",
        ("customer_id",),
        fields(
            "customer_id customer_unique_id customer_zip_code_prefix customer_city customer_state"
        ),
    ),
    "products": Source(
        "olist_products_dataset.csv",
        "dim_products",
        ("product_id",),
        fields(
            "product_id product_category_name",
            "product_name_lenght product_description_lenght product_photos_qty product_weight_g product_length_cm product_height_cm product_width_cm",
        ),
        tuple(
            "product_category_name product_name_lenght product_description_lenght product_photos_qty product_weight_g product_length_cm product_height_cm product_width_cm".split()
        ),
    ),
    "sellers": Source(
        "olist_sellers_dataset.csv",
        "dim_sellers",
        ("seller_id",),
        fields("seller_id seller_zip_code_prefix seller_city seller_state"),
    ),
    "orders": Source(
        "olist_orders_dataset.csv",
        "fact_orders",
        ("order_id",),
        fields(
            "order_id customer_id order_status",
            timestamp="order_purchase_timestamp order_approved_at order_delivered_carrier_date order_delivered_customer_date order_estimated_delivery_date",
        ),
        (
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
        ),
        {"customer_id": "customers"},
    ),
    "order_items": Source(
        "olist_order_items_dataset.csv",
        "fact_order_items",
        ("order_id", "order_item_id"),
        fields(
            "order_id product_id seller_id",
            "order_item_id",
            "price freight_value",
            "shipping_limit_date",
        ),
        parents={
            "order_id": "orders",
            "product_id": "products",
            "seller_id": "sellers",
        },
    ),
    "payments": Source(
        "olist_order_payments_dataset.csv",
        "fact_payments",
        ("order_id", "payment_sequential"),
        fields(
            "order_id payment_type",
            "payment_sequential payment_installments",
            "payment_value",
        ),
        parents={"order_id": "orders"},
    ),
    "reviews": Source(
        "olist_order_reviews_dataset.csv",
        "fact_reviews",
        ("review_id", "order_id"),
        fields(
            "review_id order_id",
            "review_score",
            timestamp="review_creation_date review_answer_timestamp",
        ),
        parents={"order_id": "orders"},
    ),
}
STATUSES = set(
    "created approved invoiced processing shipped delivered unavailable canceled".split()
)

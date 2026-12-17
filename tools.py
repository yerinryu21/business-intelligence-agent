"""
Tool layer: thin wrappers over the Retail Intelligence Platform REST API.

Rules followed here:
- HTTP only. Nothing is imported from the platform's code.
- Five tools are read-only. One tool (draft_winback_email) is an ACTION tool that
  produces a pending draft and never sends anything.
- Output is compacted so the model's context is not flooded.
- Docstrings matter: the model chooses tools based on this text.
"""
import functools
import json
import time

import requests
from langchain_core.tools import tool

import approvals
from config import PLATFORM_URL, REQUEST_TIMEOUT_FAST, REQUEST_TIMEOUT_LLM
from logger import log_event

# Exact strings used by the platform's RiskTier enum (see src/api/models/churn.py).
RISK_TIER_LABELS = {
    "extreme": "\u26ab Extreme Risk",
    "high": "\U0001F534 High Risk",
    "medium": "\U0001F7E1 Medium Risk",
    "low": "\U0001F7E2 Low Risk",
}


class PlatformError(Exception):
    """Raised when the platform API is unreachable or returns an error status."""


def _request(method: str, path: str, params: dict | None = None, timeout: int = REQUEST_TIMEOUT_FAST):
    url = f"{PLATFORM_URL}{path}"
    try:
        resp = requests.request(method, url, params=params, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.HTTPError as exc:
        try:
            detail = exc.response.json().get("detail", "")
        except Exception:
            detail = exc.response.text[:200]
        raise PlatformError(f"HTTP {exc.response.status_code} from {path}: {detail}") from exc
    except requests.RequestException as exc:
        raise PlatformError(f"Platform API unreachable at {url}: {exc}") from exc


def _compact(value, max_items: int = 8):
    """Trim long lists and round floats so tool output stays small."""
    if isinstance(value, list):
        trimmed = [_compact(v, max_items) for v in value[:max_items]]
        if len(value) > max_items:
            trimmed.append(f"... {len(value) - max_items} more items omitted")
        return trimmed
    if isinstance(value, dict):
        return {k: _compact(v, max_items) for k, v in value.items()}
    if isinstance(value, float):
        return round(value, 3)
    return value


def logged(fn):
    """Log every tool call to JSONL, convert errors to data, and return JSON text."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start = time.time()
        try:
            result = fn(*args, **kwargs)
        except PlatformError as exc:
            result = {"error": str(exc)}
        text = json.dumps(result, default=str, ensure_ascii=False)
        log_event(
            "tool_call",
            tool=fn.__name__,
            args=kwargs,
            ok="error" not in result,
            seconds=round(time.time() - start, 2),
            result_preview=text[:300],
        )
        return text
    return wrapper


# --------------------------------------------------------------------------- read tools

@tool
@logged
def get_stockout_risks(limit: int = 10):
    """List products at risk of running out of stock, most urgent first.
    Returns critical and warning inventory alerts with current stock, forecasted
    demand, reorder point, and suggested reorder quantity. Use this for questions
    about restocking, stockouts, reorders, or inventory priorities."""
    products = []
    totals = {}
    for level in ("critical", "warning"):
        data = _request("GET", "/demand/alerts", params={"alert_level": level})
        totals = {"critical_total": data.get("critical"), "warning_total": data.get("warning")}
        products.extend(data.get("alerts", []))
    return {**totals, "shown": min(limit, len(products)), "products": _compact(products[:limit], max_items=limit)}


@tool
@logged
def get_product_forecast(stock_code: str):
    """Get the demand forecast and inventory alert detail for ONE product.
    Input is the product stock code, for example '22197'. Use this for questions
    about a specific product's expected demand, stock position, or forecast reliability."""
    data = _request("GET", f"/demand/products/{stock_code.strip().upper()}")
    if isinstance(data, dict):
        data.pop("historical", None)
    return _compact(data)


@tool
@logged
def get_churn_summary():
    """Get the high-level churn picture: customer counts per risk tier, total revenue
    at risk, average churn probability, and the most common churn driver.
    Use this for broad questions about overall customer churn risk."""
    return _compact(_request("GET", "/churn/summary"))


@tool
@logged
def get_at_risk_customers(risk_tier: str = "high", limit: int = 5):
    """List customers in one churn risk tier, sorted by revenue at risk (highest first).
    risk_tier must be one of: 'extreme', 'high', 'medium', 'low'. Each row includes
    customer_index, which is the identifier other tools need. Note: the extreme tier is
    mostly one-time buyers with low revenue at risk, so 'high' is usually the better
    retention target."""
    key = risk_tier.strip().lower().split()[0] if risk_tier.strip() else ""
    if key not in RISK_TIER_LABELS:
        return {"error": f"risk_tier must be one of {list(RISK_TIER_LABELS)}, got '{risk_tier}'"}
    data = _request(
        "GET",
        "/churn/customers",
        params={"risk_tier": RISK_TIER_LABELS[key], "page_size": min(max(limit, 1), 20), "sort_by": "RevenueAtRisk"},
    )
    keep = ("customer_index", "customer_id", "risk_tier", "churn_probability",
            "monetary", "clv", "revenue_at_risk", "top_churn_driver")
    customers = [{k: c.get(k) for k in keep} for c in data.get("customers", [])]
    return {
        "tier": RISK_TIER_LABELS[key],
        "customers_in_tier": data.get("total_customers"),
        "tier_revenue_at_risk": data.get("total_revenue_at_risk"),
        "customers": _compact(customers),
    }


@tool
@logged
def get_customer_detail(customer_index: int):
    """Get full detail for ONE customer by customer_index: churn probability, risk tier,
    revenue at risk, top churn driver, a plain-text explanation, and the top SHAP factors.
    Use this to explain why a specific customer is at risk."""
    return _compact(_request("GET", f"/churn/customers/{int(customer_index)}"))


# --------------------------------------------------------------------------- action tool

@tool
@logged
def draft_winback_email(customer_index: int):
    """Create a DRAFT win-back email for one at-risk customer (by customer_index).
    This does NOT send anything. The draft is stored as pending and a human must approve it.
    Takes 5-15 seconds. Use this when asked to email, contact, or win back a customer."""
    data = _request("POST", f"/llm/winback/{int(customer_index)}", timeout=REQUEST_TIMEOUT_LLM)
    draft_id = approvals.create_draft(
        customer_index=int(customer_index),
        subject=data.get("email_subject", ""),
        body=data.get("email_body", ""),
        meta={
            "risk_tier": data.get("risk_tier"),
            "churn_probability": data.get("churn_probability"),
            "recommended_incentive": data.get("recommended_incentive"),
            "urgency": data.get("urgency"),
            "favorite_product": data.get("favorite_product"),
        },
    )
    return {
        "status": "PENDING_APPROVAL",
        "draft_id": draft_id,
        "customer_index": int(customer_index),
        "subject": data.get("email_subject", ""),
        "body_preview": (data.get("email_body", "") or "")[:300],
        "recommended_incentive": data.get("recommended_incentive"),
        "urgency": data.get("urgency"),
        "note": "NOT SENT. A human must approve this draft before anything is sent.",
    }


READ_TOOLS = [get_stockout_risks, get_product_forecast, get_churn_summary,
              get_at_risk_customers, get_customer_detail]
ACTION_TOOLS = [draft_winback_email]
ALL_TOOLS = READ_TOOLS + ACTION_TOOLS
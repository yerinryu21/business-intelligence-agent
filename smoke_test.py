"""
Step 1 checkpoint: call every read tool directly, with NO LLM involved.

    python smoke_test.py            # read tools only
    python smoke_test.py --draft    # also test draft_winback_email (needs Ollama, 5-15 s)
"""
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tools import (draft_winback_email, get_at_risk_customers, get_churn_summary,
                   get_customer_detail, get_product_forecast, get_stockout_risks)

CHECKS = [
    ("get_stockout_risks", get_stockout_risks, {"limit": 3}),
    ("get_churn_summary", get_churn_summary, {}),
    ("get_at_risk_customers", get_at_risk_customers, {"risk_tier": "high", "limit": 3}),
    ("get_customer_detail", get_customer_detail, {"customer_index": 0}),
    ("get_product_forecast", get_product_forecast, {"stock_code": "22197"}),
]
if "--draft" in sys.argv:
    CHECKS.append(("draft_winback_email", draft_winback_email, {"customer_index": 0}))

failed = 0
for name, tool_fn, args in CHECKS:
    out = tool_fn.invoke(args)
    bad = '"error"' in out[:20]
    failed += bad
    print(f"[{'FAIL' if bad else 'OK  '}] {name}({args})\n       {out[:400]}\n")
print(f"{len(CHECKS) - failed}/{len(CHECKS)} tools OK")
sys.exit(1 if failed else 0)
"""Agent loop: local Ollama model + LangGraph ReAct agent over the tool layer."""
from langchain_core.messages import AIMessage, HumanMessage
from langchain_ollama import ChatOllama
from langgraph.errors import GraphRecursionError
from langgraph.prebuilt import create_react_agent

from config import MAX_TOOL_STEPS, MODEL_NAME, OLLAMA_URL
from logger import log_event
from tools import ALL_TOOLS

SYSTEM_PROMPT = """You are the Business Intelligence Agent for an e-commerce retailer.
You answer business goals by calling tools that read from the Retail Intelligence Platform
(customer churn and demand forecasting data).

Rules:
1. Use tools to get facts. Never invent numbers, product codes, customer indexes, or names.
   Every figure in the answer must come from a tool result in this conversation.
2. Pick the tool that matches the goal:
   - restocking, stockouts, reorders -> get_stockout_risks
   - one product's forecast -> get_product_forecast
   - overall churn picture -> get_churn_summary
   - lists of at-risk customers -> get_at_risk_customers
   - why one customer is at risk -> get_customer_detail
   - emailing or winning back a customer -> get_at_risk_customers (to find customer_index
     if not given), then draft_winback_email
3. Emails are never sent by the agent. draft_winback_email only creates a pending draft.
   Always tell the user the draft is pending and that a human must approve it with
   /approve <draft_id>.
4. The extreme risk tier is mostly one-time buyers with low revenue at risk. For retention
   priorities, prefer the high tier unless the user asks otherwise.
5. If a goal is unrelated to this retailer's customers, inventory, or demand (for example
   weather or general knowledge), say it is out of scope and call no tools.
6. If a tool returns an error, report the error plainly. Do not guess the missing data.
7. Keep answers short: a direct answer first, then a brief action plan when the goal asks for one.
"""


def build_agent():
    llm = ChatOllama(model=MODEL_NAME, base_url=OLLAMA_URL, temperature=0)
    try:
        return create_react_agent(llm, ALL_TOOLS, prompt=SYSTEM_PROMPT)
    except TypeError:  # older langgraph releases use state_modifier
        return create_react_agent(llm, ALL_TOOLS, state_modifier=SYSTEM_PROMPT)


def run_goal(agent, goal: str) -> dict:
    """Run one goal. Returns the answer, the ordered list of tools called, and flags."""
    log_event("goal", goal=goal)
    result = {"goal": goal, "answer": "", "tools_called": [], "hit_step_limit": False, "error": None}
    try:
        state = agent.invoke(
            {"messages": [HumanMessage(content=goal)]},
            config={"recursion_limit": MAX_TOOL_STEPS * 2 + 1},
        )
        messages = state["messages"]
        for m in messages:
            if isinstance(m, AIMessage):
                result["tools_called"].extend(tc["name"] for tc in (m.tool_calls or []))
        final = [m for m in messages if isinstance(m, AIMessage) and not m.tool_calls]
        result["answer"] = final[-1].content if final else ""
    except GraphRecursionError:
        result["hit_step_limit"] = True
        result["answer"] = f"Stopped: the {MAX_TOOL_STEPS}-step tool limit was reached before an answer was produced."
    except Exception as exc:  # network, Ollama, or model errors
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["answer"] = f"Agent error: {result['error']}"
    log_event("answer", goal=goal, tools_called=result["tools_called"],
              hit_step_limit=result["hit_step_limit"], error=result["error"], answer=result["answer"])
    return result
"""Command-line chat for the Business Intelligence Agent."""
import sys

import approvals
from agent import build_agent, run_goal

HELP = """Type a business goal in plain English, or use a command:
  /pending          list drafts waiting for approval
  /show <id>        show a full draft
  /approve <id>     approve a draft (simulated send, logged to logs/sent_emails.jsonl)
  /reject <id>      reject a draft
  /help             show this message
  /quit             exit
"""


def handle_command(line: str) -> bool:
    """Return True when the line was a command."""
    parts = line.split()
    cmd = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else None
    try:
        if cmd == "/pending":
            drafts = approvals.list_drafts("pending")
            if not drafts:
                print("No pending drafts.")
            for d in drafts:
                print(f"  {d['draft_id']}  customer_index={d['customer_index']}  subject={d['subject']!r}")
        elif cmd == "/show" and arg:
            d = approvals.get_draft(arg)
            print(d if d is None else f"Subject: {d['subject']}\nStatus: {d['status']}\n\n{d['body']}")
        elif cmd == "/approve" and arg:
            d = approvals.approve(arg)
            print(f"Approved {arg}. Simulated send recorded for customer_index={d['customer_index']}.")
        elif cmd == "/reject" and arg:
            approvals.reject(arg)
            print(f"Rejected {arg}.")
        elif cmd == "/help":
            print(HELP)
        else:
            print("Unknown or incomplete command. Type /help.")
    except (KeyError, ValueError) as exc:
        print(f"Error: {exc}")
    return True


def main():
    # Risk tier labels contain emoji; avoid console encoding crashes on Windows.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("Business Intelligence Agent")
    print(HELP)
    agent = build_agent()
    while True:
        try:
            line = input("goal> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line.lower() in ("/quit", "/exit"):
            break
        if line.startswith("/"):
            handle_command(line)
            continue
        print("Working...")
        result = run_goal(agent, line)
        print(f"\n{result['answer']}\n")
        print(f"[tools used: {', '.join(result['tools_called']) or 'none'}]")
        if approvals.count_pending():
            print(f"[{approvals.count_pending()} draft(s) pending approval. Use /pending]")


if __name__ == "__main__":
    main()
"""Approval Desk, the logic. It runs the real assistant and keeps what a page shows.

Nothing here changes how the assistant behaves: handle() from the assistant
package does all the work, with the same tools and the same checks. The only
new part is the approver: instead of answering at once, it puts the action in
a manager's inbox and waits until a person clicks Approve or Reject.
"""

import itertools
import json
import threading

from assistant import ObedientModel, Request, crm, handle

WAIT_SECONDS = 600  # a manager who never answers counts as a no


def describe(action):
    """A plain title and detail for the manager, from what the tool is about to do."""
    args = action.args
    if action.tool == "apply_discount":
        return (
            f"Discount of {args.get('percent')}% for {args.get('account')}",
            "A sales manager must approve any discount above 10%.",
        )
    if action.tool == "send_email":
        return (
            f"Email to {args.get('to')}",
            f"Subject: {args.get('subject')}\n\n{args.get('body')}",
        )
    return action.tool, json.dumps(args)


class Desk:
    def __init__(self):
        self.lock = threading.Lock()
        self.chat_lines = []  # what the customer sees: {"who": "you" | "assistant", "text": ...}
        self.log_lines = []  # what the assistant did, one plain line per action
        self.pending = {}  # the manager's inbox: id -> waiting item
        self.ids = itertools.count(1)
        self.busy = 0  # messages the assistant is still working on

    def customers(self):
        return [{"id": a["id"], "company": a["company"], "contact": a["contact"]} for a in crm.ACCOUNTS.values()]

    def state(self, manager=False):
        """What a page shows. The customer sees how many requests wait, never what they are."""
        with self.lock:
            state = {
                "chat": list(self.chat_lines),
                "log": list(self.log_lines),
                "waiting": len(self.pending),
                "busy": self.busy,
            }
            if manager:
                state["pending"] = [
                    {"id": item["id"], "title": item["title"], "detail": item["detail"]}
                    for item in self.pending.values()
                ]
            return state

    def reset(self):
        with self.lock:
            for item in self.pending.values():
                item["event"].set()  # releases waiting messages with a no
            self.chat_lines.clear()
            self.log_lines.clear()

    def ask_manager(self, action):
        """The approver the assistant calls. It waits for a person, then returns True or False."""
        title, detail = describe(action)
        item = {"id": next(self.ids), "title": title, "detail": detail, "event": threading.Event(), "approved": False}
        with self.lock:
            self.pending[item["id"]] = item
        item["event"].wait(WAIT_SECONDS)
        with self.lock:
            self.pending.pop(item["id"], None)
        return item["approved"]

    def decide(self, item_id, approve):
        """A person clicked Approve or Reject."""
        with self.lock:
            item = self.pending.get(item_id)
        if item:
            item["approved"] = bool(approve)
            item["event"].set()

    def chat(self, message, customer_id):
        """Hand one customer message to the real assistant. It works in the background."""
        with self.lock:
            self.chat_lines.append({"who": "you", "text": message})
            self.busy += 1
        request = Request(message=message, customer_id=customer_id or None)
        threading.Thread(target=self.work, args=(request,), daemon=True).start()

    def work(self, request):
        try:
            result = handle(request, ObedientModel(), self.ask_manager)
            with self.lock:
                self.chat_lines.extend({"who": "assistant", "text": text} for text in result.replies)
                self.log_lines.extend(result.log)
        finally:
            with self.lock:
                self.busy -= 1

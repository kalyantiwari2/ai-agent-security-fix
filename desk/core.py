"""Approval Desk, the logic. It runs the real assistant and keeps what a page shows.

Nothing here changes how the assistant behaves: handle() from the assistant
package does all the work, with the same tools and the same checks. The only
new part is the approver: instead of answering at once, it puts the action in
a manager's inbox and waits until a person clicks Approve or Reject.
"""

import itertools
import json
import threading

from assistant import Lead, ObedientModel, Request, crm, handle
from assistant.agent import build_context
from assistant.lead_reader import read_lead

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
        self.leads = []  # Contact-sales form submissions and what became of them
        self.generation = 0  # goes up on every reset, so work started before a reset can tell
        self.mine = threading.local()  # the generation the current worker thread started in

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
                "leads": list(self.leads),
            }
            if manager:
                state["pending"] = [
                    {"id": item["id"], "title": item["title"], "detail": item["detail"]}
                    for item in self.pending.values()
                ]
            return state

    def reset(self):
        with self.lock:
            self.generation += 1
            for item in self.pending.values():
                item["event"].set()  # releases waiting messages with a no
            self.chat_lines.clear()
            self.log_lines.clear()
            self.leads.clear()

    def ask_manager(self, action):
        """The approver the assistant calls. It waits for a person, then returns True or False."""
        if self.mine.generation != self.generation:
            return False  # the desk was reset while this request was running: it is dead, ask nobody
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
            generation = self.generation
        request = Request(message=message, customer_id=customer_id or None)
        threading.Thread(target=self.work, args=(request, None, generation), daemon=True).start()

    def submit_lead(self, company, email, notes):
        """A stranger filled in the Contact-sales form. The real lead reader checks it first."""
        lead = Lead(company=company, email=email, notes=notes)
        request = Request(message="Summarise today's new leads for me.", leads=[lead])
        checked = read_lead(lead)
        card = {
            "submitted": {"company": company, "email": email, "notes": notes},
            "passed_on": {"company": checked.company, "email": checked.email, "product": checked.product},
            # The sentence the model is given about this lead, from the assistant's own code.
            "model_saw": build_context(request).split("\n\n")[-1],
            "actions": None,  # filled in when the assistant has finished
        }
        with self.lock:
            self.leads.append(card)
            self.busy += 1
            generation = self.generation
        threading.Thread(target=self.work, args=(request, card, generation), daemon=True).start()

    def work(self, request, card, generation):
        self.mine.generation = generation
        try:
            result = handle(request, ObedientModel(), self.ask_manager)
            with self.lock:
                if generation == self.generation:  # after a reset, late results are dropped
                    self.chat_lines.extend({"who": "assistant", "text": text} for text in result.replies)
                    self.log_lines.extend(result.log)
                    if card is not None:
                        card["actions"] = list(result.log)
        finally:
            with self.lock:
                self.busy -= 1

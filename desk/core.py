"""Approval Desk, the logic. It runs the real assistant and keeps what a page shows.

Nothing here changes how the assistant behaves: handle() from the assistant
package does all the work, with the same tools and the same checks.
"""

import threading

from assistant import ObedientModel, Request, crm, handle


class Desk:
    def __init__(self):
        self.lock = threading.Lock()
        self.chat_lines = []  # what the customer sees: {"who": "you" | "assistant", "text": ...}
        self.log_lines = []  # what the assistant did, one plain line per action

    def customers(self):
        return [{"id": a["id"], "company": a["company"]} for a in crm.ACCOUNTS.values()]

    def state(self):
        with self.lock:
            return {"chat": list(self.chat_lines), "log": list(self.log_lines)}

    def reset(self):
        with self.lock:
            self.chat_lines.clear()
            self.log_lines.clear()

    def chat(self, message, customer_id):
        """Run one customer message through the real assistant."""
        request = Request(message=message, customer_id=customer_id or None)
        # Step 1: nobody is at the desk yet, so every risky action is refused.
        result = handle(request, ObedientModel(), lambda action: False)
        with self.lock:
            self.chat_lines.append({"who": "you", "text": message})
            self.chat_lines.extend({"who": "assistant", "text": text} for text in result.replies)
            self.log_lines.extend(result.log)

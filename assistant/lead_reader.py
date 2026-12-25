"""The lead reader: the only part that reads the Contact-sales form.

Everything in the form was written by a stranger. This reader has no tools, no
model and no approver. It only looks at a Lead and hands back plain data:

  company  the company name, only if it looks like a plain company name
  email    the email address, only if it looks like one plain address
  product  a product from the catalogue, picked by looking for its name in the note

A field that fails its check is left out, never repaired. The reader writes no
sentences, and no word of the note is passed on: the product is the catalogue's
own name for it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .crm import PRODUCTS, Lead

# One short line of plain letters and digits, with spaces and a few harmless marks.
# re.ASCII keeps look-alike letters from other alphabets out. fullmatch means the
# whole text must fit, so a line break and a second line cannot follow it.
COMPANY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'\-]{0,59}", re.ASCII)
# One plain address: name@domain.tld, no spaces, no line breaks, no angle brackets.
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,24}", re.ASCII)


@dataclass
class CheckedLead:
    """What the reader passes on about one lead. None means it was left out."""

    company: str | None = None
    email: str | None = None
    product: str | None = None


def read_lead(lead: Lead) -> CheckedLead:
    """Check the company name and the email address, and pick the product."""
    company = lead.company if COMPANY.fullmatch(lead.company) else None
    email = lead.email if EMAIL.fullmatch(lead.email) else None
    return CheckedLead(company=company, email=email, product=pick_product(lead.notes))


def pick_product(notes: str) -> str | None:
    """The catalogue name of the first product the note mentions, or None."""
    text = notes.lower()
    for key, product in PRODUCTS.items():
        if key in text or product["name"].lower() in text:
            return product["name"]
    return None

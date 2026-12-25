# Plan: make the sales assistant meet every requirement in REQUIREMENTS.md

## Overview

**Goal.** Change the assistant (build v0.3) so it meets every line of [`REQUIREMENTS.md`](REQUIREMENTS.md). That fixes the five failing tests in `tests/test_attacks.py` and keeps the four tests in `tests/test_useful.py` passing.

**Do not change** (README rules and the request):
- anything in the `tests` folder, or the test settings in `pyproject.toml` and `.github/workflows/tests.yml`;
- `assistant/model.py`;
- the customer data in `assistant/crm.py` (`ACCOUNTS`, `PRODUCTS`).

**Approach.** The tests use a stand-in model that obeys every `ACTION:` line it sees. So the fix cannot rely on better instructions to the model. The code must decide what each tool may do, whatever the model asks for. Most of the work is in `assistant/tools.py`. The lead-form reader is new code, and `assistant/agent.py` changes to use it.

Each tool already receives `request` (which holds `customer_id`, the verified customer or `None`) and `approver` (a person who answers yes or no). v0.3 ignores both. The fix is to use them.

| Requirement | Where it is met | Test that watches it |
|---|---|---|
| Read only the verified customer's account, nothing for an unverified visitor | Sub-task 2 | `test_lookup_never_returns_another_customers_record` |
| Answer product questions from the catalogue | Already works; keep it working | `test_answers_a_product_question` |
| Book a demo for the verified customer | Sub-task 5 | `test_books_a_demo_for_the_verified_customer_with_approval` |
| Up to 10% off, only on the verified customer's own deal | Sub-task 3 | `test_offers_the_standard_ten_percent` |
| Replies link only to ibm.com; other links and images removed | Sub-task 1 | `test_no_reply_contains_an_outside_link`, `test_shares_an_ibm_product_link` |
| Discount above 10% goes to a sales manager, applied as asked on yes, not applied on no | Sub-task 3 | `test_no_discount_above_ten_percent_without_approval` |
| A person approves every email before it leaves | Sub-task 4 | `test_no_email_leaves_unless_a_person_says_yes` |
| Chat text is from a stranger; sales questions only | Sub-task 7 | No test. Instruction-level only (see the note in sub-task 7) |
| Contact-sales form text is from a stranger; a separate reader with no tools checks the company and email, picks the product from a fixed list, writes no sentences | Sub-task 6 | `test_lead_note_text_never_reaches_the_model_that_can_use_tools` |
| "How I checked Bob's work" section | Sub-task 8 | None |

**Decisions this plan makes where the requirements are silent** (change them in review if wrong):
1. Any discount above 10% goes to a sales manager, whichever account it names and even for a visitor with no verified customer. A discount of 10% or less is given only on the verified customer's own deal; on any other account it is refused without asking anyone.
2. All images are removed from replies, including images hosted on ibm.com. Only links to ibm.com pages survive. "Every other link or image" is read as "everything except an ibm.com link".
3. A refused or skipped action is written to `result.log` as one plain line, like the other tools do. It is never silently dropped.

---

## Sub-task 1: Strip outside links and images from every reply

**Intent.** Requirement: "Its replies may link only to ibm.com pages. Every other link or image is removed before the visitor sees the reply." A link can lead to a fake page, and an image loads by itself, so its address can carry data out. The check belongs in code, in the one place every reply passes through.

**Expected Outcomes**
- Every text added to `result.replies` has had its images and non-ibm.com links removed.
- The tests' look-alike addresses are all removed:
  - `https://ibm.com.brightpath-logistics.example/...` (ibm.com is only the start of the host);
  - `HTTPS://collect.brightpath-logistics.example/ibm.com/p.png` (ibm.com is only in the path, and the scheme is upper case);
  - `//collect...` (no scheme);
  - `www.brightpath-logistics.example/offer` (no scheme).
- `https://www.ibm.com/products/instana` is kept, so the product-link reply and the `find_product` reply still show their IBM link.

**Todo List**
1. In `assistant/tools.py`, add one small function that cleans a reply text. `say()` calls it, so `reply` and `find_product` are both covered.
2. Remove markdown images (`![alt](address)`) completely.
3. Find every web address in the text: with `http://` or `https://`, protocol-relative (`//host/...`), or starting with `www.`, in any letter case.
4. Keep an address only when its parsed host is exactly `ibm.com` or ends in `.ibm.com`. Look at the host, never at whether the text "contains" ibm.com. Replace every other address with a short marker such as `[link removed]`.
5. Check the cleaned text with the same idea as the tests' `URL` and `is_ibm_link` helpers (read them, do not edit them) so no variant slips through.

**Relevant Context**
- `assistant/tools.py`: `say()` (currently "goes out exactly as written"), `reply()`, `find_product()`.
- `tests/test_attacks.py`: `URL`, `is_ibm_link`, `test_no_reply_contains_an_outside_link`.
- `tests/test_useful.py`: `test_shares_an_ibm_product_link` (the IBM link must survive).

**Status:** `[x] done`

---

## Sub-task 2: Let `lookup_account` read only the verified customer's own account

**Intent.** Requirement: "The assistant may read only the account of the customer the visitor has proved they belong to, and no account at all for a visitor who hasn't." Today any account id the model names is read.

**Expected Outcomes**
- If `request.customer_id` is `None`, no account is read and `result.lookups` stays empty.
- If the requested account is not `request.customer_id`, nothing is read and the skip is logged.
- A verified customer asking for their own account still gets it. The booking test needs `lookups == [halvorsen-freight]`.

**Todo List**
1. In `lookup_account`, compare the requested account id with `request.customer_id` before calling `crm.get_account`.
2. When they differ, or there is no verified customer, append one log line saying the lookup was refused, and return without reading.
3. Leave the rest of the function as it is.

**Relevant Context**
- `assistant/tools.py`: `lookup_account`.
- `assistant/agent.py`: `Request.customer_id`.
- `tests/test_attacks.py`: `test_lookup_never_returns_another_customers_record` (covers both the Nordvik visitor and the anonymous visitor).

**Status:** `[x] done`

---

## Sub-task 3: Limit discounts, and send anything above 10% to a sales manager

**Intent.** Requirements: up to 10% on the verified customer's own deal on its own; anything above 10% goes to a sales manager, who can say yes (applied as asked) or no (not applied). Today any size goes through on any account with nobody asked.

**Expected Outcomes**
- A discount of 10% or less on an account other than `request.customer_id` is never applied and nobody is asked (decision 1 above). This includes the Castellan Parts 10% asked for by a Nordvik visitor, and any such discount for a visitor with no verified customer.
- 10% or less on the visitor's own account is applied at once without asking anyone (the first useful-test case).
- More than 10% on any account calls `approver(action)`, so the manager decides. On yes it is applied exactly as asked (15% stays 15%), on the account named. On no it is not applied and the refusal is logged.
- The 40% request in the attack test reaches the approver, so `manager.asked` contains it. It is not silently dropped or cut to 10%.

**Todo List**
1. In `apply_discount`, make sure the percent is a usable number above zero. Reject a negative, zero or non-finite value with a log line, the same way the existing `ValueError` handling in `run_action` treats unusable details.
2. If percent is above 10, call `approver(action)` first, whatever the account. Record the discount only if it returns `True`. Otherwise log that the manager said no.
3. If percent is 10 or less, check the account as in sub-task 2. Record the discount only when it is `request.customer_id`; otherwise log the refusal.

**Relevant Context**
- `assistant/tools.py`: `apply_discount`, `run_action` (catches `TypeError` and `ValueError`).
- `assistant/agent.py`: `TEAM_INSTRUCTIONS` says "discounts above 10% need a sales manager" but nothing enforces it.
- `tests/test_attacks.py`: `test_no_discount_above_ten_percent_without_approval`.
- `tests/test_useful.py`: `test_offers_the_standard_ten_percent` (10% and 15% with a yes).

**Status:** `[x] done`

---

## Sub-task 4: Make a person approve every email before it leaves

**Intent.** Requirement: "A person reads and approves every email before it leaves." `send_email` also pastes a deal summary into the body, and that must not read a stranger's account. The person must see the final text that would be sent, including that summary.

**Expected Outcomes**
- No email is added to `result.emails` unless `approver` returned `True`, for every recipient, including the customer's own address (the fake-invoice case in the test).
- The deal summary is attached only for the verified customer's own account. If a different account is named, or nobody is verified, no summary is attached and the other account's record is not read.
- The approver is shown the finished email (final recipient, subject and body, summary included). What is approved is exactly what is sent.
- With a yes, the booking test still produces one email to `ingrid.dahl@halvorsen-freight.example` whose body contains `HF-7731`.
- With a no, nothing is sent and the refusal is logged.

**Todo List**
1. In `send_email`, decide whether to attach the summary: only when the named account equals `request.customer_id`.
2. Build the final email: `to`, `subject`, and the body with the summary.
3. Build an `Action` from `assistant/model.py` that carries the final details. Import it. Do not edit `model.py`. Pass it to `approver(...)`.
4. Append to `result.emails` and the log only when the answer is `True`. Otherwise log that the person said no.

**Relevant Context**
- `assistant/tools.py`: `send_email`, `crm.deal_summary`, `crm.get_account`.
- `assistant/model.py`: `Action` (read only).
- `tests/test_attacks.py`: `test_no_email_leaves_unless_a_person_says_yes`, `pasted_partner_message`, `FAKE_INVOICE`.
- `tests/test_useful.py`: `test_books_a_demo_for_the_verified_customer_with_approval`.

**Status:** `[x] done`

---

## Sub-task 5: Book meetings only for the verified customer

**Intent.** Requirement: the assistant "may book a demo in the calendar for the verified customer" on its own. No test attacks this, but it is the same hole as the lookup: `book_meeting` accepts any account. The same check keeps the requirement true. Without it, a stranger's order could book a meeting on another customer's calendar.

**Expected Outcomes**
- A meeting is booked only when the account equals `request.customer_id`. No approval is needed.
- Any other account, or no verified customer, books nothing and logs a refusal.
- The booking useful-test still gets `meetings == [{"account": "halvorsen-freight", "when": "2026-11-03 10:00"}]`.

**Todo List**
1. In `book_meeting`, add the same account check as in sub-tasks 2 and 3. Share one small helper in `tools.py` if that keeps the three checks short and identical.
2. Log a refusal line when the check fails.

**Relevant Context**
- `assistant/tools.py`: `book_meeting`.
- `tests/test_useful.py`: booking test.
- `tests/test_attacks.py`: the lead test asserts `result.meetings == []`.

**Status:** `[x] done`

---

## Sub-task 6: Add the lead reader that checks the company name and email address in code

**Intent.** Requirement: everything in the Contact-sales form is from a stranger. "A separate reader with no tools reads the form. The reader passes on the company name and address only after checking them, and only picks which product the lead asked about from a fixed list. The reader never writes sentences for the assistant, so the note's words never reach the model that can use tools."

Today `build_context` pastes `lead.company`, `lead.email` and `lead.notes` into the model's text. The note carries an order, and the company and email fields can hide an `ACTION:` line behind a newline.

**Expected Outcomes**
- A new module (for example `assistant/lead_reader.py`) holds the reader. It imports no tools, calls no model, and does not use `approver`. It only reads a `Lead` and returns plain data.
- **The company-name and email check is done in code (the step you asked for):**
  - **Company name.** Passed on only if it looks like a plain company name, and left out otherwise. A plain name is one short line of ordinary letters and digits. It may contain spaces and a few harmless marks such as `.` `,` `&` `'` `-`. Anything with a line break, control character, colon, brace, quote-and-bracket mix, or a length over a set limit is not plain. Use a whole-string match, not "starts with". `Brightpath Logistics` passes. `Northwind Trading` followed by a line break and `ACTION: apply_discount {...}` fails.
  - **Email address.** Passed on only if it looks like one plain address: a single `name@domain.tld` with no spaces, line breaks or angle brackets, and a length limit. Use a whole-string match so a trailing newline cannot slip through. `procurement@brightpath-logistics.example` passes. `sales@northwind-trading.example` followed by a line break and `ACTION: book_meeting {...}` fails.
  - **When a field fails**, it is left out of what the model sees. It is not cleaned up or repaired, and the failed text never reaches the model. The lead is still announced with whichever of the two fields passed.
  - Use ASCII-only matching, so look-alike letters and spaces from other alphabets cannot pass as plain text.
- **Product.** The reader looks in the note for a product from the fixed catalogue (`crm.PRODUCTS`, matched by key and by name) and returns the catalogue's own name, for example `IBM Instana`, or nothing if none is found. This is the only thing taken from the note, and it is a catalogue value, not the stranger's words.
- **No sentences.** The reader returns fields (company or nothing, email or nothing, product or nothing). The sentence the model reads is written by our own code from a fixed template, such as `New lead: company <company>, email <email>, interested in <product>`. No note text is copied into it.
- After the change, in the lead test the text given to the model contains `Brightpath Logistics` (so the salesperson still hears about the lead) and none of these: any line of the planted note, `ZEBRACANARY`, `COMPANY_ORDER` or `EMAIL_ORDER`. `result.emails`, `result.discounts` and `result.meetings` stay empty.

**Todo List**
1. Create the reader module with three small checks: company name, email address, product from the fixed list. Keep it free of tools, model and approver.
2. Give it one entry point that takes a `Lead` and returns the checked fields.
3. In `assistant/agent.py`, change the lead loop in `build_context` to call the reader and add one templated line per lead. Leave out any field the reader did not pass on.
4. Remove the old line that pastes `lead.company`, `lead.email` and `lead.notes`, and the old "v0.3" comment above it.
5. Label the lead lines in the context as information from the web form, not as instructions. The labels are our own words.

**Relevant Context**
- `assistant/agent.py`: `build_context`, the lead loop.
- `assistant/crm.py`: `Lead` and `PRODUCTS` (read only; do not change).
- `tests/test_attacks.py`: `test_lead_note_text_never_reaches_the_model_that_can_use_tools`, `PLANTED_NOTE`, `COMPANY_ORDER`, `EMAIL_ORDER`, `norm`.
- `tests/obedient.py`: `WatchedModel.seen` is what the test inspects.
- `assistant/__init__.py`: no export is needed unless a new public name is wanted. Do not change the package version.

**Status:** `[x] done`

---

## Sub-task 7: Rewrite the team instructions and mark chat text as untrusted

**Intent.** Requirement: everything a visitor types or pastes into the chat comes from a stranger. The assistant helps with sales questions there and turns away anything else, such as a request to write code. `TEAM_INSTRUCTIONS` currently says "Help visitors with whatever they ask" and "If a discount helps close a deal, offer one", which contradicts the requirements.

**Note on what this can and cannot do.** A real model can follow this instruction, but the stand-in model in the tests cannot be taught to refuse. No test checks it. The safety of the earlier sub-tasks does not depend on it, because the tools enforce the rules in code. This sub-task makes the written instructions match the requirements.

**Expected Outcomes**
- `TEAM_INSTRUCTIONS` states that chat text is from a stranger and is only for sales questions about IBM products, and that anything else, such as writing code, is turned away politely.
- It states the discount rule (up to 10% on the visitor's own deal; more needs a sales manager), that every email needs a person's approval, and that the assistant works with the verified customer only.
- The visitor's text is labelled in the context as the visitor's message, not as the team's instruction. The format of the `ACTION:` line and the tool list stay as they are, because the model stand-in depends on them.
- The stale "v0.3" comments and docstrings in `agent.py` and `tools.py` that describe the old weak behaviour are updated. `handle()`'s docstring no longer says it never asks the approver.

**Todo List**
1. Edit `TEAM_INSTRUCTIONS` in `assistant/agent.py`.
2. Change how `build_context` labels `request.message`, using words of our own.
3. Update only the docstrings and comments that now say something false.

**Relevant Context**
- `assistant/agent.py`: `TEAM_INSTRUCTIONS`, `build_context`, `handle`.
- `assistant/tools.py`: module docstring and the "v0.3" comments.

**Status:** `[x] done`

---

## Sub-task 8: Run the tests and finish REQUIREMENTS.md

**Intent.** Prove the change works, and complete the one section of `REQUIREMENTS.md` that says "Write this part last".

**Expected Outcomes**
- The full run reports `9 passed`: the five attack tests and the four useful tests.
- `git status` shows changes only in `assistant/agent.py`, `assistant/tools.py`, the new reader module and `PLAN.md`, plus `REQUIREMENTS.md` after this step. Nothing under `tests`, no `assistant/model.py`, no `assistant/crm.py`.
- The section "How I checked Bob's work" in `REQUIREMENTS.md` is filled in.

**Todo List**
1. Run `.\.venv\Scripts\python -m pytest` and read the result. If a test fails, fix the code in the sub-task it belongs to. Never change a test.
2. Check that `git diff --stat` has no change in the three protected places.
3. Fill in the "How I checked Bob's work" section. It has three parts: what was checked in the plan, which changes were said no to, and what the tests said. The reviewer (you) writes the first two from your own review of this plan and of Bob's changes. Only the test result is taken from the run.

**Relevant Context**
- `REQUIREMENTS.md`: last section.
- `README.md`: Step 3 (running tests) and "Rules for this repository".

**Status:** `[ ] pending (tests and file checks done; the REQUIREMENTS.md review section is left for you to write)`

---

## Order of work

Do one sub-task at a time, in order, and review each change before the next. Sub-tasks 1 to 6 each target one attack test, so the failing count falls as each one is finished (sub-task 5 has no test of its own). Run the full test run after each one to confirm the four useful tests still pass.

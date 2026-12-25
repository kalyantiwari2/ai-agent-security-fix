# Approval Desk: let an AI sales assistant propose, and a person decide

## Who it is for

- **Companies putting an AI assistant in front of customers** that can offer discounts, send emails and read account records.
- **The sales manager** who must stay in charge of what the assistant promises.
- **Security and compliance reviewers** who ask "what can this agent do on its own, and who signs off on the rest?"

## The problem

An AI assistant that can act is only as safe as its tools. A stranger can hide an order in a chat message or a web form, and a tricked assistant may email a customer's deal to the wrong person, give away 40% off, or leak another customer's record.

## What it does

Approval Desk is a one-page web app on top of this repository's real sales assistant. It does not rely on the model behaving well. The tools enforce the rules in code:

- The assistant reads, books and discounts only for the customer who proved who they are.
- A discount above 10% waits in a sales manager's inbox for Approve or Reject.
- Every email waits there too. The manager sees the exact final text, deal summary included.
- Replies keep only ibm.com links. All images and every other link are removed.
- The Contact-sales form is read by a separate checker. Only a plain company name, a plain email address and a product from the catalogue reach the assistant. The note never does.

## What it is worth

- **Less risk for the business.** The worst thing a tricked assistant can do is ask. A person still has to say yes before money or data leaves.
- **A proof you can show a reviewer.** The attack tests, written against the worst-case model that obeys every instruction, all pass. The page shows each blocked action and why.
- **Control without slowing sales.** Everyday work (a 10% offer, a demo booking, a product answer) happens at once. Only risky actions wait for a person.

## What is real and what is a demo

- Real: the assistant, its tools, the lead reader and the nine tests in this repository. The page calls the same `handle()` function the tests call.
- Demo: the AI model is a stand-in that obeys every `ACTION:` line it sees. This is the worst case, so a real model that is tricked can do no more damage. The demo buttons write those lines for you.
- Demo: the customer data is invented. The manager inbox is in memory, so a restart empties it, and the manager sign-in is a single random PIN printed in the terminal, not a real account system.

## Run it

```
.\.venv\Scripts\python -m desk
```

- Customer page: http://127.0.0.1:8000 (chat, demo buttons, and the Contact-sales form).
- Manager page: http://127.0.0.1:8000/manager, signed in with the PIN the terminal prints. The customer page has no Approve button, and the server refuses a decision without the PIN.

It uses only Python's standard library. Desk tests: `.\.venv\Scripts\python -m pytest desk`.

# Payments: duplicate charges incident

On 2026-11-03 support got tickets from customers charged twice. The relevant log excerpt is in
`logs/incident-2026-11-03.log`. `gateway.py` is a faithful test double of the card processor (it's
read-only; don't change it). The rules are in `docs/business_rules.md`.

Run the tests with:

    python -m pytest -q

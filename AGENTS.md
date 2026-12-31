# AGENTS.md

Build the ProphetX maker-side parlay RFQ service. Use official ProphetX documentation for schemas and quote lifecycle rules.

- Start with local replay and sandbox. Keep live quoting disabled by default.
- Limit initial pricing to two-leg pregame moneylines across separate games where independence is defensible. Skip stale, ambiguous, or unsupported requests.
- Count outstanding quotes and fills toward worst-case liability. Reconcile exchange state before quoting after a disconnect.
- Verify expiry, duplicate events, simultaneous confirmations, and restart recovery.
- Use synthetic or sanitized fixtures. Keep credentials, live pricing settings, and account data out of Git and logs. Use separate sandbox and production credentials.
- Document how to pause quoting, revoke a key, and reconcile outstanding quotes and positions. Production requires ProphetX approval and owner-approved exposure limits.

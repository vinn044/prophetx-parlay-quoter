# Debugging

From the repository root, run `python replay.py fixtures/demo.json`. Each output line is a JSON decision keyed by `request_id`.

| Output | Meaning |
| --- | --- |
| `quote` | The synthetic request passed eligibility and limit checks. The example quotes +280 on a $5 stake and reserves $14. |
| `hold` | The fixture marked the request filled. Its full reserved amount stays in exposure until settlement. |
| `total_limit` | The new quote would push reserved liability above the sample $30 combined cap. |
| `release` | A settlement or unfilled offer end freed the reservation. |
| `stale_or_future_price` | A leg timestamp is more than 30 seconds old or is ahead of the request timestamp. |

The fixture supplies fair probabilities and explicitly marks when independence can be assumed. The sample uses a 5% relative increase in the joint probability and a $25 per-ticket cap. These are demo settings. Replay uses one reservation per request and has no persisted exchange state, partial-fill sizing, live data, or network connection.

## Replay a higher payout

```powershell
python replay.py fixtures/payout-target.json --max-ticket-cents 12000 --max-total-cents 12000
```

The demo's $10 stake and $120 total return correspond to +1100 and $110 of maker liability. The first ticket qualifies under the synthetic pricing and risk caps. The second returns `target_exceeds_pricing_limit`. Omitting the flags uses the smaller default demo limits. The target is a gross total including stake, before venue fees. It does not come from a competing offer feed.

## Sandbox access

Run `python sandbox_check.py` in an interactive terminal. Use sandbox credentials. The program prints statuses and leaves credentials in memory. HTTP 401 at login points to sandbox credentials or access. A successful login followed by an HTTP 401 or 403 at the parlay step calls for checking account access and the API path. A successful configuration check still leaves socket registration, supported strikes, RFQ receipt, and quote submission to verify.

The [Parlay integration guide](https://docs.prophetx.co/docs/prophetx-parlay-price-quotingconfirmation-integration) covers strike registration and available channels. The [Core 2.0 sandbox notes](https://docs.prophetx.co/changelog/december-10-december-17-2026-sandbox-updates-core-20) specify a fixed v2 offer endpoint for sandbox RFQs.

## RFQ listener results

Run `python sandbox_check.py --listen` after installing `requirements.txt`.

- **RFQ channel subscription acknowledged** means the WebSocket provider accepted the channel subscription.
- **Sandbox RFQ received** confirms delivery of a request. The listener prints only the leg count.
- **Subscription verified. No RFQ arrived** means the channel is working, but the 90-second window had no observed request. ProphetX only delivers RFQs for registered supported strikes. Strike registration and controlled request generation remain separate setup steps.
- **No RFQ broadcast channel was authorized** means socket registration returned without an RFQ channel. Check sandbox parlay access with ProphetX if it persists.

If you see **Skipped RFQ without market strikes**, the socket delivered a request, but the listener could not find a usable legs array. It checks direct messages and nested payloads, including base64-encoded JSON. Share the **Payload fields** line so we can identify the format. The diagnostic excludes payload values.

## One-off sandbox offer

Select two known pregame moneyline strike IDs from different sandbox events. They must be registered for RFQ delivery. Start the one-off listener, then create an RFQ for that exact pair from a separate sandbox participant account.

```powershell
python sandbox_check.py --offer-once STRIKE_ID_1 STRIKE_ID_2
```

The offer uses synthetic odds of +300, a 15-second validity window, and caps the participant stake at $1. The listener ends after the first submission attempt and sends no confirmation. Treat an HTTP timeout as an unknown outcome and inspect the sandbox before retrying. See the [Core 2.0 update](https://docs.prophetx.co/changelog/december-10-december-17-2026-sandbox-updates-core-20) for the fixed offer endpoint.

## One-account randomized RFQ test

Run `python sandbox_check.py --bot-offer-once` and enter your sandbox keys at the hidden prompts. It waits up to 90 seconds for two game moneyline legs on separate events, verifies that the events have not started, and attempts at most one capped synthetic sandbox offer. This test does not register strikes or create a participant RFQ. A timeout means no qualifying request was observed during that run.

On timeout, the one-off listener reports how many RFQs arrived and how many had two readable legs. Zero total indicates a quiet feed during the window. A positive two-leg count with zero eligible offers means those requests did not establish the required pregame moneyline pair.

A `Sandbox RFQ skipped` line gives the eligibility reason for a readable candidate. `event_not_verified_pregame` means the event record was absent, not in the pregame status, or was scheduled to have started. `strike_not_found_in_game_moneyline` means the current market response did not establish the exact selection as a game moneyline.

Market-verification diagnostics distinguish missing event lists, invalid or timezone-free scheduled times, and missing maps or market lists. A skipped request never proceeds to the offer endpoint.

For a longer one-account run, use `python sandbox_check.py --bot-offer-once --wait-seconds 600`. This allows up to ten minutes for a match and avoids re-entering keys for multiple short runs.

## Diagnose fixtures without waiting

Run `python sandbox_check.py --check-fixtures` at the project terminal. It makes read-only fixture requests and checks a sample of up to ten pregame events. Success verifies the market parser and local offer builder against actual sandbox fixture data. It leaves the RFQ submission endpoint untested. Failure describes whether the issue is event availability, market response structure, or eligibility in the sample.

For an unexpected market verification response, use the fixture preflight before rerunning the listener. It now names `get_sport_events` or `get_multiple_markets` when the underlying request fails. It displays the HTTP status or exception type without response bodies, credentials, or account identifiers.

Fixture preflight now samples up to 30 upcoming pregame events. If it reports zero matching event keys, inspect the market response shape or batch query. Matching event keys with zero usable moneylines point to coverage or the selection format.

A saved-key run uses the Windows account that created the credential. If the credential cannot be loaded, verify that the requirements are installed and save the keys again from that same Windows account. The project never needs the key values in Git, command arguments, or status output.

When event keys match but no legs qualify, **Market shape counts** reports market rows, moneyline rows, and selection rows. Use these counts to distinguish coverage from parsing.

The sandbox can group selection objects in nested lists. Both preflight and RFQ validation now read flat and grouped selection rows. Run saved-key checks in the signed-in user's VS Code terminal if a separate automation shell cannot access Windows Credential Manager.

Run `python sandbox_check.py --check-coverage --saved-keys` from the signed-in Windows user's terminal to check registered sandbox strikes. A zero result means no explicit registrations were returned. It does not negate earlier confirmed RFQ delivery from the sandbox feed.

Use `python sandbox_check.py --register-test-pair --saved-keys` to add the selected test pair on the sandbox account. This command changes the sandbox supported-strike list. Run `--check-coverage` for a read-only check.

Run `python -m unittest test_sandbox_offer` to verify the local confirmation payload. This exercises the maker-side price and stake checks without contacting ProphetX.

Before troubleshooting an offer rejection, run `--check-coverage --saved-keys` to verify whether sandbox cash covers the $3 test liability. If it does, the exchange's rejection code is still needed to distinguish request validity, offer fields, and venue eligibility.

For a controlled test, `--register-test-pair` now prints the game and selection labels to use in the sandbox participant's parlay slip. Keep the quoter listening while the participant requests pricing. Do not accept the ticket while testing offer submission alone.

Core 2.0 sandbox quotes send price probabilities on the first request. For the fixed +300 test, the parlay price is 0.25 and each leg is 0.5. The checker requires success and an order UUID to report an acknowledgment. It reports price bounds when available and stops on rejection.

The optional `--confirm-test-fill` flag requires a one-off sandbox offer mode. Standard offer tests stop at acknowledgment. The confirmation mode stops if the response has a warning, lacks an order UUID, or has unexpected maker-side price or liability. It needs live sandbox verification before use beyond a controlled test.

Fixture preflight now reruns the same filtered requests used by the RFQ handler after discovering a known pregame pair. If the known pair fails, debug the event query or response before relying on randomized RFQs.

A price rejection can print `price bounds: <lower>, <upper>` when both values
appear in the response's explicit offer-price range. Signs and recognized units
are retained. If no bounds are printed, the redacted message can still show
recognized terms such as `exchange grid`, `contract`, or `price ladder`.

Run `python sandbox_check.py --controlled-offer-once --wait-seconds 600 --saved-keys` to select and register a current test pair and wait for an RFQ for those exact selections. Open only the printed sandbox events in the participant account. Request pricing first so quote acknowledgment can be checked independently.

The second sandbox account showed a $0.00 balance and a single-trade slip for the verified Auckland FC and Sahaja Yamalapalli moneylines. The slip exposed Market Order and Limit Order, and selecting the second event did not produce a two-leg ticket. The listener subscribed, but this browser check generated no controlled RFQ and placed no trade. Confirm the sandbox parlay entry point, account entitlement, and test funding with ProphetX. Ask whether support can generate a request for a fresh pair if the web flow is unavailable. The documented affiliate quote endpoint requires a separate credential, and the ISV participant flow uses ISV authentication.

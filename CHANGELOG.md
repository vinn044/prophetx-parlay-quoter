# Changelog

## First local replay milestone

- Added `replay.py` for two-leg pregame moneyline pricing and liability accounting with synthetic inputs. Prices are rounded to whole American odds before computing liability.
- Added `fixtures/demo.json` with a quote, a fill that retains liability, a request that exceeds the total cap, a settlement, and a stale request.
- Added the run command to `README.md` and decision explanations to `docs/DEBUGGING.md`.
- Verified the fixture with Python 3.12. The sandbox adapter, durable state, and exchange reconciliation remain open.

## Payout targets and sandbox access check

- Added an optional synthetic total-return target and report the actual rounded payout and liability. Targets above the model's maximum price are skipped. The same ticket and total liability checks apply to targeted quotes.
- Added `fixtures/payout-target.json` with a $10 stake returning $120 and a second $120 request rejected by the pricing limit.
- Added `sandbox_check.py` to verify sandbox login and retrieve the parlay WebSocket configuration without storing credentials or placing orders. The network probe requires the owner's sandbox keys. RFQ subscription and offer submission are still pending.

## Sandbox listener

- Added `sandbox_listener.py` and `requirements.txt`. The listener uses the sandbox connection configuration, registers the socket, subscribes to authorized RFQ broadcast channels, and distinguishes channel acknowledgment from actual RFQ receipt.
- Added `--listen` to `sandbox_check.py`. It keeps the existing login check and uses the same hidden credential prompts.
- Verified channel registration, acknowledgment, ping/pong, and RFQ handling with a simulated socket. Live sandbox subscription and RFQ delivery still need a credentialed run.

## Sandbox RFQ payload decoding

The first live sandbox listener run received a v2 RFQ with no top-level market strikes. The listener now recognizes a nested object, JSON string, or base64-encoded JSON in the provider's payload envelope. It skips requests it cannot read and reports field names only. A new live run is needed to verify which format the sandbox is sending.

## One-off sandbox offer

- Added `sandbox_offer.py` and `sandbox_check.py --offer-once STRIKE_ID STRIKE_ID`. The mode waits for the exact selected pair, checks separate events, and submits one fixed +300 offer with up to $1 in participant stake and $3 in maker liability. Both synthetic leg prices are +100.
- The offer method uses the fixed Core 2.0 sandbox endpoint. It does not accept a host or callback URL from an RFQ.
- Verified selection, liability, payload shape, and callback invocation with simulated data. Exchange acknowledgment remains to be verified with sandbox credentials and a controlled ticket.

## Randomized RFQ test with one account

- Added `--bot-offer-once` to wait for a sandbox RFQ and verify two distinct pregame events and game moneyline strikes with Trading API market data.
- The test uses the same +300 price, $1 participant stake cap, and $3 liability cap as the controlled one-off. It sends at most one offer and no confirmation.
- Verified eligible and ineligible metadata with simulated Trading API responses. Live metadata and offer acknowledgment still require a sandbox run.

## First randomized sandbox run

- Verified in VS Code that login and subscription succeeded. The listening window expired without an eligible two-strike request, so no offer was submitted.
- Added timeout counts for RFQs observed and RFQs with two readable legs to distinguish a quiet feed from requests that failed the test eligibility checks.

## Randomized run with RFQ counts

- Observed five sandbox RFQs, including one with two readable legs. No offer was submitted because no RFQ passed the eligibility checks.
- Added a reason code for readable candidates that fail the checks. Codes identify duplicate events, unsupported outcomes or lines, missing pregame verification, and selections absent from the game moneyline market. No account or strike IDs are printed.

## Sandbox market verification response

- The live diagnostic run reached market verification and stopped on an unexpected response before submitting an offer.
- Updated the event and market readers to handle wrapped and unwrapped responses, normalize string event IDs, and report missing lists or unreadable schedules as specific skip reasons. A failed validation now leaves the listener available for subsequent RFQs.

## Longer randomized test window

- The updated live sandbox run received five RFQs, none with two readable legs. No candidate reached the market parser and no offer was submitted.
- Added `--wait-seconds` so one authenticated session can wait up to ten minutes for randomized traffic. The one-off submission cap is still one offer.

## Fixture preflight independent of RFQ traffic

- Added `python sandbox_check.py --check-fixtures`. It reads current sandbox events and markets, selects two distinct pregame game moneylines from a bounded sample, and runs the existing verification and offer builder against those records.
- Verified representative success and failure responses locally. A credentialed run is still needed to validate the live exchange response. No listener, submission, or confirmation runs in this mode.

## Market endpoint error diagnostics

The longer live test saw two unsupported tickets and one market verification failure before an offer was submitted. Fixture preflight now reports the failing endpoint and HTTP status or response parsing error without printing the response body. In RFQ mode, a market read failure skips that request and keeps listening.

## Broader sandbox market sample

- The live fixture check found 154 verifiable pregame events and no usable moneyline in the initial ten-event sample.
- Preflight now samples up to 30 upcoming events in batches and reports how many returned matching market records. It accepts null or omitted moneyline lines and uses the market record to establish the instrument type without assuming home/away outcome codes.

## Local sandbox credential storage

- Added a Windows Credential Manager setup command and opt-in loading for repeated sandbox runs. The implementation uses the Windows backend explicitly and does not fall back to a plaintext store.
- Verified the save/load flow locally with a simulated vault. Actual vault setup requires the owner to enter sandbox keys on their machine once.

## Sandbox market coverage diagnostics

- Live preflight matched 30 of 30 sandbox event IDs and found zero usable moneyline legs.
- Added aggregate counts for market rows, moneyline rows, and selection rows. These distinguish missing coverage from a selection schema mismatch without printing response bodies or IDs.

## Grouped sandbox moneyline selections

- Verified saved credentials work from the VS Code terminal under the signed-in Windows user. The automation shell could not load that user's credential.
- Observed 109 game moneyline market rows and 218 selection groups. The sandbox places selection objects inside lists, while the original parser expected flat selection rows.
- Updated both fixture preflight and offer eligibility to read grouped and flat selections through the same parser.

Live verification passed with the saved-key fixture check. The parser selected two actual sandbox pregame moneyline legs and built the offer locally. The randomized listener also ran with saved keys and rejected unsupported or non-verified pregame requests. Exchange offer acknowledgment remains pending.

## High-level status note

Added `docs/STATUS.md` and linked it from the README. The status note explains the sandbox milestones, the grouped-selection fix, and the remaining offer and fill checks in plain language.

## Coverage check

Added a read-only `--check-coverage` mode to report the number of registered sandbox strikes without printing IDs or updating the account. The mode reports the first page and whether additional pages exist.

## Register a verified sandbox test pair

The live coverage check returned zero registered strikes. Added `--register-test-pair` to register only two currently verified pregame moneyline selections, then read the coverage list to confirm they were added. This uses sandbox endpoints and does not post an offer.

Live registration passed. ProphetX returned zero supported strikes before setup and returned both selected strikes after registration.

## Local confirmation contract

Added a local confirmation builder and regression checks for the capped synthetic offer. It checks the selected parlay, exact legs, mirrored price, validity window, and maker-side stake before constructing a confirmation. The one-off sandbox listener still stops at submission and does not send this confirmation.

## First real sandbox offer attempt

After registration, the bot received a qualifying request and reached the actual sandbox offer endpoint. ProphetX returned HTTP 400. Added a rejection diagnostic that outputs known error codes and relevant field names without printing raw error bodies or request identifiers.

The sandbox offer payload now carries the documented optional signature when supplied in an RFQ. The local confirmation builder requires and includes the order UUID from ProphetX's confirmation event. Both changes are scoped to sandbox code and do not enable any production requests.

## Offer rejection triage

The coverage check now reports whether available sandbox cash covers the $3 test liability without printing the balance. This separates a possible wallet shortfall from payload or request validation before waiting for another RFQ.

## Offer timing and confirmation units

- Verified from the live sandbox that its cash covers the $3 test liability and that two strikes are registered.
- Added pre-submission elapsed time and recognized registration or signature error hints. This helps distinguish a slow market lookup from exchange validation without exposing credentials or response bodies.
- Corrected local confirmation probabilities to use participant-side stake for the probability tier while retaining maker-side liability for the confirmation safety check.

## Controlled sandbox reproduction

The pair registration command now prints the public game and selection labels for both registered legs. A sandbox participant or ProphetX support can request those same legs, which gives us a reproducible test without waiting indefinitely for randomized requests. The command does not create a participant order.

The funded sandbox retry reached the offer endpoint again and returned `HTTP 400 (invalid_params)`. Expanded the bounded diagnostic to report recognized words from exchange error details, elapsed local time, actual stake cap, and signature presence. Raw bodies, IDs, and signature values stay out of terminal output.

## Sandbox offer price validation

A real sandbox rejection identified the offer price as outside the accepted range. Added a single retry for a definite validation rejection with an explicitly recognized probability or cents range. The retry sends the same +300 gross payout and $1 stake cap with the joint and leg prices in the indicated units. It never retries network or ambiguous errors. Tests verified equivalence and the rejection guard locally. Exchange acknowledgment still needs live verification.

## Capped sandbox confirmation path

- Added an opt-in `--confirm-test-fill` mode for a one-off sandbox offer. It requires the private confirmation channel and an acknowledged order UUID, checks the original payout and liability when selected, and waits for the matching finalized event.
- Tested locally that unrelated orders are ignored and duplicate selection messages do not send duplicate confirmations. Actual selection, confirmation price encoding, and finalization are still unverified on ProphetX.

- Added a simulated socket regression test that exercises subscription to the RFQ and private channels, ignores early or unrelated messages, and verifies the listener stops quoting after its first acknowledged offer.

## Verify the exact market lookup used for offers

Fixture preflight now re-reads its selected pair through the same filtered event and market endpoints the live RFQ handler uses. This checks whether the live lookup itself can verify a known pregame pair. Earlier fixture checks reused the unfiltered sample and could not verify this distinction.

The exact filtered market lookup passed on live sandbox data. The test suite also now covers price conversion without resizing exposure and the full socket sequence through a simulated finalized event.

The newest live attempt reached the offer endpoint in 1.31 seconds and was again rejected for the price. No alternate price was submitted because the diagnostic found no recognized range. Added a support draft to the status document with the exact sandbox question and a request for a controlled RFQ.

## Preserve price rejection bounds in safe diagnostics

The sandbox CLI now extracts signed and decimal prices only when both numbers
are in a stated offer-price range. It preserves recognized quote units and
market terminology while redacting unknown words, identifiers, and credentials.
The diagnostic does not change how or when offers are submitted.

## Core 2.0 sandbox price fix

ProphetX Integration Support confirmed that the Core 2.0 offer endpoint expects probabilities between zero and one on a 0.0001 grid. The sandbox test now sends 0.25 for the parlay and 0.5 per leg. This represents the same +300 payout and the same $1 participant stake cap and 15-second validity. The old range-based retry was removed. The checker requires explicit success and an order UUID before reporting acknowledgment. Local tests passed. The actual confirmation price and fill still require a controlled sandbox test.

The corrected live sandbox run authenticated and subscribed. It received 39 RFQs, including 22 with two readable legs, but none met the two-event pregame moneyline test criteria. The run ended without a submission. A controlled RFQ is the next way to verify the probability payload against the exchange.

## Controlled quote test

Added a sandbox command that selects and registers two verified pregame moneylines, prints their labels and public event links, and listens for that exact pair. It rechecks eligibility before submitting and stops after one acknowledgment by default.

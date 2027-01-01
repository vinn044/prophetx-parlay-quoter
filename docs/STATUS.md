# Project status

## Where we are

The project can sign in to ProphetX sandbox, receive parlay requests, read real sandbox market data, and build a test offer locally. Sending an offer that ProphetX acknowledges is the next milestone.

| Step | Status |
| --- | --- |
| Save and reuse sandbox credentials | Verified from the signed-in user's VS Code terminal with Windows Credential Manager. |
| Receive sandbox parlay requests | Verified on the live sandbox WebSocket. |
| Identify eligible moneyline legs | Verified against live sandbox fixtures after fixing grouped selection parsing. |
| Build the offer payload | Verified locally with actual sandbox market data. |
| Register test selections | Verified. ProphetX confirmed both sandbox moneyline selections were added. |
| Submit an offer and receive acknowledgment | Reached the live sandbox endpoint. The first eligible offer was rejected with HTTP 400. Subsequent runs identified the offer price field. The sandbox price encoding remains unresolved. |
| Confirm a selected offer and reconcile the fill | Capped confirmation and finalization are wired and tested locally. Live sandbox verification is pending. |
| Quote real customers | Pending a completed sandbox integration, a live pricing source, and ProphetX production approval. |

## What changed

The sandbox returned markets for every sampled game, but its moneyline selections were grouped inside lists. The original parser expected a flat list and found zero usable selections. After the fix, the read-only fixture check picked two actual pregame moneyline legs and built a test quote locally.

The latest randomized offer run received seven requests. Three had two readable legs. Two used unsupported lines and one could not be verified as pregame. The bot submitted zero offers.

The account had zero explicitly registered selections. We registered two verified sandbox moneylines and confirmed both appear in the coverage list.

## What happens next

Diagnose the sandbox offer rejection, then verify that ProphetX acknowledges a corrected offer. The current test uses synthetic +300 odds and accepts up to $1 in participant stake, with up to $3 of test liability.

See [CHANGELOG.md](../CHANGELOG.md) for implementation details and [DEBUGGING.md](DEBUGGING.md) for run commands and terminal messages.

The diagnostic retry received 12 sandbox requests, including three readable two-leg requests. All three were outside the supported market scope, so no second offer was sent. A controlled sandbox request for two pregame moneylines would let us reproduce the exchange rejection on demand.

The live coverage check confirmed enough sandbox cash for the $3 test liability. The offer retry is checking exchange validation rather than wallet funding. The local confirmation test now follows ProphetX's separate participant-stake and maker-liability units.

The balance check passed, and the next real offer attempt was rejected with HTTP 400 and `invalid_params`. The diagnostic now captures recognized rejection details while redacting unknown words and values. Exact field validation remains unresolved.

The latest live retry identified the rejected field as the offer price. The test can now retry once when the rejection explicitly supplies a recognized price range. The retry uses the same payout and liability. Sandbox acknowledgment is still pending.

The capped confirmation flow is wired as an opt-in sandbox mode. Local tests verify matching the order and avoiding a duplicate confirmation. Live testing still requires an acknowledged offer, participant selection, and exchange finalization.

The live filtered fixture check passed with saved keys. It successfully re-read a known pregame pair through the offer handler's endpoints and built the offer locally. A randomized request skipped as pregame-unverified does not establish a general outage or query failure.

## Latest live offer attempt

The offer handler processed a qualifying request in 1.31 seconds and sent the capped +300 offer. ProphetX rejected the offer price with HTTP 400 and `invalid_params`. The diagnostic did not recover a recognized numeric range, so the attempt stopped without an alternate submission. The sandbox has already confirmed sufficient cash for the $3 test liability, and the live fixture preflight verified the exact event and market lookups used for this attempt.

The next useful exchange test needs a documented Core 2.0 price encoding or a controlled request so we can inspect the rejection consistently. The confirmation path now has six local tests across the listener, payload validation, and price retry. No accepted live sandbox quote or fill has been recorded.

### Draft for ProphetX Integration Support

Hi ProphetX Integration Support,

I am testing a Parlay Quoter on the Core 2.0 sandbox. Sandbox authentication, strike registration, the RFQ WebSocket, and the fixture lookups are working. A two-leg pregame moneyline RFQ reached our handler, which sent a single offer to `POST /parlay/sp/v2/orders/offers` after about 1.3 seconds. The sandbox rejected it with HTTP 400 and `invalid_params` for the offer price.

The test offer sends `price: 300` for +300 American odds, `max_risk: 1`, a 15-second validity period in Unix nanoseconds, and two per-leg `estimated_price` values of 100. Sandbox cash covers the $3 projected liability. Could you confirm the exact Core 2.0 sandbox units and valid ranges for `price` and `estimated_price[].price`, with an example accepted REST offer? Is there a way for your team to generate a controlled two-leg pregame moneyline RFQ for this sandbox account so we can verify the correction?

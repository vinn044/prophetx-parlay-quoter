"""Build a single capped sandbox offer for a preselected pair of strikes."""

from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation, ROUND_FLOOR

OFFER_PATH = "/parlay/sp/v2/orders/offers"


def build_test_offer(payload, strike_ids, now_ns):
    strikes = payload["market_strikes"]
    if len(strikes) != 2 or any(not isinstance(strike, dict) for strike in strikes):
        return None
    if {strike.get("strike_id") for strike in strikes} != strike_ids:
        return None
    events = [strike.get("sport_event_id") for strike in strikes]
    if not all(events) or events[0] == events[1]:
        return None
    if any(strike.get("strike") not in (None, 0) for strike in strikes):
        return None

    parlay_id = payload.get("parlay_id")
    try:
        quantity = Decimal(str(payload.get("quantity")))
    except InvalidOperation:
        return None
    if not isinstance(parlay_id, str) or not parlay_id or not quantity.is_finite():
        return None
    stake = min(quantity, Decimal("1.00")).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
    if stake <= 0:
        return None

    body = {
        "parlay_id": parlay_id,
        "offers": [{
            "price": 0.25,
            "max_risk": float(stake),
            "valid_until": now_ns + 15_000_000_000,
            "estimated_price": [
                {"strike_id": strike["strike_id"], "price": 0.5}
                for strike in strikes
            ],
        }],
    }


    signature = payload.get("signature")
    if isinstance(signature, str) and signature:
        body["signature"] = signature
    return body


def market_selections(market):
    """Yield selections from flat rows or grouped sandbox rows."""
    for group in market.get("selections") or []:
        for selection in group if isinstance(group, list) else [group]:
            if isinstance(selection, dict):
                yield selection


def verified_pair(payload, market_request):
    """Return verified strike IDs or a diagnostic reason."""
    strikes = payload.get("market_strikes", [])
    if len(strikes) != 2 or any(not isinstance(leg, dict) for leg in strikes):
        return (None, "wrong_leg_count")
    event_ids = [leg.get("sport_event_id") for leg in strikes]
    strike_ids = [leg.get("strike_id") for leg in strikes]
    if any(type(event_id) is not int or event_id <= 0 for event_id in event_ids):
        return (None, "invalid_event_id")
    if any(not isinstance(strike, str) or not strike for strike in strike_ids):
        return (None, "invalid_strike_id")
    if len(set(event_ids)) != 2 or len(set(strike_ids)) != 2:
        return (None, "duplicate_event_or_strike")
    if any(leg.get("strike") not in (None, 0) for leg in strikes):
        return (None, "unsupported_outcome_or_line")

    ids = ",".join(map(str, event_ids))
    event_response = market_request(f"/partner/mm/get_sport_events?event_ids={ids}")
    event_data = event_response.get("data", event_response)
    event_rows = event_data.get("sport_events") if isinstance(event_data, dict) else event_data
    if not isinstance(event_rows, list):
        return None, "event_response_missing_event_list"
    starts = {}
    for event in event_rows:
        if not isinstance(event, dict):
            continue
        event_id = event.get("event_id", event.get("id"))
        if str(event_id) not in {str(value) for value in event_ids}:
            continue
        if event.get("status") != "not_started" or event.get("sub_type"):
            continue
        try:
            start = datetime.fromisoformat(event["scheduled"])
        except (KeyError, TypeError, ValueError):
            return None, "event_schedule_unreadable"
        if start.tzinfo is None:
            return None, "event_schedule_missing_timezone"
        starts[int(event_id)] = start
    if not all(event_id in starts and starts[event_id] > datetime.now(UTC) for event_id in event_ids):
        return None, "event_not_verified_pregame"

    market_response = market_request(f"/partner/v4/mm/get_multiple_markets?event_ids={ids}")
    markets_by_event = market_response.get("data", market_response)
    if not isinstance(markets_by_event, dict):
        return None, "market_response_missing_event_map"
    for event_id, strike_id in zip(event_ids, strike_ids):
        event_markets = markets_by_event.get(str(event_id), [])
        if isinstance(event_markets, dict):
            event_markets = event_markets.get("markets", [])
        if not isinstance(event_markets, list):
            return None, "market_response_missing_market_list"
        if not any(
            market.get("type") == "moneyline"
            and market.get("sub_type") in (None, "", "moneyline")
            and any(selection.get("strike_id") == strike_id
                    for selection in market_selections(market))
            for market in event_markets
        ):
            return (None, "strike_not_found_in_game_moneyline")
    if any(starts[event_id] <= datetime.now(UTC) for event_id in event_ids):
        return (None, "scheduled_start_passed")
    return set(strike_ids), None


def check_sandbox_fixtures(market_request, now_ns, on_pair=None):
    """Check real sandbox fixtures without waiting for an RFQ or posting an offer."""
    response = market_request("/partner/mm/get_sport_events")
    data = response.get("data", response)
    events = data.get("sport_events") if isinstance(data, dict) else data
    if not isinstance(events, list):
        return "Event lookup did not return a sport_events list."

    pregame = {}
    for event in events:
        if not isinstance(event, dict) or event.get("status") != "not_started" or event.get("sub_type"):
            continue
        try:
            event_id = int(event.get("event_id", event.get("id")))
            start = datetime.fromisoformat(event["scheduled"])
        except (KeyError, TypeError, ValueError):
            continue
        if event_id > 0 and start.tzinfo is not None and start > datetime.now(UTC):
            pregame[event_id] = event

    print(f"Sandbox event lookup found {len(pregame)} verifiable pregame event(s).")
    if len(pregame) < 2:
        return "Sandbox fixtures did not provide two available pregame events."

    sample_ids = sorted(pregame, key=lambda key: datetime.fromisoformat(pregame[key]["scheduled"]))[:30]
    legs = []
    labels = []
    markets = {}
    shapes = Counter()
    for offset in range(0, len(sample_ids), 10):
        batch = sample_ids[offset:offset + 10]
        ids = ",".join(map(str, batch))
        response = market_request(f"/partner/v4/mm/get_multiple_markets?event_ids={ids}")
        batch_markets = response.get("data", response)
        if not isinstance(batch_markets, dict):
            return "Market lookup did not return an event-keyed object."
        markets.update(batch_markets)
        if not any(str(event_id) in batch_markets for event_id in batch):
            field_names = sorted(key for key in batch_markets if key in ("markets", "events", "items", "data"))
            print(f"Market batch returned no matching event keys. Recognized wrapper fields: {field_names}.")
        for event_id in batch:
            event_markets = batch_markets.get(str(event_id), [])
            if isinstance(event_markets, dict):
                event_markets = event_markets.get("markets", [])
            if isinstance(event_markets, list):
                shapes["market_rows"] += len(event_markets)
                for market in event_markets:
                    if isinstance(market, dict) and market.get("type") == "moneyline":
                        shapes["moneyline_rows"] += 1
                        selections = market.get("selections")
                        if isinstance(selections, list):
                            shapes["moneyline_selection_rows"] += len(selections)
                            if market.get("sub_type") in (None, "", "moneyline"):
                                shapes["supported_subtype_rows"] += 1
                            for selection in selections:
                                shapes[f"selection_item_{type(selection).__name__}"] += 1
                                if isinstance(selection, list) and selection:
                                    shapes[f"selection_inner_{type(selection[0]).__name__}"] += 1
                                if isinstance(selection, dict):
                                    for key in sorted(selection.keys())[:12]:
                                        if key.isidentifier() and len(key) <= 32:
                                            shapes[f"selection_field_{key}"] += 1
                                if isinstance(selection, dict):
                                    for field in ("strike_id", "line_id", "strike", "outcome_id", "price", "id"):
                                        if field in selection:
                                            shapes[f"selection_{field}_{type(selection[field]).__name__}"] += 1
                                    if isinstance(selection.get("strike_id"), str) and selection["strike_id"]:
                                        shapes["usable_strike_ids"] += 1
                                    if selection.get("strike") in (None, 0):
                                        shapes["zero_or_missing_line"] += 1
                        else:
                            shapes["moneyline_without_selection_list"] += 1

            if not isinstance(event_markets, list):
                continue
            strike = next((
                selection
                for market in event_markets
                if isinstance(market, dict) and market.get("type") == "moneyline"
                and market.get("sub_type") in (None, "", "moneyline")
                for selection in market_selections(market)
                if isinstance(selection, dict) and selection.get("strike") in (None, 0)
                and isinstance(selection.get("strike_id"), str) and selection["strike_id"]
            ), None)
            if strike is not None:
                legs.append({"sport_event_id": event_id, "strike_id": strike["strike_id"]})
                event = pregame[event_id]
                event_name = event.get("display_name") or event.get("name") or "sandbox event"
                selection_name = strike.get("name") or strike.get("display_name") or "moneyline selection"
                labels.append(" ".join(f"{event_name} / {selection_name}".split())[:180])
            if len(legs) == 2:
                break
        if len(legs) == 2:
            break
    if len(legs) != 2:
        matched = sum(str(event_id) in markets for event_id in sample_ids)
        print("Market shape counts: " + ", ".join(f"{key}={value}" for key, value in sorted(shapes.items())))
        return (f"Market lookup matched {matched}/{len(sample_ids)} sampled event keys "
                f"and found {len(legs)} usable moneyline leg(s).")

    payload = {"parlay_id": "local-preflight", "quantity": 1, "market_strikes": legs}

    pair, reason = verified_pair(payload, market_request)
    if pair is None:
        return f"Fixture verification skipped the sampled pair: {reason}."
    if build_test_offer(payload, pair, now_ns) is None:
        return "Verified fixtures did not produce a test offer payload."
    if on_pair is not None:
        on_pair(pair)
        for index, (leg, label) in enumerate(zip(legs, labels), start=1):
            print(f"Controlled sandbox test leg {index}: {label}", flush=True)
            print(f"Sandbox event: https://sandbox.prophetx.dev/event/{leg['sport_event_id']}", flush=True)
    return None


def build_test_confirmation(submission, event, now_ns):
    """Build a confirmation only for the exact capped synthetic sandbox offer."""
    offer = submission["offers"][0]
    if event.get("parlay_id") != submission["parlay_id"]:
        return None
    order_uuid = event.get("order_uuid")
    if not isinstance(order_uuid, str) or not order_uuid:
        return None
    probability = Decimal(str(offer["price"]))
    maker_probability = 1 - probability
    legacy_maker_odds = -(maker_probability / probability) * 100
    if event.get("price") not in (float(maker_probability), float(legacy_maker_odds)):
        return None
    legs = event.get("market_strikes")
    if not isinstance(legs, list) or len(legs) != 2 or any(not isinstance(leg, dict) for leg in legs):
        return None
    expected = {leg["strike_id"] for leg in offer["estimated_price"]}
    if {leg.get("strike_id") for leg in legs} != expected:
        return None
    expiry = event.get("valid_until")
    if type(expiry) is not int or min(expiry, offer["valid_until"]) <= now_ns:
        return None
    try:
        quantity = Decimal(str(event.get("quantity")))
    except InvalidOperation:
        return None
    max_liability = Decimal(str(offer["max_risk"])) * maker_probability / probability
    if not quantity.is_finite() or not 0 < quantity <= max_liability:
        return None
    return {
        "action": "accept",
        "order_uuid": order_uuid,
        "confirmed_price": event["price"],
        "confirmed_quantity": None,
        "price_probability": [{
            "max_risk": offer["max_risk"],
            "strikes": [{"strike_id": leg["strike_id"], "probability": 0.5} for leg in legs],
        }],
    }


def acknowledged_order_uuid(response):
    """Require explicit success and the identifier of the accepted offer."""
    body = response.get("data", response)
    flags = (response.get("success"), body.get("success"))
    if False in flags or not any(flag is True for flag in flags):
        raise ValueError("Sandbox did not acknowledge the offer.")
    order_uuid = body.get("order_uuid") or response.get("order_uuid")
    if not order_uuid:
        offers = body.get("offers", response.get("offers"))
        if isinstance(offers, list) and len(offers) == 1 and isinstance(offers[0], dict):
            order_uuid = offers[0].get("order_uuid")
    if not isinstance(order_uuid, str) or not order_uuid.strip():
        raise ValueError("Acknowledgment did not contain a sandbox order UUID.")
    return order_uuid


class SandboxTestFill:
    """Track just one acknowledged offer and one exchange confirmation."""

    def __init__(self):
        self.offer = None
        self.order_uuid = None

    def track(self, offer, response):
        self.order_uuid = acknowledged_order_uuid(response)
        self.offer = offer

    def handle(self, event_name, event, now_ns, send_confirmation):
        if not isinstance(event, dict) or event.get("order_uuid") != self.order_uuid:
            return None
        if event_name == "price.confirm.new" and self.offer is not None:
            confirmation = build_test_confirmation(self.offer, event, now_ns)
            self.offer = None
            if confirmation is None:
                print("Sandbox selection did not match the original offer, price, or safety limits.")
                return 1
            send_confirmation(confirmation)
            print("Sandbox confirmation submitted. Waiting for the finalized order.", flush=True)
        elif event_name == "order.finalized" and self.offer is None:
            if event.get("status") == "finalized":
                print("ProphetX reported the sandbox order finalized.")
                return 0
            print("ProphetX reported a sandbox finalization without a verified fill.")
            return 1
        return None

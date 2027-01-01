"""Replay synthetic parlay requests without opening a network connection."""

import argparse
import json
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path


def quote(request, event_time):
    legs = request["legs"]
    if len(legs) != 2 or any(
        leg["market"] != "moneyline" or not leg["pregame"] for leg in legs
    ):
        return {"reason": "unsupported_legs"}
    if legs[0]["event_id"] == legs[1]["event_id"] or not request["independent"]:
        return {"reason": "independence_not_established"}
    if any(not 0 <= event_time - leg["observed_at"] <= 30 for leg in legs):
        return {"reason": "stale_or_future_price"}

    probabilities = [leg["fair_probability"] for leg in legs]
    if any(not 0 < probability < 1 for probability in probabilities):
        return {"reason": "invalid_probability"}
    stake = request["stake_cents"]
    if type(stake) is not int or stake <= 0:
        return {"reason": "invalid_stake"}

    fair_probability = probabilities[0] * probabilities[1]
    offer_probability = min(fair_probability * Decimal("1.05"), Decimal("0.99"))
    profit_multiple = 1 / offer_probability - 1
    target = request.get("target_return_cents")
    if target is not None:
        if type(target) is not int or target <= stake:
            return {"reason": "invalid_target_return"}
        target_multiple = Decimal(target - stake) / stake
        if target_multiple >= 1:
            target_odds = (target_multiple * 100).to_integral_value(rounding=ROUND_CEILING)
            target_multiple = target_odds / 100
        else:
            target_odds = (100 / target_multiple).to_integral_value(rounding=ROUND_FLOOR)
            target_multiple = 100 / target_odds
        if target_multiple > profit_multiple:
            return {"reason": "target_exceeds_pricing_limit"}
        profit_multiple = target_multiple
    if profit_multiple >= 1:
        american_odds = int((100 * profit_multiple).to_integral_value(rounding=ROUND_FLOOR))
        quoted_multiple = Decimal(american_odds) / 100
    else:
        american_odds = -int((100 / profit_multiple).to_integral_value(rounding=ROUND_CEILING))
        quoted_multiple = Decimal(100) / abs(american_odds)
    if target is not None:
        american_odds = int(target_odds) if target_multiple >= 1 else -int(target_odds)
        quoted_multiple = target_multiple
    liability = int((stake * quoted_multiple).to_integral_value(rounding=ROUND_CEILING))
    return {
        "american_odds": american_odds,
        "fair_probability": str(fair_probability),
        "liability_cents": liability,
        "total_return_cents": stake + int((stake * quoted_multiple).to_integral_value(rounding=ROUND_FLOOR)),
    }


def replay(events, max_ticket_cents, max_total_cents):
    seen_requests = set()
    open_quotes = {}
    filled_requests = set()
    for event in events:
        request_id = event["request_id"]
        kind = event["kind"]
        if kind == "request":
            if request_id in seen_requests:
                yield {"request_id": request_id, "decision": "skip", "reason": "duplicate_request"}
                continue
            seen_requests.add(request_id)
            result = quote(event, event["time"])
            liability = result.get("liability_cents", 0)
            if liability > max_ticket_cents:
                result["reason"] = "ticket_limit"
            elif liability + sum(open_quotes.values()) > max_total_cents:
                result["reason"] = "total_limit"
            decision = "skip" if "reason" in result else "quote"
            if decision == "quote":
                open_quotes[request_id] = liability
        elif kind in {"offer_ended", "settled"}:
            can_release = kind == "settled" or request_id not in filled_requests
            released = open_quotes.pop(request_id, 0) if can_release else 0
            if kind == "settled":
                filled_requests.discard(request_id)
            decision = "release" if released else "ignore"
            result = {"released_cents": released}
        elif kind == "filled":
            if request_id in open_quotes:
                filled_requests.add(request_id)
            decision = "hold" if request_id in filled_requests else "ignore"
            result = {}
        else:
            raise ValueError(f"Unknown replay event: {kind}")
        yield {
            "request_id": request_id,
            "decision": decision,
            "reserved_cents": sum(open_quotes.values()),
            **result,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("--max-ticket-cents", type=int, default=2500)
    parser.add_argument("--max-total-cents", type=int, default=3000)
    args = parser.parse_args()
    events = json.loads(args.fixture.read_text(encoding="utf-8"), parse_float=Decimal)
    if min(args.max_ticket_cents, args.max_total_cents) <= 0:
        parser.error("liability limits must be positive")
    for decision in replay(events, args.max_ticket_cents, args.max_total_cents):
        print(json.dumps(decision))


if __name__ == "__main__":
    main()

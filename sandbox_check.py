"""Check sandbox authentication and parlay connection configuration."""

import argparse
import gzip
import json
import re
import time
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from sandbox_credentials import load_keys, prompt_keys, save_keys

HOST = "https://api.sandbox.prophetx.dev"


class MarketReadError(ValueError):
    """A sandbox market endpoint failed before eligibility could be checked."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(path, *, payload=None, token=None):
    headers = {"Accept-Encoding": "gzip", "Accept": "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    with build_opener(NoRedirect()).open(
        Request(HOST + path, data=data, headers=headers), timeout=10
    ) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    return json.loads(body)


def offer_error_body(error):
    try:
        body = error.read(8192)
        if error.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        data = json.loads(body)
    except (AttributeError, OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _reported_price_bounds(message):
    """Read only numbers occupying both endpoints of an explicit price range."""
    amount = r"[+\-\u2212]?(?:[0-9]{1,9}(?:\.[0-9]{1,8})?|\.[0-9]{1,8})"
    unit = r"%|percent(?:age)?|probability|cents?|dollars?|decimal odds|american odds|odds"
    endpoint = rf"\$?({amount})(?:\s*({unit}))?"
    bounds = re.search(
        rf"\bbetween\s*[(\[]?\s*{endpoint}(?:\s*(?:and\b|to\b|through\b|,|[\u2013\u2014])|\s+-\s+)"
        rf"\s*{endpoint}(?![\w/:@-]|\.[0-9])",
        message[:300],
        flags=re.IGNORECASE,
    )
    if bounds is None:
        return ""
    low, low_unit, high, high_unit = bounds.groups()
    return ", ".join(
        f"{value} {units}" if units else value
        for value, units in ((low, low_unit), (high, high_unit))
    )


def offer_error_detail(data):
    """Report recognized rejection codes and field names without raw response text."""
    code = data.get("error")
    known_codes = {
        "invalid_params", "invalid_request", "invalid_legs_combination", "no_valid_market_lines",
        "parlay_not_valid", "parlay_already_exists", "wallet_insufficient_funds",
        "unauthorized", "sp_banned", "not_found", "request_timeout",
        "rate_limit_reached", "parlay_disabled",
    }
    parts = [code] if isinstance(code, str) and code in known_codes else []
    vocabulary = set("""
        a all amount american and are at be before between body cannot cap capacity
        cents close closed code exceeds expiration expired expiry failed field
        format found future greater have in incorrectly insufficient integer invalid
        is ladder less limit line lines list maker market max maximum min minimum
        missing must negative no not odds of offer offers only open order parlay
        participant passed payload positive price probability provided quantity
        range registered rejected request required risk seconds selected selection
        set should signature size small stake strike strikes than the tier time allowed specified of range
        timestamp to token too unregistered unsupported valid value wallet was
        valid_until max_risk estimated_price parlay_id order_uuid
        accepted according above adjustment after applicable around aside
        as ask away below bid by check configured constraint contract conversion core
        declared decimal defined depending deviation display dollar dollars endpoint
        equal exactly example exchange floor following for fractional from grid high
        higher if implied include inclusive increment integers internal into
        level lower match maker matching minus mode move normalized number numeric
        on or outside per percent percentage plus precision quoted raw ref reference
        relative representation rounding rule scale see server side spread step
        strict supported sandbox than threshold tick units upper using when with within
    """.split())
    for field in ("message", "detail", "reason", "description", "details", "errors"):
        value = data.get(field)
        if isinstance(value, (str, list, dict)) and value:
            if field == "message" and isinstance(value, str) and "offer price" in value.lower():
                bounds = _reported_price_bounds(value)
                if bounds:
                    parts.append("price bounds: " + bounds)
            words = re.findall(r"[A-Za-z_]+", str(value).lower())[:40]
            safe_words = [word if word in vocabulary else "[redacted]" for word in words]
            if any(word != "[redacted]" for word in safe_words):
                parts.append(f"{field}: {' '.join(safe_words)}")
    return " (" + "; ".join(parts) + ")" if parts else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", action="store_true", help="Observe RFQs for up to 90 seconds.")
    offer_modes = parser.add_mutually_exclusive_group()
    offer_modes.add_argument("--register-test-pair", action="store_true",
                             help="Register two verified sandbox moneyline strikes for RFQs.")
    offer_modes.add_argument("--controlled-offer-once", action="store_true",
                             help="Register a sandbox pair and quote only that pair.")
    offer_modes.add_argument("--check-coverage", action="store_true",
                             help="Read the account sandbox supported-strike registrations.")
    offer_modes.add_argument("--check-fixtures", action="store_true",
                             help="Check sandbox markets without listening or submitting offers.")
    offer_modes.add_argument("--bot-offer-once", action="store_true",
                             help="Quote one eligible randomized sandbox RFQ.")
    offer_modes.add_argument("--offer-once", nargs=2, metavar="STRIKE_ID",
                        help="Submit one fixed-price sandbox offer for this exact strike pair.")
    key_modes = parser.add_mutually_exclusive_group()
    key_modes.add_argument("--save-keys", action="store_true", help="Save sandbox keys in Windows Credential Manager.")
    key_modes.add_argument("--saved-keys", action="store_true", help="Read sandbox keys from Windows Credential Manager.")
    parser.add_argument("--confirm-test-fill", action="store_true",
                        help="Confirm and track one selected test offer in sandbox.")
    parser.add_argument("--wait-seconds", type=int, default=90,
                        help="Maximum time to listen, from 10 to 600 seconds.")
    args = parser.parse_args()
    quote_once = args.offer_once or args.bot_offer_once or args.controlled_offer_once
    if args.confirm_test_fill and not quote_once:
        parser.error("--confirm-test-fill requires a one-off offer mode")
    if args.save_keys:
        if args.listen or quote_once or args.check_fixtures or args.check_coverage or args.register_test_pair:
            parser.error("--save-keys is a standalone setup step")
        try:
            save_keys()
        except Exception:
            print("Sandbox keys were not saved. Check the dependency, Windows vault, and both inputs.")
            return 1
        print("Sandbox keys saved in Windows Credential Manager.")
        return 0
    if not 10 <= args.wait_seconds <= 600:
        parser.error("--wait-seconds must be between 10 and 600")
    if args.offer_once and len(set(args.offer_once)) != 2:
        parser.error("--offer-once requires two distinct strike IDs")
    if args.listen or quote_once:
        try:
            import websocket
            from sandbox_listener import SubscriptionError, listen
        except ImportError:
            print("Install the listener dependency with python -m pip install -r requirements.txt.")
            return 1

    try:
        access_key, secret_key = load_keys() if args.saved_keys else prompt_keys()
    except Exception:
        print("Sandbox keys could not be loaded. Run python sandbox_check.py --save-keys to set them up.")
        return 1
    if not access_key or not secret_key:
        print("Both sandbox keys are required.")
        return 1

    step = "Trading API login"
    try:
        login = request("/partner/auth/login", payload={
            "access_key": access_key, "secret_key": secret_key,
        })
        token = login["data"]["access_token"]
        if not isinstance(token, str) or not token:
            raise ValueError("Missing token")
        print("Trading API login succeeded.")

        def read_market(path):
            endpoint = path.partition("?")[0].rsplit("/", 1)[-1]
            try:
                result = request(path, token=token)
            except HTTPError as error:
                raise MarketReadError(f"{endpoint}: HTTP {error.code}") from None
            except (URLError, TimeoutError):
                raise MarketReadError(f"{endpoint}: network request failed") from None
            except (OSError, UnicodeError, ValueError) as error:
                raise MarketReadError(f"{endpoint}: unreadable response ({type(error).__name__})") from None
            if not isinstance(result, dict):
                raise MarketReadError(f"{endpoint}: expected a JSON object, received {type(result).__name__}")
            return result
        if args.check_coverage:
            step = "Sandbox supported-strike lookup"
            response = request("/parlay/sp/v2/supported-strikes?limit=100", token=token)
            data = response.get("data", response)
            strikes = data.get("supported_strikes")
            if not isinstance(strikes, list) or any(not isinstance(strike, str) for strike in strikes):
                print("Sandbox coverage response did not contain a supported_strikes list.")
                return 1
            step = "Sandbox test balance lookup"
            balance_response = request("/partner/v4/mm/get_balance", token=token)
            balance = Decimal(str(balance_response["data"]["balance"]))
            covers_offer = balance.is_finite() and balance >= Decimal("3")
            print("Sandbox cash covers the $3 test liability." if covers_offer
                  else "Sandbox cash does not cover the $3 test liability.")
            print(f"Sandbox supported-strike lookup found {len(strikes)} registered strike(s) on the first page.")
            if data.get("token"):
                print("Additional supported strikes are available on subsequent pages.")
            return 0
        controlled_strikes = set()
        if args.check_fixtures or args.register_test_pair or args.controlled_offer_once:
            from sandbox_offer import check_sandbox_fixtures

            step = "Sandbox fixture preflight"
            def register_test_pair(pair):
                nonlocal step
                step = "Sandbox test strike registration"
                registration_path = "/parlay/sp/v2/supported-strikes"
                request(registration_path, payload={"supported_strikes": sorted(pair)}, token=token)
                step = "Sandbox test strike registration verification"
                response = request(f"{registration_path}?limit=100", token=token)
                data = response.get("data", response)
                if not pair.issubset(data.get("supported_strikes") or []):
                    raise MarketReadError("The selected pair was not found in the first coverage page.")
                controlled_strikes.update(pair)
                print("ProphetX confirmed both sandbox test strikes are registered.")

            on_pair = register_test_pair if args.register_test_pair or args.controlled_offer_once else None
            failure = check_sandbox_fixtures(read_market, time.time_ns(), on_pair=on_pair)
            if failure:
                print(f"{step}: {failure}")
                return 1
            print("Sandbox fixtures verified and test offer built locally. No offer submitted.")
            if not args.controlled_offer_once:
                return 0
        step = "Parlay WebSocket configuration"
        config = request("/parlay/sp/v2/websocket/connection-config", token=token)
        config = config.get("data", config)
        if not config.get("key") or not (config.get("ws_host") or config.get("cluster")):
            raise ValueError("Missing WebSocket configuration")
        print("Parlay WebSocket configuration received.")
        if args.listen or quote_once:
            step = "Parlay RFQ subscription"

            def register(socket_id):
                return request(
                    "/parlay/sp/v2/websocket/register",
                    payload={"socket_id": socket_id},
                    token=token,
                )

            on_rfq = None
            on_private = None
            if quote_once:
                from sandbox_offer import (
                    OFFER_PATH, SandboxTestFill, acknowledged_order_uuid, build_test_offer, verified_pair,
                )

                strike_ids = controlled_strikes or set(args.offer_once or [])
                fill = SandboxTestFill() if args.confirm_test_fill else None

                if fill is not None:
                    def on_private(event_name, event):
                        def send_confirmation(confirmation):
                            nonlocal step
                            step = "Sandbox confirmation submission"
                            response = request("/parlay/sp/v2/orders/confirmations",
                                               payload=confirmation, token=token)
                            if response.get("success") is False:
                                raise SubscriptionError("Sandbox reported a confirmation failure.")

                        return fill.handle(event_name, event, time.time_ns(), send_confirmation)

                def on_rfq(payload):
                    nonlocal step
                    received_at = time.monotonic()
                    ids = strike_ids
                    if args.controlled_offer_once:
                        requested = {leg.get("strike_id") for leg in payload["market_strikes"] if isinstance(leg, dict)}
                        if len(payload["market_strikes"]) != 2 or requested != strike_ids:
                            return False
                    if args.bot_offer_once or args.controlled_offer_once:
                        step = "Sandbox market verification"
                        try:
                            ids, reason = verified_pair(payload, read_market)
                        except MarketReadError as error:
                            print(f"Sandbox RFQ skipped: {error}.", flush=True)
                            return False
                        if ids is None:
                            if reason != "wrong_leg_count":
                                print(f"Sandbox RFQ skipped: {reason}.", flush=True)
                            return False
                    offer = build_test_offer(payload, ids, time.time_ns())
                    if offer is None:
                        return False
                    step = "Sandbox offer submission"
                    tier = offer["offers"][0]
                    has_signature = "signature" in offer
                    print(f"Submitting sandbox offer after {time.monotonic() - received_at:.2f}s "
                          f"of local processing. Stake cap ${tier['max_risk']:.2f}, "
                          f"RFQ signature present: {has_signature}.", flush=True)
                    response = request(OFFER_PATH, payload=offer, token=token)
                    body = response.get("data", response)
                    try:
                        acknowledged_order_uuid(response)
                    except ValueError as error:
                        raise SubscriptionError(str(error)) from None
                    if response.get("warning") or body.get("warning"):
                        print("Sandbox acknowledged the offer with a warning. No confirmation sent.")
                        if fill is not None:
                            raise SubscriptionError("Offer warning requires manual sandbox review.")
                    elif fill is None:
                        print("Sandbox acknowledged the one-off offer. No confirmation sent.")
                    else:
                        fill.track(offer, response)
                        print("Sandbox acknowledged the one-off offer. Waiting for a participant.", flush=True)
                    return True

                target = "a verified pregame moneyline pair" if args.bot_offer_once else "the selected strike pair"
                print(f"Waiting for {target}. Test price +300, maximum liability $3.")

            try:
                return listen(config, register, websocket.create_connection,
                              websocket.WebSocketTimeoutException,
                              timeout=args.wait_seconds, on_rfq=on_rfq, on_private=on_private)
            except SubscriptionError as error:
                print(f"{step}: {error}")
                return 1
            except websocket.WebSocketException:
                print(f"{step} failed during WebSocket connection or communication.")
                return 1
        print("RFQ subscription is still unverified.")
    except HTTPError as error:
        detail = offer_error_detail(offer_error_body(error)) if step == "Sandbox offer submission" else ""
        print(f"{step} failed with HTTP {error.code}{detail}.")
        return 1
    except (URLError, TimeoutError):
        print(f"{step} could not reach the ProphetX sandbox.")
        return 1
    except MarketReadError as error:
        print(f"{step}: {error}.")
        return 1
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        print(f"{step} returned an unexpected response ({type(error).__name__}).")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

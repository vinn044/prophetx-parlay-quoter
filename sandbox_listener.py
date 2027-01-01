"""Observe sandbox parlay events without submitting offers."""

import base64
import binascii
import json
import re
import time
from urllib.parse import quote


class SubscriptionError(ValueError):
    """The provider refused the socket or its channel subscription."""


def rfq_payload(data):
    if isinstance(data, dict) and "payload" in data and "market_strikes" not in data:
        payload = data["payload"]
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                try:
                    payload = json.loads(base64.b64decode(payload, validate=True))
                except (binascii.Error, UnicodeError, json.JSONDecodeError):
                    return data
        if isinstance(payload, dict):
            return payload
    return data


def payload_fields(data):
    if not isinstance(data, dict):
        return type(data).__name__
    fields = sorted(key for key in data if re.fullmatch(r"[A-Za-z_]{1,48}", key))
    return ", ".join(fields[:20]) or "(none)"


def listen(config, register, connect, socket_timeout, timeout=90, on_rfq=None, on_private=None):
    host = config.get("ws_host") or f"ws-{config['cluster']}.pusher.com"
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host):
        raise SubscriptionError("Invalid WebSocket host from sandbox configuration.")

    key = quote(config["key"], safe="")
    url = f"wss://{host}/app/{key}?protocol=7&client=python&version=1.0"
    deadline = time.monotonic() + timeout
    subscriptions = set()
    rfq_channels = set()
    private_channels = {}
    pending = set()
    skipped_shapes = set()
    acknowledged_offer = False
    rfqs_seen = 0
    two_leg_rfqs = 0
    socket = connect(url, timeout=10, redirect_limit=0)
    try:
        while time.monotonic() < deadline:
            socket.settimeout(min(5, max(0.1, deadline - time.monotonic())))
            try:
                raw_message = socket.recv()
            except socket_timeout:
                continue
            if not raw_message:
                raise SubscriptionError("Sandbox closed the WebSocket.")
            message = json.loads(raw_message)
            name = message["event"]
            data = message.get("data", {})
            if isinstance(data, str):
                data = json.loads(data) if data else {}

            if name == "pusher:connection_established":
                if subscriptions:
                    raise SubscriptionError("Unexpected duplicate connection event.")
                response = register(data["socket_id"])
                response = response.get("data", response)
                channels = response["authorized_channel"]
                for channel in channels:
                    events = channel.get("binding_events", [])
                    channel_name = channel["channel_name"]
                    if "v2.price.ask.new" in events:
                        rfq_channels.add(channel_name)
                    elif on_private is not None and {"price.confirm.new", "order.finalized"}.issubset(events):
                        private_channels[channel_name] = set(events)
                    else:
                        continue
                    subscriptions.add(channel_name)
                    pending.add(channel_name)
                    socket.send(json.dumps({
                        "event": "pusher:subscribe",
                        "data": {"channel": channel_name, "auth": channel["auth"]},
                    }))
                if not rfq_channels:
                    raise SubscriptionError("No RFQ broadcast channel was authorized.")
                if on_private is not None and not private_channels:
                    raise SubscriptionError("No private confirmation channel was authorized.")
            elif name == "pusher:ping":
                socket.send(json.dumps({"event": "pusher:pong", "data": {}}))
            elif name in {"pusher:error", "pusher:subscription_error",
                          "pusher_internal:subscription_error"}:
                raise SubscriptionError("Provider rejected the socket or subscription.")
            elif name == "pusher_internal:subscription_succeeded":
                channel_name = message.get("channel")
                if channel_name in pending:
                    pending.remove(channel_name)
                    print("RFQ channel subscription acknowledged." if channel_name in rfq_channels
                          else "Private sandbox channel subscription acknowledged.", flush=True)
            elif (acknowledged_offer and on_private is not None
                  and name in private_channels.get(message.get("channel"), ())):
                result = on_private(name, rfq_payload(data))
                if result is not None:
                    return result
            elif (name == "v2.price.ask.new" and message.get("channel") in rfq_channels
                  and not pending and not acknowledged_offer):
                rfqs_seen += 1
                payload = rfq_payload(data)
                strikes = payload.get("market_strikes") if isinstance(payload, dict) else None
                if not isinstance(strikes, list) or not strikes:
                    shape = payload_fields(payload)
                    if shape not in skipped_shapes and len(skipped_shapes) < 5:
                        skipped_shapes.add(shape)
                        print(f"Skipped RFQ without market strikes. Payload fields: {shape}", flush=True)
                    continue
                two_leg_rfqs += int(len(strikes) == 2)
                if on_rfq is not None:
                    if on_rfq(payload):
                        if on_private is None:
                            return 0
                        acknowledged_offer = True
                        deadline = time.monotonic() + 45
                    continue
                print(f"Sandbox RFQ received with {len(strikes)} leg(s). No offer submitted.")
                return 0

        if acknowledged_offer:
            print("Offer acknowledged, but no finalized sandbox fill was observed.")
            return 1
        if subscriptions and not pending:
            if on_rfq is not None:
                print(f"Subscription verified. No eligible two-strike test RFQ was received. Saw {rfqs_seen} RFQ(s), including {two_leg_rfqs} with two readable legs.")
                return 1
            if skipped_shapes:
                print("Subscription verified. RFQs arrived, but none had readable market strikes.")
            else:
                print("Subscription verified. No RFQ arrived during the listening window.")
            return 0
        raise SubscriptionError("RFQ subscription was not acknowledged before timeout.")
    finally:
        socket.close(timeout=1)

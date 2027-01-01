"""Exercise the sandbox quote and fill listener without network access."""

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO

from sandbox_listener import listen


class ScriptedSocket:
    def __init__(self, messages):
        self.messages = iter(messages)
        self.sent = []
        self.closed = False

    def recv(self):
        return json.dumps(next(self.messages))

    def send(self, message):
        self.sent.append(json.loads(message))

    def close(self, timeout):
        self.closed = True

    def settimeout(self, timeout):
        pass


class SandboxListenerTests(unittest.TestCase):
    def test_waits_for_private_channel_and_stops_after_one_offer(self):
        messages = [
            {"event": "pusher:connection_established", "data": {"socket_id": "1.2"}},
            {"event": "pusher_internal:subscription_succeeded", "channel": "rfq"},
            {"event": "v2.price.ask.new", "channel": "rfq", "data": {"market_strikes": [{}]}},
            {"event": "pusher_internal:subscription_succeeded", "channel": "own"},
            {"event": "v2.price.ask.new", "channel": "rfq", "data": {"market_strikes": [{}, {}]}},
            {"event": "v2.price.ask.new", "channel": "rfq", "data": {"market_strikes": [{}, {}]}},
            {"event": "price.confirm.new", "channel": "rfq", "data": {}},
            {"event": "price.confirm.new", "channel": "own", "data": {"payload": {"order_uuid": "one"}}},
            {"event": "order.finalized", "channel": "own", "data": {"payload": {"order_uuid": "one"}}},
        ]
        socket = ScriptedSocket(messages)
        requests, private_events = [], []

        def register(socket_id):
            return {"authorized_channel": [
                {"channel_name": "rfq", "auth": "fake", "binding_events": ["v2.price.ask.new"]},
                {"channel_name": "own", "auth": "fake",
                 "binding_events": ["price.confirm.new", "order.finalized"]},
            ]}

        def on_rfq(payload):
            requests.append(payload)
            return True

        def on_private(name, payload):
            private_events.append((name, payload))
            if name == "order.finalized":
                return 0
            return None

        with redirect_stdout(StringIO()):
            result = listen({"key": "fake", "cluster": "us2"}, register,
                            lambda *args, **kwargs: socket, TimeoutError,
                            on_rfq=on_rfq, on_private=on_private)
        self.assertEqual(result, 0)
        self.assertEqual(requests, [{"market_strikes": [{}, {}]}])
        self.assertEqual(private_events, [
            ("price.confirm.new", {"order_uuid": "one"}),
            ("order.finalized", {"order_uuid": "one"}),
        ])
        self.assertTrue(socket.closed)

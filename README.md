# ProphetX Parlay Quoter

Run the synthetic replay from the repository root with Python 3.12.

```powershell
python replay.py fixtures/demo.json
```

The replay runs locally without API credentials or dependencies. See [the changelog](CHANGELOG.md), [debugging guide](docs/DEBUGGING.md), and [implementation plan](docs/implementation-plan.md).

Sandbox login, RFQ delivery, and market lookup are verified. An exchange-acknowledged offer and a verified sandbox fill are pending.

## Check ProphetX sandbox access

Run `python sandbox_check.py` in the VS Code terminal and enter the sandbox keys at the hidden prompts. This checks login and parlay connection configuration. See the [debugging guide](docs/DEBUGGING.md) for payout replay and sandbox errors.

## Sandbox RFQ subscription

The sandbox connection probe now supports a 90-second RFQ listener.

```powershell
python -m pip install -r requirements.txt
python sandbox_check.py --listen
```

Enter sandbox keys at the hidden prompts. This mode observes RFQs without submitting offers.

## Reuse sandbox keys on Windows

Install the dependencies and enter the sandbox keys once. This stores them in the current user's Windows Credential Manager.

```powershell
python -m pip install -r requirements.txt
python sandbox_check.py --save-keys
python sandbox_check.py --check-fixtures --saved-keys
```

The project does not need a key file. To remove the stored entry, open Windows Credential Manager, select Windows Credentials, and remove the generic credential named ProphetX Parlay Quoter Sandbox. Revocation is managed separately in ProphetX.

## Project updates

See [Project status](docs/STATUS.md) for the high-level progress, verified milestones, and what we are testing next.

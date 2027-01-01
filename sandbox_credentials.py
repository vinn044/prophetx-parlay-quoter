"""Store sandbox credentials in the current user's Windows Credential Manager."""

import getpass
import json
import sys

SERVICE = "ProphetX Parlay Quoter Sandbox"
ACCOUNT = "sandbox"


def vault():
    if sys.platform != "win32":
        raise RuntimeError("Windows Credential Manager is available only on Windows.")
    try:
        from keyring.backends.Windows import WinVaultKeyring
    except ImportError:
        raise RuntimeError("Install requirements.txt to use Windows Credential Manager.") from None
    return WinVaultKeyring()


def prompt_keys():
    return (
        getpass.getpass("Sandbox access key: ").strip(),
        getpass.getpass("Sandbox secret key: ").strip(),
    )


def save_keys():
    credential_store = vault()
    access_key, secret_key = prompt_keys()
    if not access_key or not secret_key:
        raise RuntimeError("Both sandbox keys are required.")
    credential_store.set_password(SERVICE, ACCOUNT, json.dumps([access_key, secret_key]))


def load_keys():
    value = vault().get_password(SERVICE, ACCOUNT)
    if value is None:
        raise RuntimeError("No saved sandbox keys. Run python sandbox_check.py --save-keys first.")
    try:
        keys = json.loads(value)
    except json.JSONDecodeError:
        raise RuntimeError("The saved sandbox entry is invalid. Save both keys again.") from None
    if not isinstance(keys, list) or len(keys) != 2 or not all(isinstance(key, str) and key for key in keys):
        raise RuntimeError("The saved sandbox entry is invalid. Save both keys again.")
    return keys

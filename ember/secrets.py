"""API keys live in the system's locked storage (KDE Wallet), never in a file.

If the Wallet is unavailable, saving fails with a message. There is
deliberately no "save it in a text file instead" fallback.
"""

from keyring.backends.SecretService import Keyring

SERVICE = "Ember Launcher"
NAMES = ("steam_api_key", "igdb_client_id", "igdb_client_secret", "steamgriddb_api_key")


class WalletError(Exception):
    pass


def _call(method, name, *value):
    if name not in NAMES:
        raise ValueError("Unknown key name")
    try:
        return getattr(Keyring(), method)(SERVICE, name, *value)
    except Exception as error:  # the library raises many different types
        raise WalletError("KDE Wallet isn't available or is locked.") from error


def load(name):
    return _call("get_password", name) or ""


def save(name, value):
    _call("set_password", name, value.strip())


def load_all():
    """Every saved key. Returns nothing at all if the Wallet can't be opened."""
    try:
        return {name: load(name) for name in NAMES}
    except WalletError:
        return {}

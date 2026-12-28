import secrets
import string
from enum import StrEnum

ALPHABET = string.ascii_letters + string.digits
RANDOM_LENGTH = 22  # about 131 bits: never guessed, never collides
SAMPLE_DATASET_ID = "nyc-yellow-taxis"


class IdPrefix(StrEnum):
    """The prefix of each kind of public ID."""

    USER = "usr"
    DATASET = "ds"
    CONVERSATION = "cv"
    TURN = "turn"


def new_id(prefix: IdPrefix) -> str:
    """A random, opaque ID such as ds_4fJ9kQ2..."""
    body = "".join(secrets.choice(ALPHABET) for _ in range(RANDOM_LENGTH))
    return f"{prefix}_{body}"

"""Three-valued (Kleene K3) logic.

UNKNOWN is not an error state -- it is the engine's way of saying "we have no
data for this attribute yet". The whole product feature of "close match,
upload this document" is derived from UNKNOWN propagating correctly:

    AND: any FALSE -> FALSE, else any UNKNOWN -> UNKNOWN, else TRUE
    OR : any TRUE  -> TRUE,  else any UNKNOWN -> UNKNOWN, else FALSE
    NOT UNKNOWN    -> UNKNOWN

The subtlety that matters: in an OR, a satisfied branch absorbs unknown
siblings. A Jharkhand resident is eligible under "resident OR schooled there"
even if their schooling is unknown. Bucketing on the root value -- never by
counting unknown atoms -- is what keeps the NEEDS_INFO bucket correct.
"""

from enum import Enum


class Tri(Enum):
    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"

    def __bool__(self):
        # A truth value with three states must never be used in a two-state
        # context: `if verdict:` would silently treat UNKNOWN as falsy, which
        # is exactly the bug this type exists to prevent.
        raise TypeError("Tri is three-valued; compare explicitly against Tri members")


def tri_and(values) -> Tri:
    result = Tri.TRUE
    for v in values:
        if v is Tri.FALSE:
            return Tri.FALSE  # short-circuit: FALSE dominates
        if v is Tri.UNKNOWN:
            result = Tri.UNKNOWN
    return result


def tri_or(values) -> Tri:
    result = Tri.FALSE
    for v in values:
        if v is Tri.TRUE:
            return Tri.TRUE  # short-circuit: TRUE dominates (absorption)
        if v is Tri.UNKNOWN:
            result = Tri.UNKNOWN
    return result


def tri_not(value: Tri) -> Tri:
    if value is Tri.TRUE:
        return Tri.FALSE
    if value is Tri.FALSE:
        return Tri.TRUE
    return Tri.UNKNOWN


def from_bool(value: bool) -> Tri:
    return Tri.TRUE if value else Tri.FALSE

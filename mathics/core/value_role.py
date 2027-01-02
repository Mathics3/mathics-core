"""
The kind of Value (DownValue, OwnValue, UpValue, etc.) that a rule defines.
"""

from enum import Enum


class ValueRole(str, Enum):
    """
    The role that a pattern gives to a symbol. The value of each member is the
    name of the ``Definition`` attribute that holds the rules of that kind, so a
    member can be used wherever that name is expected. ``NONE``, for a symbol
    that has no role in the pattern, is false.
    """

    NONE = ""
    OWN = "ownvalues"
    DOWN = "downvalues"
    UP = "upvalues"
    SUB = "subvalues"
    N = "nvalues"

    # Behave as the string in formatting and as a dictionary key.
    __str__ = str.__str__
    __format__ = str.__format__
    __hash__ = str.__hash__

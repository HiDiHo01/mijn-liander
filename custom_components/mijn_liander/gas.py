"""Classify service contracts and select active gas connections."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from .const import SERVICE_NAME_GAS


class _ServiceEntityDescription(Protocol):
    service_name: str | None


def get_contract_flags(account: object, kind: str) -> list[bool | None]:
    """Collect explicit boolean contract flags or unknown states for one address."""
    if not isinstance(account, dict):
        return [None]
    connections = account.get("aansluitingen")
    if not isinstance(connections, dict):
        return [None]
    records = connections.get(kind)
    if not isinstance(records, list):
        return [None]
    return [
        record["contract"]
        if isinstance(record, dict) and isinstance(record.get("contract"), bool)
        else None
        for record in records
    ]


def get_contract_state(payload: object, kind: str) -> bool | None:
    """Distinguish confirmed absence from unknown contract data."""
    if not isinstance(payload, list) or not payload:
        return None
    flags = [flag for account in payload for flag in get_contract_flags(account, kind)]
    if True in flags:
        return True
    if None in flags:
        return None
    return False


def get_active_gas_connection(data: object) -> dict[str, object] | None:
    """Return the first gas connection with an active contract."""
    if not isinstance(data, list):
        return None

    for account in data:
        if not isinstance(account, dict):
            continue
        connections = account.get("aansluitingen")
        if not isinstance(connections, dict):
            continue
        gas_connections = connections.get("gas")
        if not isinstance(gas_connections, list):
            continue
        for connection in gas_connections:
            if isinstance(connection, dict) and connection.get("contract") is True:
                return connection

    return None


def has_active_gas_contract(data: object) -> bool:
    """Return whether any account has a gas connection with an active contract."""
    return get_active_gas_connection(data) is not None


def filter_entity_descriptions[Description: _ServiceEntityDescription](
    descriptions: Iterable[Description],
    data: object,
) -> list[Description]:
    """Include gas descriptions only when an active gas contract is present."""
    gas_available = has_active_gas_contract(data)
    return [
        description
        for description in descriptions
        if description.service_name != SERVICE_NAME_GAS or gas_available
    ]

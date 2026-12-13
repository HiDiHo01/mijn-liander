"""Validate login, connection and meter data from the Liander API."""

import re

from .const import SERVICE_NAME_GAS
from .gas import get_active_gas_connection


def get_bearer_token(payload: object) -> str | None:
    """Validate the HTTP bearer syntax without interpreting token claims."""
    token = payload.get("jwt") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token):
        return None
    return token


def has_connection_list(account: object) -> bool:
    """Recognize usable connections, including an explicitly empty service list."""
    connections = account.get("aansluitingen") if isinstance(account, dict) else None
    if not isinstance(connections, dict):
        return False
    for kind in ("elektra", "gas"):
        records = connections.get(kind)
        if isinstance(records, list) and (
            not records or any(isinstance(record, dict) for record in records)
        ):
            return True
    return False


def get_mapping_list(value: object) -> list[dict[str, object]] | None:
    """Accept an explicit list of mappings without treating missing data as empty."""
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        return None
    return value


def get_connection(data: object, service_name: str | None) -> dict[str, object] | None:
    """Select active gas or the first valid electricity record, skipping bad siblings."""
    if service_name == SERVICE_NAME_GAS:
        return get_active_gas_connection(data)
    if not isinstance(data, list):
        return None
    for account in data:
        if not isinstance(account, dict):
            continue
        connections = account.get("aansluitingen")
        if not isinstance(connections, dict):
            continue
        electricity = connections.get("elektra")
        if not isinstance(electricity, list):
            continue
        for connection in electricity:
            if isinstance(connection, dict):
                return connection
    return None


def get_first_meter(connection: dict[str, object]) -> dict[str, object] | None:
    """Validate the selected first meter independently of later sibling records."""
    meters = connection.get("meters")
    if not isinstance(meters, list) or not meters or not isinstance(meters[0], dict):
        return None
    return meters[0]

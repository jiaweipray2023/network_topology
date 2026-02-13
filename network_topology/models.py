"""Data models for network device tables and topology links."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


def normalize_mac(mac: str) -> str:
    """Normalize MAC address to lowercase colon-separated format (aa:bb:cc:dd:ee:ff).

    Supports inputs like:
        AA:BB:CC:DD:EE:FF, AA-BB-CC-DD-EE-FF,
        aabb.ccdd.eeff, AABBCCDDEEFF
    """
    raw = re.sub(r"[:\-.]", "", mac).lower()
    if len(raw) != 12:
        raise ValueError(f"Invalid MAC address: {mac}")
    return ":".join(raw[i : i + 2] for i in range(0, 12, 2))


@dataclass
class Interface:
    """A network interface on a device."""

    name: str
    mac: str = ""
    ips: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mac:
            self.mac = normalize_mac(self.mac)


@dataclass
class MacTableEntry:
    """An entry in the device's MAC address table (CAM table).

    Records which MAC address was learned on which local interface.
    """

    mac: str
    interface: str
    vlan: int = 0

    def __post_init__(self) -> None:
        self.mac = normalize_mac(self.mac)


@dataclass
class ArpTableEntry:
    """An entry in the device's ARP table.

    Maps an IP address to a MAC address, optionally recording the
    local interface where this mapping was learned.
    """

    ip: str
    mac: str
    interface: str = ""

    def __post_init__(self) -> None:
        self.mac = normalize_mac(self.mac)


@dataclass
class NdpEntry:
    """A neighbor discovery protocol result (LLDP / CDP style).

    Directly describes a neighbor relationship: on *local_interface*,
    the device discovered *neighbor_device_id* with its *neighbor_interface*.
    """

    local_interface: str
    neighbor_device_id: str
    neighbor_interface: str


@dataclass
class Link:
    """A discovered physical link between two device interfaces.

    The link is stored in normalized form so that device_a <= device_b
    (lexicographic order), making equality / hashing order-independent.
    """

    device_a: str
    interface_a: str
    device_b: str
    interface_b: str
    discovery_method: str = ""

    def __post_init__(self) -> None:
        if (self.device_a, self.interface_a) > (self.device_b, self.interface_b):
            self.device_a, self.device_b = self.device_b, self.device_a
            self.interface_a, self.interface_b = self.interface_b, self.interface_a

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Link):
            return NotImplemented
        return (
            self.device_a == other.device_a
            and self.interface_a == other.interface_a
            and self.device_b == other.device_b
            and self.interface_b == other.interface_b
        )

    def __hash__(self) -> int:
        return hash(
            (self.device_a, self.interface_a, self.device_b, self.interface_b)
        )

    def __repr__(self) -> str:
        return (
            f"{self.device_a}[{self.interface_a}] <--({self.discovery_method})--> "
            f"{self.device_b}[{self.interface_b}]"
        )

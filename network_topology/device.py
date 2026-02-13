"""NetworkDevice – represents a single network device and its forwarding tables."""

from __future__ import annotations

from typing import Iterable

from .models import ArpTableEntry, Interface, MacTableEntry, NdpEntry


class NetworkDevice:
    """A network device with configurable MAC / ARP / NDP / interface tables.

    Example::

        sw = NetworkDevice("Switch-1")
        sw.add_interface("Gi0/1", mac="aa:bb:cc:00:00:01", ips=["10.0.0.1"])
        sw.add_mac_entry("ff:ee:dd:cc:bb:aa", "Gi0/1", vlan=10)
        sw.add_arp_entry("10.0.0.2", "ff:ee:dd:cc:bb:aa", "Gi0/1")
        sw.add_ndp_entry("Gi0/1", "Switch-2", "Gi0/2")
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.interfaces: dict[str, Interface] = {}
        self.mac_table: list[MacTableEntry] = []
        self.arp_table: list[ArpTableEntry] = []
        self.ndp_table: list[NdpEntry] = []

    # ---- Interface helpers ------------------------------------------------

    def add_interface(
        self,
        name: str,
        mac: str = "",
        ips: Iterable[str] | None = None,
    ) -> Interface:
        """Add (or update) a network interface on this device."""
        iface = Interface(name=name, mac=mac, ips=list(ips or []))
        self.interfaces[name] = iface
        return iface

    def set_interfaces(self, interfaces: list[Interface]) -> None:
        """Bulk-set interfaces from a list of Interface objects."""
        self.interfaces = {iface.name: iface for iface in interfaces}

    # ---- MAC table helpers ------------------------------------------------

    def add_mac_entry(
        self, mac: str, interface: str, vlan: int = 0
    ) -> MacTableEntry:
        """Add a single entry to the MAC (CAM) table."""
        entry = MacTableEntry(mac=mac, interface=interface, vlan=vlan)
        self.mac_table.append(entry)
        return entry

    def set_mac_table(self, entries: list[MacTableEntry]) -> None:
        """Bulk-set the MAC table."""
        self.mac_table = list(entries)

    # ---- ARP table helpers ------------------------------------------------

    def add_arp_entry(
        self, ip: str, mac: str, interface: str = ""
    ) -> ArpTableEntry:
        """Add a single entry to the ARP table."""
        entry = ArpTableEntry(ip=ip, mac=mac, interface=interface)
        self.arp_table.append(entry)
        return entry

    def set_arp_table(self, entries: list[ArpTableEntry]) -> None:
        """Bulk-set the ARP table."""
        self.arp_table = list(entries)

    # ---- NDP table helpers ------------------------------------------------

    def add_ndp_entry(
        self,
        local_interface: str,
        neighbor_device_id: str,
        neighbor_interface: str,
    ) -> NdpEntry:
        """Add a neighbor discovery result (LLDP / CDP style)."""
        entry = NdpEntry(
            local_interface=local_interface,
            neighbor_device_id=neighbor_device_id,
            neighbor_interface=neighbor_interface,
        )
        self.ndp_table.append(entry)
        return entry

    def set_ndp_table(self, entries: list[NdpEntry]) -> None:
        """Bulk-set the NDP neighbor table."""
        self.ndp_table = list(entries)

    def __repr__(self) -> str:
        return (
            f"NetworkDevice({self.name!r}, "
            f"interfaces={len(self.interfaces)}, "
            f"mac_entries={len(self.mac_table)}, "
            f"arp_entries={len(self.arp_table)}, "
            f"ndp_entries={len(self.ndp_table)})"
        )

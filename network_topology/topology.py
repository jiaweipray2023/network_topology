"""Topology calculator – discovers physical links between network devices.

Discovery methods (applied in priority order):

1. **NDP (LLDP / CDP)** – neighbor discovery entries directly specify which
   local interface sees which remote device + interface.  Most reliable.

2. **MAC table cross-reference** – if device A's MAC table shows that it
   learned the *interface MAC* of device B on a specific local port, and
   device B similarly learned A's interface MAC, the two ports are directly
   connected.  Single-direction evidence is also accepted when a port sees
   exactly *one* remote device interface MAC.

3. **ARP + MAC table** – the ARP table maps IP → MAC.  Combined with the
   MAC table (MAC → local port) and the global interface-MAC registry, this
   can reveal links that pure MAC-table analysis misses (e.g. routed L3
   point-to-point links where the CAM table is absent but ARP is present).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from .device import NetworkDevice
from .models import Link, normalize_mac


class TopologyCalculator:
    """Calculate physical topology from a collection of network devices."""

    def __init__(self, devices: Iterable[NetworkDevice]) -> None:
        self.devices: dict[str, NetworkDevice] = {d.name: d for d in devices}

        # Global indexes built once and reused by every discovery method.
        # MAC → (device_name, interface_name)
        self._mac_to_iface: dict[str, tuple[str, str]] = {}
        # IP  → (device_name, interface_name)
        self._ip_to_iface: dict[str, tuple[str, str]] = {}

        self._build_indexes()

    # ------------------------------------------------------------------
    # Index construction
    # ------------------------------------------------------------------

    def _build_indexes(self) -> None:
        for dev in self.devices.values():
            for iface in dev.interfaces.values():
                if iface.mac:
                    self._mac_to_iface[iface.mac] = (dev.name, iface.name)
                for ip in iface.ips:
                    self._ip_to_iface[ip] = (dev.name, iface.name)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def calculate(self) -> list[Link]:
        """Run all discovery methods and return a deduplicated list of links.

        When the same physical link is found by multiple methods, the link
        discovered by the *highest-priority* method is kept (NDP > MAC > ARP).
        """
        # Use a dict keyed by (devA, ifA, devB, ifB) so higher-priority
        # methods win when the same link is found more than once.
        link_map: dict[tuple[str, str, str, str], Link] = {}

        # Lower-priority first so higher-priority overwrites.
        for link in self._discover_from_arp():
            key = (link.device_a, link.interface_a, link.device_b, link.interface_b)
            link_map[key] = link

        for link in self._discover_from_mac_tables():
            key = (link.device_a, link.interface_a, link.device_b, link.interface_b)
            link_map[key] = link

        for link in self._discover_from_ndp():
            key = (link.device_a, link.interface_a, link.device_b, link.interface_b)
            link_map[key] = link

        return sorted(
            link_map.values(),
            key=lambda l: (l.device_a, l.interface_a, l.device_b, l.interface_b),
        )

    # ------------------------------------------------------------------
    # Method 1 – NDP / LLDP / CDP
    # ------------------------------------------------------------------

    def _discover_from_ndp(self) -> set[Link]:
        links: set[Link] = set()
        for dev in self.devices.values():
            for entry in dev.ndp_table:
                # Only create a link if the neighbor is a known device.
                if entry.neighbor_device_id in self.devices:
                    links.add(
                        Link(
                            device_a=dev.name,
                            interface_a=entry.local_interface,
                            device_b=entry.neighbor_device_id,
                            interface_b=entry.neighbor_interface,
                            discovery_method="ndp",
                        )
                    )
        return links

    # ------------------------------------------------------------------
    # Method 2 – MAC table cross-reference
    # ------------------------------------------------------------------

    def _discover_from_mac_tables(self) -> set[Link]:
        # Step 1: for every device, collect which remote (device, interface)
        # pairs are visible on each local port via interface-MAC matching.
        #   key   = (local_device, local_interface)
        #   value = set of (remote_device, remote_interface)
        port_remotes: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)

        for dev in self.devices.values():
            for entry in dev.mac_table:
                remote = self._mac_to_iface.get(entry.mac)
                if remote is not None and remote[0] != dev.name:
                    port_remotes[(dev.name, entry.interface)].add(remote)

        # Step 2: determine links.
        # a) Mutual visibility – A:portX sees B:portY AND B:portY sees A:portX
        # b) Single-remote   – a port sees exactly one remote device interface
        links: set[Link] = set()

        # Collect all candidate (devA, ifA) -> (devB, ifB) pairs.
        candidates: set[tuple[str, str, str, str]] = set()
        for (dev, iface), remotes in port_remotes.items():
            for rdev, riface in remotes:
                candidates.add((dev, iface, rdev, riface))

        # Mutual visibility check.
        for devA, ifA, devB, ifB in candidates:
            if (devB, ifB, devA, ifA) in candidates:
                links.add(Link(devA, ifA, devB, ifB, discovery_method="mac_table"))

        # Single-remote-interface ports (unidirectional evidence).
        for (dev, iface), remotes in port_remotes.items():
            if len(remotes) == 1:
                rdev, riface = next(iter(remotes))
                links.add(Link(dev, iface, rdev, riface, discovery_method="mac_table"))

        return links

    # ------------------------------------------------------------------
    # Method 3 – ARP + MAC table
    # ------------------------------------------------------------------

    def _discover_from_arp(self) -> set[Link]:
        links: set[Link] = set()

        for dev in self.devices.values():
            for arp_entry in dev.arp_table:
                mac = normalize_mac(arp_entry.mac)
                remote = self._mac_to_iface.get(mac)
                if remote is None or remote[0] == dev.name:
                    continue
                rdev, riface = remote

                # Determine the local port this MAC was learned on.
                local_iface = self._find_mac_port(dev, mac)
                if local_iface is None:
                    # Fall back to the ARP entry's own interface field
                    # (useful for L3 routed point-to-point links).
                    local_iface = arp_entry.interface
                if not local_iface:
                    continue

                links.add(
                    Link(dev.name, local_iface, rdev, riface, discovery_method="arp")
                )

        return links

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_mac_port(device: NetworkDevice, mac: str) -> str | None:
        """Find which local port *mac* was learned on via the MAC table."""
        for entry in device.mac_table:
            if entry.mac == mac:
                return entry.interface
        return None

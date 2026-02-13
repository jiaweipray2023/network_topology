"""Tests for network topology discovery."""

import pytest

from network_topology import (
    ArpTableEntry,
    Interface,
    Link,
    MacTableEntry,
    NdpEntry,
    NetworkDevice,
    TopologyCalculator,
)
from network_topology.models import normalize_mac


# ── MAC normalization ─────────────────────────────────────────────────


class TestNormalizeMac:
    def test_colon_separated(self):
        assert normalize_mac("AA:BB:CC:DD:EE:FF") == "aa:bb:cc:dd:ee:ff"

    def test_dash_separated(self):
        assert normalize_mac("AA-BB-CC-DD-EE-FF") == "aa:bb:cc:dd:ee:ff"

    def test_dot_separated(self):
        assert normalize_mac("aabb.ccdd.eeff") == "aa:bb:cc:dd:ee:ff"

    def test_no_separator(self):
        assert normalize_mac("AABBCCDDEEFF") == "aa:bb:cc:dd:ee:ff"

    def test_already_normalized(self):
        assert normalize_mac("aa:bb:cc:dd:ee:ff") == "aa:bb:cc:dd:ee:ff"

    def test_invalid_length(self):
        with pytest.raises(ValueError):
            normalize_mac("AA:BB:CC")


# ── Link normalization & equality ─────────────────────────────────────


class TestLink:
    def test_normalized_order(self):
        link = Link("Z-Device", "Gi0/0", "A-Device", "Gi0/1")
        assert link.device_a == "A-Device"
        assert link.interface_a == "Gi0/1"
        assert link.device_b == "Z-Device"
        assert link.interface_b == "Gi0/0"

    def test_equality_regardless_of_input_order(self):
        link1 = Link("DevA", "p1", "DevB", "p2")
        link2 = Link("DevB", "p2", "DevA", "p1")
        assert link1 == link2

    def test_hash_regardless_of_input_order(self):
        link1 = Link("DevA", "p1", "DevB", "p2")
        link2 = Link("DevB", "p2", "DevA", "p1")
        assert hash(link1) == hash(link2)

    def test_set_deduplication(self):
        links = {
            Link("DevA", "p1", "DevB", "p2"),
            Link("DevB", "p2", "DevA", "p1"),
        }
        assert len(links) == 1

    def test_different_links_not_equal(self):
        link1 = Link("DevA", "p1", "DevB", "p2")
        link2 = Link("DevA", "p1", "DevC", "p3")
        assert link1 != link2


# ── NetworkDevice ─────────────────────────────────────────────────────


class TestNetworkDevice:
    def test_add_interface(self):
        dev = NetworkDevice("SW1")
        iface = dev.add_interface("Gi0/0", mac="AA:BB:CC:DD:EE:01", ips=["10.0.0.1"])
        assert iface.name == "Gi0/0"
        assert iface.mac == "aa:bb:cc:dd:ee:01"
        assert dev.interfaces["Gi0/0"] is iface

    def test_set_interfaces(self):
        dev = NetworkDevice("SW1")
        dev.set_interfaces(
            [Interface("Gi0/0", mac="aa:bb:cc:00:00:01"), Interface("Gi0/1")]
        )
        assert len(dev.interfaces) == 2

    def test_add_mac_entry(self):
        dev = NetworkDevice("SW1")
        entry = dev.add_mac_entry("AA-BB-CC-DD-EE-FF", "Gi0/0", vlan=10)
        assert entry.mac == "aa:bb:cc:dd:ee:ff"
        assert len(dev.mac_table) == 1

    def test_add_arp_entry(self):
        dev = NetworkDevice("R1")
        entry = dev.add_arp_entry("10.0.0.1", "aabb.ccdd.eeff", "Gi0/0")
        assert entry.mac == "aa:bb:cc:dd:ee:ff"
        assert len(dev.arp_table) == 1

    def test_add_ndp_entry(self):
        dev = NetworkDevice("SW1")
        entry = dev.add_ndp_entry("Gi0/0", "SW2", "Gi0/1")
        assert entry.neighbor_device_id == "SW2"
        assert len(dev.ndp_table) == 1

    def test_repr(self):
        dev = NetworkDevice("SW1")
        dev.add_interface("Gi0/0")
        dev.add_mac_entry("aa:bb:cc:dd:ee:ff", "Gi0/0")
        r = repr(dev)
        assert "SW1" in r
        assert "interfaces=1" in r
        assert "mac_entries=1" in r


# ── Topology: NDP-based discovery ─────────────────────────────────────


class TestNdpDiscovery:
    def test_bidirectional_ndp(self):
        """Both sides report each other via NDP → one link."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_ndp_entry("Gi0/0", "SW2", "Gi0/1")

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")
        sw2.add_ndp_entry("Gi0/1", "SW1", "Gi0/0")

        links = TopologyCalculator([sw1, sw2]).calculate()
        assert len(links) == 1
        assert links[0] == Link("SW1", "Gi0/0", "SW2", "Gi0/1")
        assert links[0].discovery_method == "ndp"

    def test_unidirectional_ndp(self):
        """Only one side has NDP info → still creates a link."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_ndp_entry("Gi0/0", "SW2", "Gi0/1")

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")

        links = TopologyCalculator([sw1, sw2]).calculate()
        assert len(links) == 1

    def test_ndp_unknown_neighbor_ignored(self):
        """NDP referencing an unknown device is ignored."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_ndp_entry("Gi0/0", "UNKNOWN-DEVICE", "Gi0/1")

        links = TopologyCalculator([sw1]).calculate()
        assert len(links) == 0


# ── Topology: MAC table discovery ─────────────────────────────────────


class TestMacTableDiscovery:
    def test_mutual_mac_visibility(self):
        """Both switches see each other's interface MAC → link discovered."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_mac_entry("aa:00:00:00:00:02", "Gi0/0")  # SW2's MAC on Gi0/0

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")
        sw2.add_mac_entry("aa:00:00:00:00:01", "Gi0/1")  # SW1's MAC on Gi0/1

        links = TopologyCalculator([sw1, sw2]).calculate()
        assert len(links) == 1
        assert links[0] == Link("SW1", "Gi0/0", "SW2", "Gi0/1")
        assert links[0].discovery_method == "mac_table"

    def test_single_remote_mac_on_port(self):
        """Port sees exactly one remote device MAC → link inferred."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_mac_entry("aa:00:00:00:00:02", "Gi0/0")  # SW2's MAC

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")
        # SW2 has no MAC table (e.g., a host)

        links = TopologyCalculator([sw1, sw2]).calculate()
        assert len(links) == 1
        assert links[0] == Link("SW1", "Gi0/0", "SW2", "Gi0/1")

    def test_multiple_remote_macs_no_mutual(self):
        """Port sees multiple device MACs → no link to any specific one
        (unless mutual visibility exists)."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        # Gi0/0 learns MACs from two different devices' interfaces
        sw1.add_mac_entry("aa:00:00:00:00:02", "Gi0/0")
        sw1.add_mac_entry("aa:00:00:00:00:03", "Gi0/0")

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")

        sw3 = NetworkDevice("SW3")
        sw3.add_interface("Gi0/1", mac="aa:00:00:00:00:03")

        links = TopologyCalculator([sw1, sw2, sw3]).calculate()
        # No link should be created from sw1 Gi0/0 because it sees multiple
        # remote device interfaces (ambiguous).
        assert len(links) == 0

    def test_self_mac_ignored(self):
        """Device's own MAC in its MAC table should not create self-links."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_interface("Gi0/1", mac="aa:00:00:00:00:02")
        sw1.add_mac_entry("aa:00:00:00:00:02", "Gi0/0")  # own MAC

        links = TopologyCalculator([sw1]).calculate()
        assert len(links) == 0


# ── Topology: ARP-based discovery ─────────────────────────────────────


class TestArpDiscovery:
    def test_arp_with_mac_table(self):
        """ARP resolves IP → MAC, MAC table tells which port → link found."""
        router = NetworkDevice("R1")
        router.add_interface("Gi0/0", mac="aa:00:00:00:00:01", ips=["10.0.0.1"])
        router.add_arp_entry("10.0.0.2", "bb:00:00:00:00:01", "Gi0/0")
        router.add_mac_entry("bb:00:00:00:00:01", "Gi0/0")

        server = NetworkDevice("SRV")
        server.add_interface("eth0", mac="bb:00:00:00:00:01", ips=["10.0.0.2"])

        links = TopologyCalculator([router, server]).calculate()
        assert len(links) == 1
        assert links[0] == Link("R1", "Gi0/0", "SRV", "eth0")

    def test_arp_fallback_to_arp_interface(self):
        """When MAC table is absent, use ARP entry's own interface field."""
        router = NetworkDevice("R1")
        router.add_interface("Gi0/0", mac="aa:00:00:00:00:01", ips=["10.0.0.1"])
        router.add_arp_entry("10.0.0.2", "bb:00:00:00:00:01", "Gi0/0")
        # No MAC table entry

        server = NetworkDevice("SRV")
        server.add_interface("eth0", mac="bb:00:00:00:00:01", ips=["10.0.0.2"])

        links = TopologyCalculator([router, server]).calculate()
        assert len(links) == 1
        assert links[0] == Link("R1", "Gi0/0", "SRV", "eth0")

    def test_arp_no_interface_info(self):
        """ARP entry without interface and no MAC table → no link."""
        router = NetworkDevice("R1")
        router.add_interface("Gi0/0", mac="aa:00:00:00:00:01", ips=["10.0.0.1"])
        router.add_arp_entry("10.0.0.2", "bb:00:00:00:00:01")  # no interface

        server = NetworkDevice("SRV")
        server.add_interface("eth0", mac="bb:00:00:00:00:01", ips=["10.0.0.2"])

        links = TopologyCalculator([router, server]).calculate()
        assert len(links) == 0


# ── Topology: priority & deduplication ────────────────────────────────


class TestDiscoveryPriority:
    def test_ndp_overrides_mac_table(self):
        """Same link found by NDP and MAC → NDP method is reported."""
        sw1 = NetworkDevice("SW1")
        sw1.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        sw1.add_ndp_entry("Gi0/0", "SW2", "Gi0/1")
        sw1.add_mac_entry("aa:00:00:00:00:02", "Gi0/0")

        sw2 = NetworkDevice("SW2")
        sw2.add_interface("Gi0/1", mac="aa:00:00:00:00:02")
        sw2.add_ndp_entry("Gi0/1", "SW1", "Gi0/0")
        sw2.add_mac_entry("aa:00:00:00:00:01", "Gi0/1")

        links = TopologyCalculator([sw1, sw2]).calculate()
        assert len(links) == 1
        assert links[0].discovery_method == "ndp"

    def test_mac_table_overrides_arp(self):
        """Same link found by MAC table and ARP → mac_table method reported."""
        sw = NetworkDevice("SW1")
        sw.add_interface("Gi0/0", mac="aa:00:00:00:00:01", ips=["10.0.0.1"])
        sw.add_mac_entry("bb:00:00:00:00:01", "Gi0/0")
        sw.add_arp_entry("10.0.0.2", "bb:00:00:00:00:01", "Gi0/0")

        srv = NetworkDevice("SRV")
        srv.add_interface("eth0", mac="bb:00:00:00:00:01", ips=["10.0.0.2"])

        links = TopologyCalculator([sw, srv]).calculate()
        assert len(links) == 1
        assert links[0].discovery_method == "mac_table"


# ── Full integration ──────────────────────────────────────────────────


class TestFullTopology:
    def test_five_device_topology(self):
        """Reproduces the example topology and verifies all 5 links."""
        from example import build_devices

        devices = build_devices()
        links = TopologyCalculator(devices).calculate()

        expected = {
            Link("Router-A", "Gi0/0", "Switch-Core", "Gi0/0"),
            Link("Router-B", "Gi0/0", "Switch-Core", "Gi0/1"),
            Link("Switch-Core", "Gi0/2", "Switch-Access", "Gi0/0"),
            Link("Switch-Access", "Gi0/1", "Router-B", "Gi0/1"),
            Link("Switch-Core", "Gi0/3", "Server-1", "eth0"),
        }

        assert set(links) == expected
        assert len(links) == 5

    def test_no_devices(self):
        links = TopologyCalculator([]).calculate()
        assert links == []

    def test_single_device_no_links(self):
        dev = NetworkDevice("Lonely")
        dev.add_interface("Gi0/0", mac="aa:00:00:00:00:01")
        links = TopologyCalculator([dev]).calculate()
        assert links == []

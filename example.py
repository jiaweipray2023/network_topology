#!/usr/bin/env python3
"""Example: build a small network and discover its physical topology.

Network diagram (ground truth)::

                        [Switch-Core]
    [Router-A] Gi0/0 -------- Gi0/0
    [Router-B] Gi0/0 -------- Gi0/1
    [Switch-Access] Gi0/0 --- Gi0/2
    [Server-1] eth0 --------- Gi0/3

    [Switch-Access]
    [Router-B] Gi0/1 -------- Gi0/1

Five physical links in total.
"""

from network_topology import NetworkDevice, TopologyCalculator


def build_devices() -> list[NetworkDevice]:
    # ── Router-A ──────────────────────────────────────────────────
    router_a = NetworkDevice("Router-A")
    router_a.add_interface("Gi0/0", mac="aa:aa:00:00:00:01", ips=["10.0.0.1"])

    # ARP: knows Switch-Core's SVI MAC (or connected router)
    router_a.add_arp_entry("10.0.0.254", "bb:bb:00:00:00:01", "Gi0/0")

    # LLDP: sees Switch-Core on Gi0/0
    router_a.add_ndp_entry("Gi0/0", "Switch-Core", "Gi0/0")

    # ── Router-B ──────────────────────────────────────────────────
    router_b = NetworkDevice("Router-B")
    router_b.add_interface("Gi0/0", mac="aa:bb:00:00:00:01", ips=["10.0.0.2"])
    router_b.add_interface("Gi0/1", mac="aa:bb:00:00:00:02", ips=["10.0.2.1"])

    router_b.add_arp_entry("10.0.0.254", "bb:bb:00:00:00:02", "Gi0/0")
    router_b.add_arp_entry("10.0.2.2", "cc:cc:00:00:00:02", "Gi0/1")

    router_b.add_ndp_entry("Gi0/0", "Switch-Core", "Gi0/1")
    router_b.add_ndp_entry("Gi0/1", "Switch-Access", "Gi0/1")

    # ── Switch-Core ───────────────────────────────────────────────
    switch_core = NetworkDevice("Switch-Core")
    switch_core.add_interface("Gi0/0", mac="bb:bb:00:00:00:01")
    switch_core.add_interface("Gi0/1", mac="bb:bb:00:00:00:02")
    switch_core.add_interface("Gi0/2", mac="bb:bb:00:00:00:03")
    switch_core.add_interface("Gi0/3", mac="bb:bb:00:00:00:04")

    # MAC table: which MACs were learned on which ports
    switch_core.add_mac_entry("aa:aa:00:00:00:01", "Gi0/0", vlan=1)  # Router-A
    switch_core.add_mac_entry("aa:bb:00:00:00:01", "Gi0/1", vlan=1)  # Router-B Gi0/0
    switch_core.add_mac_entry("cc:cc:00:00:00:01", "Gi0/2", vlan=1)  # Switch-Access Gi0/0
    switch_core.add_mac_entry("aa:bb:00:00:00:02", "Gi0/2", vlan=1)  # Router-B Gi0/1 (behind Switch-Access)
    switch_core.add_mac_entry("dd:dd:00:00:00:01", "Gi0/3", vlan=1)  # Server-1

    # LLDP
    switch_core.add_ndp_entry("Gi0/0", "Router-A", "Gi0/0")
    switch_core.add_ndp_entry("Gi0/1", "Router-B", "Gi0/0")
    switch_core.add_ndp_entry("Gi0/2", "Switch-Access", "Gi0/0")
    switch_core.add_ndp_entry("Gi0/3", "Server-1", "eth0")

    # ── Switch-Access ─────────────────────────────────────────────
    switch_access = NetworkDevice("Switch-Access")
    switch_access.add_interface("Gi0/0", mac="cc:cc:00:00:00:01")
    switch_access.add_interface("Gi0/1", mac="cc:cc:00:00:00:02")

    # MAC table
    switch_access.add_mac_entry("bb:bb:00:00:00:03", "Gi0/0", vlan=1)  # Switch-Core Gi0/2
    switch_access.add_mac_entry("aa:bb:00:00:00:02", "Gi0/1", vlan=1)  # Router-B Gi0/1

    # LLDP
    switch_access.add_ndp_entry("Gi0/0", "Switch-Core", "Gi0/2")
    switch_access.add_ndp_entry("Gi0/1", "Router-B", "Gi0/1")

    # ── Server-1 ──────────────────────────────────────────────────
    server = NetworkDevice("Server-1")
    server.add_interface("eth0", mac="dd:dd:00:00:00:01", ips=["10.0.0.100"])

    # ARP: knows Switch-Core's Gi0/3 MAC as gateway
    server.add_arp_entry("10.0.0.254", "bb:bb:00:00:00:04", "eth0")

    # LLDP
    server.add_ndp_entry("eth0", "Switch-Core", "Gi0/3")

    return [router_a, router_b, switch_core, switch_access, server]


def main() -> None:
    devices = build_devices()

    print("=== Network Devices ===")
    for d in devices:
        print(f"  {d}")

    calc = TopologyCalculator(devices)
    links = calc.calculate()

    print(f"\n=== Discovered Physical Topology ({len(links)} links) ===")
    for link in links:
        print(f"  {link}")

    print("\n=== Expected Topology ===")
    print("  Router-A[Gi0/0]      <--> Switch-Core[Gi0/0]")
    print("  Router-B[Gi0/0]      <--> Switch-Core[Gi0/1]")
    print("  Switch-Core[Gi0/2]   <--> Switch-Access[Gi0/0]")
    print("  Switch-Access[Gi0/1] <--> Router-B[Gi0/1]")
    print("  Switch-Core[Gi0/3]   <--> Server-1[eth0]")


if __name__ == "__main__":
    main()

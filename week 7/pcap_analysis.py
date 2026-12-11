#!/usr/bin/env python3

# Experiment 7: WireGuard packet capture analysis
# Author: Chetana Pamarthi
# Purpose: Compare plain HTTP, encrypted WireGuard, and decrypted inner network traffic.

# Import libraries for reading and analysing packets.
from pathlib import Path
from collections import Counter
from scapy.all import rdpcap, IP, TCP, UDP, ICMP

# Locate the experiment folder from the script location.
BASE_DIR = Path(__file__).resolve().parent.parent
CAPTURE_DIR = BASE_DIR / "Captures"

# Define the three experimental capture files.
CAPTURE_FILES = {
    "Plain Underlay": CAPTURE_DIR / "underlay_plain.pcap",
    "Encrypted Underlay": CAPTURE_DIR / "underlay_tunnel.pcap",
    "Inner Tunnel": CAPTURE_DIR / "inner.pcap"
}

# WireGuard communication port.
WG_PORT = 51820

# Map WireGuard message numbers to readable names.
WG_TYPES = {
    1: "Handshake Initiation",
    2: "Handshake Response",
    3: "Cookie Reply",
    4: "Transport Data"
}

# Load the experimental packet capture files.
def load_captures():
    captures = {}

    for name, path in CAPTURE_FILES.items():
        if not path.is_file():
            raise FileNotFoundError(
                f"Capture file not found: {path}"
            )

        captures[name] = rdpcap(str(path))

    return captures

# Identify the WireGuard message type from the UDP payload.
def get_wg_type(packet):
    if UDP not in packet:
        return None

    udp = packet[UDP]

    # Only examine traffic using the WireGuard port.
    if udp.sport != WG_PORT and udp.dport != WG_PORT:
        return None

    payload = bytes(udp.payload)

    # The message type occupies the first four bytes.
    if len(payload) < 4:
        return None

    message_type = int.from_bytes(payload[:4], "little")

    return message_type

# Identify the main protocol carried by a packet.
def get_protocol(packet):
    if get_wg_type(packet) in WG_TYPES:
        return "WireGuard"

    if TCP in packet:
        return "TCP"

    if UDP in packet:
        return "UDP"

    if ICMP in packet:
        return "ICMP"

    if IP in packet:
        return "IPv4"

    return packet.name

# Convert WireGuard message types into readable labels.
def get_wg_message(packet):
    message_type = get_wg_type(packet)

    if message_type is None:
        return "-"

    # Empty transport messages contain 32 bytes.
    if message_type == 4:
        payload_size = len(bytes(packet[UDP].payload))

        if payload_size == 32:
            return "Keepalive"

    return WG_TYPES.get(message_type, "Unknown")

# Obtain the IPv4 packet length without the Ethernet header.
def get_ip_size(packet):
    if IP in packet:
        return int(packet[IP].len)

    return None

# Calculate basic statistics for an entire capture.
def get_capture_stats(packets):
    sizes = [len(packet) for packet in packets]

    protocols = Counter(
        get_protocol(packet) for packet in packets
    )

    return {
        "packet_count": len(packets),
        "total_bytes": sum(sizes),
        "minimum_size": min(sizes) if sizes else 0,
        "maximum_size": max(sizes) if sizes else 0,
        "average_size": sum(sizes) / len(sizes) if sizes else 0,
        "protocols": dict(protocols)
    }

# Print individual packet information.
def print_packet_table(name, packets):
    print("\n" + "=" * 110)
    print(name)
    print("=" * 110)

    print(
        f"{'No.':<5}"
        f"{'Source IP':<17}"
        f"{'Destination IP':<17}"
        f"{'Protocol':<12}"
        f"{'Frame B':>9}"
        f"{'IP B':>9}  "
        f"{'WG Type':<10}"
        f"{'WireGuard Message'}"
    )

    print("-" * 110)

    for number, packet in enumerate(packets, start=1):
        source = packet[IP].src if IP in packet else "-"
        destination = packet[IP].dst if IP in packet else "-"
        protocol = get_protocol(packet)
        frame_size = len(packet)
        ip_size = get_ip_size(packet)
        message = get_wg_message(packet)
        wg_type = get_wg_type(packet)
        wg_type = str(wg_type) if wg_type is not None else "-"

        print(
            f"{number:<5}"
            f"{source:<17}"
            f"{destination:<17}"
            f"{protocol:<12}"
            f"{frame_size:>9}"
            f"{str(ip_size):>9}"
            f" {wg_type:<10}"
            f"{message}"
        )

    stats = get_capture_stats(packets)

    print("\nCapture Summary")
    print("Packet count:", stats["packet_count"])
    print("Total captured bytes:", stats["total_bytes"])
    print("Minimum packet size:", stats["minimum_size"], "bytes")
    print("Maximum packet size:", stats["maximum_size"], "bytes")
    print(f"Average packet size: {stats['average_size']:.2f} bytes")
    print("Protocols:", stats["protocols"])
# Map underlay addresses to their corresponding tunnel addresses.
IP_MAPPING = {
    "192.0.2.1": "10.99.0.1",
    "192.0.2.2": "10.99.0.2"
}

# Fixed WireGuard overhead for an IPv4 underlay.
FIXED_OVERHEAD = 20 + 8 + 16 + 16

# Match transport data packets with their inner IP packets.
def match_packets(outer_packets, inner_packets):
    matches = []
    used_inner = set()

    for outer_no, outer in enumerate(outer_packets, start=1):

        # Exclude handshakes, keepalives and unrelated packets.
        if get_wg_message(outer) != "Transport Data":
            continue

        if IP not in outer:
            continue

        expected_src = IP_MAPPING.get(outer[IP].src)
        expected_dst = IP_MAPPING.get(outer[IP].dst)

        outer_size = get_ip_size(outer)
        candidates = []

        for inner_no, inner in enumerate(inner_packets, start=1):

            # Prevent matching the same inner packet twice.
            if inner_no in used_inner or IP not in inner:
                continue

            # Check the direction of communication.
            if inner[IP].src != expected_src:
                continue

            if inner[IP].dst != expected_dst:
                continue

            inner_size = get_ip_size(inner)

            # Calculate expected padding for these small packets.
            padding = (-inner_size) % 16
            
            # Compare capture timestamps.
            time_diff = abs(
                float(outer.time - inner.time)
            )

            # Reject candidates more than 5 milliseconds apart.
            if time_diff > 0.005:
                continue

            candidates.append(
                (time_diff, inner_no, inner_size, padding)
            )

        # Select the compatible packet closest in time.
        if candidates:
            time_diff, inner_no, inner_size, padding = min(
                candidates
            )

            used_inner.add(inner_no)

            matches.append({
                "outer_no": outer_no,
                "inner_no": inner_no,
                "outer_ip_size": outer_size,
                "inner_ip_size": inner_size,
                "overhead": outer_size - inner_size,
                "padding": padding,
                "time_diff_ms": time_diff * 1000
            })

    return matches
# Print matching results and calculate encapsulation overhead.
def print_overhead_table(matches):
    print("\n" + "=" * 100)
    print("WIREGUARD PACKET MATCHING AND OVERHEAD ANALYSIS")
    print("=" * 100)

    print(
        f"{'Outer No.':<11}"
        f"{'Inner No.':<11}"
        f"{'Outer IP B':>12}"
        f"{'Inner IP B':>12}"
        f"{'Overhead B':>12}"
        f"{'Padding B':>12}"
        f"{'Time Diff ms':>15}"
    )

    print("-" * 100)

    for match in matches:
        print(
            f"{match['outer_no']:<11}"
            f"{match['inner_no']:<11}"
            f"{match['outer_ip_size']:>12}"
            f"{match['inner_ip_size']:>12}"
            f"{match['overhead']:>12}"
            f"{match['padding']:>12}"
            f"{match['time_diff_ms']:>15.3f}"
        )

    # Avoid division by zero if no matches are found.
    if not matches:
        print("No matching packets found.")
        return

    overheads = [m["overhead"] for m in matches]
    paddings = [m["padding"] for m in matches]

    total_inner = sum(
        m["inner_ip_size"] for m in matches
    )

    total_outer = sum(
        m["outer_ip_size"] for m in matches
    )

    total_overhead = sum(overheads)

    print("\nOverhead Summary")
    print("-" * 100)

    print("Matched packets:", len(matches))
    print("Total inner IP bytes:", total_inner)
    print("Total outer IP bytes:", total_outer)
    print("Total encapsulation overhead:", total_overhead)
    print("Fixed overhead per packet:", FIXED_OVERHEAD)
    print("Total fixed overhead:", FIXED_OVERHEAD * len(matches))
    print("Total padding:", sum(paddings))

    print("Minimum overhead:", min(overheads), "bytes")
    print("Maximum overhead:", max(overheads), "bytes")

    print(
        f"Average overhead: "
        f"{sum(overheads) / len(overheads):.2f} bytes"
    )

    print(
        f"Average padding: "
        f"{sum(paddings) / len(paddings):.2f} bytes"
    )

    print(
        f"Encapsulation increase: "
        f"{total_overhead / total_inner * 100:.2f}%"
    )

    print("Overhead distribution:", dict(Counter(overheads)))
    print("Padding distribution:", dict(Counter(paddings)))

    # Check whether every matched packet follows the formula.
    valid = all(
        m["overhead"] == FIXED_OVERHEAD + m["padding"]
        for m in matches
    )

    print("Overhead formula verification:", "PASS" if valid else "FAIL")

# Main function for running the complete analysis.
def main():
    print("=" * 100)
    print("EXPERIMENT 7: WIREGUARD TUNNEL ANALYSIS")
    print("Author: Chetana Pamarthi")
    print("=" * 100)

    # Read all three experimental capture files.
    captures = load_captures()

    # Display individual packets and capture statistics.
    for name, packets in captures.items():
        print_packet_table(name, packets)

    # Summarize the WireGuard message types.
    outer_packets = captures["Encrypted Underlay"]
    inner_packets = captures["Inner Tunnel"]

    messages = Counter(
        get_wg_message(packet)
        for packet in outer_packets
    )

    print("\nWireGuard Message Summary")
    print("-" * 60)

    for message, count in messages.items():
        print(f"{message:<25}: {count}")

    # Match encrypted packets with their inner IP packets.
    matches = match_packets(
        outer_packets,
        inner_packets
    )

    # Display the measured encapsulation overhead.
    print_overhead_table(matches)

    # Report whether all eligible packets were matched.
    expected = messages.get("Transport Data", 0)

    print("\nPacket Matching Verification")
    print("-" * 60)
    print("Outer transport data packets:", expected)
    print("Inner packets:", len(inner_packets))
    print("Matched packets:", len(matches))
    print("Unmatched outer packets:", expected - len(matches))
    print("Unmatched inner packets:", len(inner_packets) - len(matches))

    if len(matches) == expected == len(inner_packets):
        print("Matching status: COMPLETE")
    else:
        print("Matching status: REVIEW REQUIRED")

    print("\nAnalysis completed successfully.")


# Execute the main function when the script is run directly.
if __name__ == "__main__":
    main()

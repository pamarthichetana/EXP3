#!/usr/bin/env bash

# Experiment 7: WireGuard tunnel investigation
# Purpose: Create two isolated network endpoints for comparing plain and encrypted traffic.

# Stop the script if a command fails.
set -euo pipefail

# Define the namespace names.
RED="red"
BLUE="blue"

# Define the underlay IP addresses.
RED_IP="192.0.2.1"
BLUE_IP="192.0.2.2"

# Define the WireGuard tunnel IP addresses.
RED_WG="10.99.0.1"
BLUE_WG="10.99.0.2"

# Define the WireGuard UDP port.
WG_PORT=51820

# Store private keys outside the shared folder.
KEY_DIR="/root/wg-lab-keys"

setup_lab() {
# Create the two isolated network namespaces.
ip netns add "$RED"
ip netns add "$BLUE"

# Create a virtual Ethernet pair.
ip link add veth-red type veth peer name veth-blue

# Move each interface into its respective namespace.
ip link set veth-red netns "$RED"
ip link set veth-blue netns "$BLUE"

# Assign underlay IP addresses.
ip -n "$RED" addr add "$RED_IP/24" dev veth-red
ip -n "$BLUE" addr add "$BLUE_IP/24" dev veth-blue

# Activate the loopback interfaces.
ip -n "$RED" link set lo up
ip -n "$BLUE" link set lo up

# Activate the virtual Ethernet interfaces.
ip -n "$RED" link set veth-red up
ip -n "$BLUE" link set veth-blue up

echo "Underlay network configured successfully."

# Create a secure directory for WireGuard keys.
umask 077
mkdir -p "$KEY_DIR"
chmod 700 "$KEY_DIR"

# Generate private keys for both endpoints.
wg genkey > "$KEY_DIR/red.key"
wg genkey > "$KEY_DIR/blue.key"

# Derive the corresponding public keys.
wg pubkey < "$KEY_DIR/red.key" > "$KEY_DIR/red.pub"
wg pubkey < "$KEY_DIR/blue.key" > "$KEY_DIR/blue.pub"

echo "WireGuard keys generated securely."

# Create WireGuard interfaces in both namespaces.
ip -n "$RED" link add wg0 type wireguard
ip -n "$BLUE" link add wg0 type wireguard

# Assign tunnel IP addresses.
ip -n "$RED" addr add "$RED_WG/24" dev wg0
ip -n "$BLUE" addr add "$BLUE_WG/24" dev wg0

# Configure private keys and listening ports.
ip netns exec "$RED" wg set wg0 \
    private-key "$KEY_DIR/red.key" \
    listen-port "$WG_PORT"

ip netns exec "$BLUE" wg set wg0 \
    private-key "$KEY_DIR/blue.key" \
    listen-port "$WG_PORT"

# Set the tunnel MTU.
ip -n "$RED" link set wg0 mtu 1420
ip -n "$BLUE" link set wg0 mtu 1420

echo "WireGuard interfaces configured successfully."

# Configure the blue endpoint as a peer of red.
ip netns exec "$RED" wg set wg0 \
    peer "$(cat "$KEY_DIR/blue.pub")" \
    allowed-ips "$BLUE_WG/32" \
    endpoint "$BLUE_IP:$WG_PORT"

# Configure the red endpoint as a peer of blue.
ip netns exec "$BLUE" wg set wg0 \
    peer "$(cat "$KEY_DIR/red.pub")" \
    allowed-ips "$RED_WG/32" \
    endpoint "$RED_IP:$WG_PORT"

# Activate both WireGuard interfaces.
ip -n "$RED" link set wg0 up
ip -n "$BLUE" link set wg0 up

echo "WireGuard peers configured successfully."
echo "WireGuard tunnel setup completed."

}

# Display network and tunnel configuration.
show_lab() {
    echo "========== RED ENDPOINT =========="
    ip -n "$RED" -br addr
    ip netns exec "$RED" wg show

    echo ""
    echo "========== BLUE ENDPOINT =========="
    ip -n "$BLUE" -br addr
    ip netns exec "$BLUE" wg show
}

# Remove the experiment network and generated keys.
cleanup_lab() {
    ip netns del "$RED" 2>/dev/null || true
    ip netns del "$BLUE" 2>/dev/null || true

    rm -f "$KEY_DIR/red.key" "$KEY_DIR/red.pub"
    rm -f "$KEY_DIR/blue.key" "$KEY_DIR/blue.pub"
    rmdir "$KEY_DIR" 2>/dev/null || true

    echo "WireGuard lab cleaned up successfully."
}

# Ensure the script runs with root privileges.
if [[ "$EUID" -ne 0 ]]; then
    echo "Please run this script using sudo."
    exit 1
fi

# Select an operation based on the command argument.
case "${1:-}" in
    up)
        setup_lab
        ;;
    show)
        show_lab
        ;;
    down)
        cleanup_lab
        ;;
    *)
        echo "Usage: $0 {up|show|down}"
        exit 1
        ;;
esac

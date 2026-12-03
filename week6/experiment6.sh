#!/usr/bin/env bash

# CSC6410 - Experiment 6
# Purpose: Investigate packet movement between Docker containers.
# Environment: Windows 11 with Docker Engine inside WSL Ubuntu.
#
# Tested environment:
# Ubuntu 22.04.5 LTS, WSL 2, Docker Engine 29.1.3.
#
# Assumptions:
# Docker Engine is installed and running.
# The subnet 10.66.6.0/24 and port 8080 are available.
# Experimental container and network names are not already in use.
#
# Iteration:
# Single-character container names were rejected by Docker.
# Longer names were used with aliases a and b to preserve
# the intended name-resolution tests.
#
# Testing:
# Verified container creation, IP addresses, routing tables,
# iflink values, host veth interfaces, ICMP communication,
# packet capture, HTTP access and NAT configuration.
#
# Limitations:
# IP addresses are assigned dynamically by Docker.
# Host-side veth names and indices may change between runs.
# The script creates the environment; measurements are run separately.
#
# Fallback:
# If execution fails, inspect the existing containers and network
# before rerunning the script.
#
# Cleanup after completing all measurements:
# sudo docker rm -f exp6-a exp6-b exp6-c web
# sudo docker network rm exp6net
#
# AI assistance was used during development and troubleshooting.
# All experimental measurements were performed on the local computer.

# Stop execution if an unexpected command failure occurs.
set -euo pipefail

# Use the subnet specified in the experiment instructions.
NETWORK="exp6net"
SUBNET="10.66.6.0/24"

# Use official Docker images for a consistent environment.
ALPINE_IMAGE="alpine:3.20"
WEB_IMAGE="nginx:1.27-alpine"

# Display commands during execution for experimental evidence.
set -x

# Create a separate bridge network for containers a, b and web.
sudo docker network create \
    --driver bridge \
    --subnet "$SUBNET" \
    "$NETWORK"

# Start two Alpine containers on the custom bridge.
# The sleep command keeps the containers running during testing.
sudo docker run -d \
    --name exp6-a --network-alias a \
    --network "$NETWORK" \
    "$ALPINE_IMAGE" sleep infinity

sudo docker run -d \
    --name exp6-b --network-alias b \
    --network "$NETWORK" \
    "$ALPINE_IMAGE" sleep infinity

# Container c uses the default bridge for comparison.
sudo docker run -d \
    --name exp6-c \
    --network bridge \
    "$ALPINE_IMAGE" sleep infinity

# Publish host port 8080 to port 80 inside the Nginx container.
sudo docker run -d \
    --name web \
    --network "$NETWORK" \
    -p 8080:80 \
    "$WEB_IMAGE"

# Verify that all four containers are running.
sudo docker ps

# Display network configuration for subsequent measurements.
sudo docker network inspect "$NETWORK"

# Containers remain running for ping tests and packet capture.
# Cleanup will be performed separately after evidence collection.
# If setup fails, inspect existing resources before attempting
# another run to avoid duplicate container or network names.

set +x
echo "Experiment 6 environment created successfully."

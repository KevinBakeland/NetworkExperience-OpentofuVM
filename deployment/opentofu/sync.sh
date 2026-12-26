#!/bin/bash

set -euo pipefail

WORKSPACE="/home/student/opentofu/workspace"
LAST_COMMIT_FILE="/home/student/opentofu/last_applied_commit"

exec 9>/home/student/opentofu/sync.lock
flock -n 9 || exit 0

cd "$WORKSPACE"

echo "Checking GitHub for updates..."

if [ -n "$(git status --porcelain)" ]; then
    echo "Local changes detected. Synchronization cancelled."
    exit 1
fi

git fetch origin main
git merge --ff-only origin/main

CURRENT_COMMIT=$(git rev-parse HEAD)

if [ "$CURRENT_COMMIT" != "$(git rev-parse origin/main)" ]; then
    echo "Local branch differs from GitHub."
    exit 1
fi

if [ -f "$LAST_COMMIT_FILE" ]; then
    LAST_COMMIT=$(cat "$LAST_COMMIT_FILE")

    if [ "$CURRENT_COMMIT" = "$LAST_COMMIT" ]; then
        echo "No new commits detected."
        exit 0
    fi
fi

echo "Processing commit: $CURRENT_COMMIT"

echo "Initializing OpenTofu..."

sudo -n docker exec opentofu tofu init -input=false

echo "Validating configuration..."

sudo -n docker exec opentofu tofu validate

echo "Generating OpenTofu plan..."

sudo -n docker exec opentofu tofu plan \
    -var-file=/secrets/terraform.tfvars \
    -input=false \
    -no-color \
    -out=/state/auto.tfplan

echo "Checking for VM replacements..."

sudo -n docker exec opentofu tofu show -json /state/auto.tfplan |
python3 -c '
import json
import sys

plan = json.load(sys.stdin)

for resource in plan.get("resource_changes", []):
    actions = resource["change"]["actions"]

    if "delete" in actions and "create" in actions:
        print("VM replacement blocked:", resource["address"])
        sys.exit(1)

    if "delete" in actions:
        print("Deletion allowed:", resource["address"])

print("Plan check completed.")
'

echo "Applying OpenTofu plan..."

sudo -n docker exec opentofu tofu apply -parallelism=1 \
    -input=false \
    -no-color \
    /state/auto.tfplan

echo "$CURRENT_COMMIT" > "$LAST_COMMIT_FILE"

echo "Synchronization completed."

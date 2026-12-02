#!/bin/bash
# Checks that the retention branch's harness can reach its provider with the course key (does not print the key).
# Needs the branch checked out read-only at ~/work-data/11768/teammate-retention (git worktree of origin/feature/memory-retention).
cd ~/work-data/11768/teammate-retention || exit 1
FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3-flash python3 -m memory_canvas doctor --config configs/retention_fireworks_reference.toml --env-file "$HOME/Desktop/11768 project/.env" 2>&1 | head -30

#!/usr/bin/env bash
set -euo pipefail

if [[ "${ROS_DISTRO:-}" != "jazzy" ]]; then
  echo "Source ROS 2 Jazzy first: source /opt/ros/jazzy/setup.bash" >&2
  exit 1
fi

for command_name in vcs rosdep colcon; do
  if ! command -v "${command_name}" >/dev/null 2>&1; then
    echo "Missing required command: ${command_name}" >&2
    exit 1
  fi
done

root=$(cd -- "$(dirname -- "$(realpath "${BASH_SOURCE[0]}")")" && pwd)
src=$(dirname "$root")
manifest="$root/build_depends.repos"
target=sanehal

if [[ $# -eq 1 && $1 == --robot ]]; then
  target=sanehal_bringup
elif [[ $# -ne 0 ]]; then
  echo "Usage: $0 [--robot]" >&2
  exit 2
fi

# Use the same pinned revisions as CI. The Pi does not run the gamepad node.
source_manifest() {
  if [[ $target == sanehal_bringup ]]; then
    python3 - "$manifest" <<'PYTHON'
from pathlib import Path
import sys
import yaml

data = yaml.safe_load(Path(sys.argv[1]).read_text())
del data['repositories']['PlayStation-JoyInterface-ROS2']
yaml.safe_dump(data, sys.stdout)
PYTHON
  else
    cat "$manifest"
  fi
}

source_manifest | vcs import --recursive --skip-existing "$src"

# A development workspace can also contain the simulator and unrelated checkouts.
paths=$(colcon list --base-paths "$src" --packages-up-to "$target" --paths-only)
if [[ -z $paths ]]; then
  echo "No packages found for $target in $src" >&2
  exit 1
fi
mapfile -t packages <<< "$paths"
rosdep update
rosdep install -r -y -i --from-paths "${packages[@]}" --rosdistro jazzy

"""Which graphics processor this computer has, and so which build of Strata's engine reads the letters (D86).

- "metal": a Mac with Apple silicon
- "cuda": a Linux PC with an NVIDIA card, from the RTX 20 series on

Everything that differs between the two asks here. On any other computer `kind` is None and `why` says what is missing.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from dataclasses import dataclass

DRIVER = (580, 65)  # the oldest NVIDIA driver the pinned engine runs with (its engine-component.json)
OLDEST_CARD = 7.5  # NVIDIA's "compute capability" of the RTX 20 series
VIDEO_MEMORY = 6 * 1024 - 256  # MiB. Strata asks for 6 GB, and cards report a little less than is printed on the box


@dataclass(frozen=True)
class Machine:
    kind: str | None
    name: str = ""  # such as "NVIDIA GeForce RTX 2070, 8 GB"
    gpu: str = ""  # NVIDIA's own id of the chosen card, so that a computer with several uses one
    why: str = ""  # what is missing, when kind is None


_found: Machine | None = None


def machine() -> Machine:
    """Asked on every request, so a usable one is remembered. A missing one is looked for again: a driver may load late."""
    global _found
    if _found is None:
        found = detect()
        if found.kind is None:
            return found
        _found = found
    return _found


def detect() -> Machine:
    if sys.platform == "darwin":
        if platform.machine() != "arm64":
            return Machine(None, why="Helo needs a Mac with Apple silicon.")
        return Machine("metal", "Mac with Apple silicon")
    if sys.platform != "linux" or platform.machine() != "x86_64":
        return Machine(None, why="Helo reads on a Mac with Apple silicon, or on a Linux PC with an NVIDIA card.")
    try:
        done = subprocess.run(["nvidia-smi", "--query-gpu=uuid,name,memory.total,driver_version,compute_cap", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return Machine(None, why="No NVIDIA driver was found (nvidia-smi).")
    if done.returncode:
        return Machine(None, why="The NVIDIA driver does not answer (nvidia-smi). After an update of the driver, restart the computer.")
    return choose(done.stdout)


def choose(listed: str) -> Machine:
    """The card with the most memory among those that can read. CUDA_VISIBLE_DEVICES, where somebody set it, decides instead."""
    cards, why = [], "No NVIDIA card was found."
    for line in listed.strip().splitlines():
        try:
            gpu, name, memory, driver, capability = (part.strip() for part in line.split(","))
            size, version = int(memory), tuple(int(n) for n in driver.split(".")[:2])
            if float(capability) < OLDEST_CARD:
                why = f"{name} is too old. Helo needs an NVIDIA RTX 20 or newer."
            elif size < VIDEO_MEMORY:
                why = f"{name} has too little memory. Helo needs 6 GB on the card."
            elif version < DRIVER:
                why = f"The NVIDIA driver {driver} is too old. Helo needs {DRIVER[0]}.{DRIVER[1]} or newer."
            else:
                cards.append((size, Machine("cuda", f"{name}, {round(size / 1024)} GB", gpu)))
        except ValueError:  # "[N/A]" for a card that does not say
            continue
    if not cards:
        return Machine(None, why=why)
    best = max(cards, key=lambda c: c[0])[1]
    return Machine(best.kind, best.name, os.environ["CUDA_VISIBLE_DEVICES"]) if os.environ.get("CUDA_VISIBLE_DEVICES") else best

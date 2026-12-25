"""Which graphics processor is found, with the driver's answer written out."""

import subprocess
from types import SimpleNamespace

import pytest

from helo.reading import hardware, process
from helo.reading.hardware import choose, detect, machine

RTX_2070 = "GPU-1, NVIDIA GeForce RTX 2070, 8192, 580.196.07, 7.5\n"


@pytest.fixture(autouse=True)
def no_choice_made(monkeypatch):
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)


def _computer(monkeypatch, system, chip, smi=None):
    monkeypatch.setattr(hardware.sys, "platform", system)
    monkeypatch.setattr(hardware.platform, "machine", lambda: chip)

    def run(*_, **__):
        if smi is None:
            raise FileNotFoundError
        return SimpleNamespace(returncode=0 if smi else 9, stdout=smi)

    monkeypatch.setattr(hardware.subprocess, "run", run)


def test_a_mac_and_a_pc_are_told_apart(monkeypatch):
    _computer(monkeypatch, "darwin", "arm64")
    assert detect().kind == "metal"
    _computer(monkeypatch, "linux", "x86_64", RTX_2070)
    assert (detect().kind, detect().name, detect().gpu) == ("cuda", "NVIDIA GeForce RTX 2070, 8 GB", "GPU-1")


@pytest.mark.parametrize("system, chip, smi, why", [
    ("darwin", "x86_64", None, "Apple silicon"), ("win32", "AMD64", None, "Linux PC"),
    ("linux", "x86_64", None, "No NVIDIA driver"), ("linux", "x86_64", "", "restart"), ("linux", "x86_64", "\n", "No NVIDIA card")])
def test_any_other_computer_is_told_what_is_missing(monkeypatch, system, chip, smi, why):
    _computer(monkeypatch, system, chip, smi)
    assert detect().kind is None and why in detect().why


@pytest.mark.parametrize("card, why", [
    ("GPU-1, NVIDIA GeForce GTX 1080, 8192, 580.196.07, 6.1", "too old"),
    ("GPU-1, NVIDIA GeForce GTX 1650, 4096, 580.196.07, 7.5", "too little memory"),
    ("GPU-1, NVIDIA GeForce RTX 2070, 8192, 570.86.10, 7.5", "driver 570.86.10 is too old"),
    ("GPU-1, NVIDIA Thing, [N/A], 580.196.07, 7.5", "No NVIDIA card")])
def test_a_card_that_cannot_read_is_not_used(card, why):
    assert choose(card).kind is None and why in choose(card).why


def test_the_card_with_the_most_memory_reads_unless_somebody_chose(monkeypatch):
    two = RTX_2070 + "GPU-2, NVIDIA GeForce RTX 3090, 24576, 580.196.07, 8.6\n"
    assert choose(two).gpu == "GPU-2"
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "0")
    assert choose(two).gpu == "0"


def test_a_missing_driver_is_looked_for_again_and_a_found_card_is_remembered(monkeypatch):
    monkeypatch.setattr(hardware, "_found", None)
    _computer(monkeypatch, "linux", "x86_64")
    assert machine().kind is None
    _computer(monkeypatch, "linux", "x86_64", RTX_2070)
    assert machine().kind == "cuda"
    _computer(monkeypatch, "linux", "x86_64")
    assert machine().kind == "cuda"


def test_bubblewrap_counts_only_where_it_works(monkeypatch):
    """Some systems install it, but do not let it make a network of its own."""
    monkeypatch.setattr(process.sys, "platform", "linux")
    monkeypatch.setattr(process, "_bubblewrap_works", False)
    monkeypatch.setattr(process.shutil, "which", lambda _: "/usr/bin/bwrap")
    monkeypatch.setattr(process.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 1))
    assert process.sandbox() is None
    with pytest.raises(RuntimeError, match="bubblewrap"):
        process.without_network(["true"])
    monkeypatch.setattr(process.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0))
    assert "--unshare-net" in process.without_network(["true"])

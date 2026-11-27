"""Installed Research Pods command dispatch."""

import argparse
import sys
from importlib import import_module
from importlib.resources import files


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="research-pods", description=__doc__)
    version = files("research_pods").joinpath("resources", "VERSION").read_text().strip()
    parser.add_argument("--version", action="version", version="research-pods " + version)
    parser.add_argument("command", choices=("pod", "dashboard", "research", "harness", "science"))
    if not argv or argv[0] in ("-h", "--help"):
        parser.parse_args(argv)
    command = parser.parse_args(argv[:1]).command
    return import_module(f"research_pods.cli.{command}").main(argv[1:])

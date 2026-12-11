"""Backwards-compatibility shim for the Monebod CLI (formerly om)."""

from cli.monebod import app, main

__all__ = ["app", "main"]

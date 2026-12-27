"""Antislop reviews what a Git change adds and reports where it cuts corners."""

from .changes import Finding, Review, review
from .git import Change

__all__ = ["Change", "Finding", "Review", "review"]

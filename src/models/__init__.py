"""Importing the package registers every table in `Base.metadata`."""

from src.models import cinema_models, reservation_models, user_models

__all__ = ["cinema_models", "reservation_models", "user_models"]

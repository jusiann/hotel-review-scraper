"""Monthly free-tier quota guard to ensure collectors never exceed free allowances."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from src.config import QUOTA_FILE


def current_month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class QuotaExceededError(RuntimeError):
    """Raised when a provider has reached its configured monthly free-tier limit."""


class QuotaTracker:
    """Persists monthly per-provider usage counters in a local JSON file."""

    def __init__(self, limits: Dict[str, int], state_file: Path = QUOTA_FILE) -> None:
        self.limits = dict(limits)
        self.state_file = state_file
        self._state = self._load()

    def _load(self) -> Dict[str, Dict[str, int]]:
        if not self.state_file.exists():
            return {}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {}

    def _save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(
            json.dumps(self._state, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def used(self, provider: str, month: str | None = None) -> int:
        month_key = month or current_month_key()
        return int(self._state.get(month_key, {}).get(provider, 0))

    def limit(self, provider: str) -> int:
        return int(self.limits.get(provider, 0))

    def remaining(self, provider: str, month: str | None = None) -> int:
        lim = self.limit(provider)
        if lim <= 0:
            return 10**9  # unlimited / local collector
        return max(0, lim - self.used(provider, month))

    def can_consume(self, provider: str, amount: int = 1) -> bool:
        lim = self.limit(provider)
        if lim <= 0:
            return True
        return self.used(provider) + amount <= lim

    def consume(self, provider: str, amount: int = 1) -> int:
        """Record usage and return remaining quota. Raises QuotaExceededError if over limit."""
        if amount <= 0:
            return self.remaining(provider)
        if not self.can_consume(provider, amount):
            raise QuotaExceededError(
                f"'{provider}' aylık ücretsiz kota limitine ulaştı "
                f"({self.used(provider)}/{self.limit(provider)})."
            )
        month_key = current_month_key()
        self._state.setdefault(month_key, {})
        self._state[month_key][provider] = self.used(provider, month_key) + amount
        self._save()
        return self.remaining(provider, month_key)

    def summary(self) -> Dict[str, Dict[str, int]]:
        month_key = current_month_key()
        result: Dict[str, Dict[str, int]] = {}
        for provider, lim in self.limits.items():
            used_val = self.used(provider, month_key)
            result[provider] = {
                "used": used_val,
                "limit": lim,
                "remaining": max(0, lim - used_val),
            }
        return result

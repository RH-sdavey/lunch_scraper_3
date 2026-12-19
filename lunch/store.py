"""The last good menu of every restaurant, kept in memory and in one small JSON file."""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from .models import Entry

log = logging.getLogger(__name__)

CACHE_VERSION = 5  # goes up when the models change shape, so an older file is read again


@dataclass
class CacheFile:
    """The file's content."""

    version: int = CACHE_VERSION
    entries: dict[str, Entry] = field(default_factory=dict)


CACHE_FORMAT = TypeAdapter(CacheFile)


class MenuStore:
    """The entries by restaurant id. It starts from whatever the file holds."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._entries = self._load()

    def get(self, restaurant_id: str) -> Entry | None:
        """A restaurant's entry, or None before its first check."""
        return self._entries.get(restaurant_id)

    def put(self, restaurant_id: str, entry: Entry) -> None:
        """Keep an entry. The file is replaced in one move, so a crash can't leave half of it."""
        self._entries[restaurant_id] = entry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        draft.write_bytes(CACHE_FORMAT.dump_json(CacheFile(entries=self._entries), indent=1))
        draft.replace(self.path)

    def _load(self) -> dict[str, Entry]:
        try:
            cache = CACHE_FORMAT.validate_json(self.path.read_bytes())
        except FileNotFoundError:
            return {}
        except ValidationError:
            log.warning("The menu cache can't be read, so every restaurant is checked again")
            return {}
        return cache.entries if cache.version == CACHE_VERSION else {}

"""
HDRI Library — scans a folder of .exr/.hdr files, manages metadata,
thumbnails, and provides the data model for the Qt panel's HDRI browser.
"""

import os
import json
import hashlib
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict


SUPPORTED_EXTENSIONS = {".exr", ".hdr", ".hdri", ".tx"}


@dataclass
class HDRIEntry:
    """Metadata for a single HDRI file."""
    name: str
    filepath: str
    filename: str
    extension: str
    size_bytes: int = 0
    size_mb: float = 0.0
    thumbnail_path: str = ""
    tags: List[str] = field(default_factory=list)
    checksum: str = ""

    def to_dict(self):
        return asdict(self)


class HDRILibrary:
    """
    Manages a directory of HDRI environment maps.

    Scans the folder, caches metadata, generates thumbnail paths,
    and provides filtering/search for the Qt panel.
    """

    def __init__(self, library_dir, thumbnail_dir=None):
        self.library_dir = os.path.abspath(library_dir)
        self.thumbnail_dir = thumbnail_dir or os.path.join(
            self.library_dir, ".thumbnails"
        )
        self._entries: Dict[str, HDRIEntry] = {}
        self._metadata_cache_path = os.path.join(
            self.library_dir, ".hdri_library_cache.json"
        )

        os.makedirs(self.library_dir, exist_ok=True)
        os.makedirs(self.thumbnail_dir, exist_ok=True)

    def scan(self):
        """Scan the library directory and build the entry list."""
        self._entries.clear()

        if not os.path.isdir(self.library_dir):
            return

        for filename in sorted(os.listdir(self.library_dir)):
            filepath = os.path.join(self.library_dir, filename)
            if not os.path.isfile(filepath):
                continue

            ext = os.path.splitext(filename)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS:
                continue

            name = os.path.splitext(filename)[0]
            size_bytes = os.path.getsize(filepath)

            thumb_name = f"{name}.jpg"
            thumb_path = os.path.join(self.thumbnail_dir, thumb_name)

            entry = HDRIEntry(
                name=_clean_name(name),
                filepath=filepath,
                filename=filename,
                extension=ext,
                size_bytes=size_bytes,
                size_mb=round(size_bytes / (1024 * 1024), 1),
                thumbnail_path=thumb_path if os.path.exists(thumb_path) else "",
                tags=_auto_tag(name),
            )
            self._entries[filename] = entry

        self._load_user_metadata()

    def get_entries(self) -> List[HDRIEntry]:
        """Return all HDRI entries sorted by name."""
        return sorted(self._entries.values(), key=lambda e: e.name.lower())

    def get_entry(self, filename) -> Optional[HDRIEntry]:
        return self._entries.get(filename)

    def get_filepaths(self) -> List[str]:
        """Return all HDRI file paths."""
        return [e.filepath for e in self.get_entries()]

    def get_names(self) -> List[str]:
        return [e.name for e in self.get_entries()]

    def search(self, query) -> List[HDRIEntry]:
        """Filter entries by name or tag substring match."""
        q = query.lower().strip()
        if not q:
            return self.get_entries()
        results = []
        for entry in self.get_entries():
            if q in entry.name.lower():
                results.append(entry)
                continue
            if any(q in tag.lower() for tag in entry.tags):
                results.append(entry)
        return results

    def filter_by_tag(self, tag) -> List[HDRIEntry]:
        tag_lower = tag.lower()
        return [
            e for e in self.get_entries()
            if any(tag_lower in t.lower() for t in e.tags)
        ]

    def get_all_tags(self) -> List[str]:
        """Return sorted unique tags across all entries."""
        tags = set()
        for entry in self._entries.values():
            tags.update(entry.tags)
        return sorted(tags)

    def set_tags(self, filename, tags):
        """Set custom tags for an HDRI entry and persist."""
        if filename in self._entries:
            self._entries[filename].tags = tags
            self._save_user_metadata()

    def get_variant_map(self) -> Dict[str, str]:
        """
        Return a dict suitable for USD VariantSet creation.
        Maps cleaned names to file paths.
        """
        return {e.name: e.filepath for e in self.get_entries()}

    def entries_missing_thumbnails(self) -> List[HDRIEntry]:
        """Return entries that don't have a thumbnail yet."""
        return [e for e in self.get_entries() if not e.thumbnail_path]

    def count(self) -> int:
        return len(self._entries)

    def compute_checksum(self, filename, algorithm="md5"):
        """Compute file hash for an HDRI (useful for pipeline validation)."""
        entry = self._entries.get(filename)
        if not entry:
            return ""

        h = hashlib.new(algorithm)
        with open(entry.filepath, "rb") as f:
            while True:
                chunk = f.read(8192)
                if not chunk:
                    break
                h.update(chunk)

        entry.checksum = h.hexdigest()
        return entry.checksum

    # --- Persistence ---

    def _save_user_metadata(self):
        """Persist user-defined tags and metadata to a sidecar JSON."""
        data = {}
        for filename, entry in self._entries.items():
            if entry.tags:
                data[filename] = {"tags": entry.tags}

        with open(self._metadata_cache_path, "w") as f:
            json.dump(data, f, indent=2)

    def _load_user_metadata(self):
        """Load user-defined tags from sidecar JSON."""
        if not os.path.exists(self._metadata_cache_path):
            return

        try:
            with open(self._metadata_cache_path, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, IOError):
            return

        for filename, meta in data.items():
            if filename in self._entries and "tags" in meta:
                existing_auto = set(self._entries[filename].tags)
                user_tags = set(meta["tags"])
                self._entries[filename].tags = sorted(existing_auto | user_tags)


def _clean_name(raw_name):
    """Convert filename stem to a display name."""
    name = raw_name.replace("_", " ").replace("-", " ")
    return name.title()


def _auto_tag(name):
    """Generate automatic tags based on filename keywords."""
    tags = []
    name_lower = name.lower()

    tag_keywords = {
        "studio": "Studio",
        "indoor": "Indoor",
        "outdoor": "Outdoor",
        "overcast": "Overcast",
        "sunset": "Sunset",
        "sunrise": "Sunrise",
        "night": "Night",
        "cloudy": "Cloudy",
        "dramatic": "Dramatic",
        "softbox": "Studio",
        "courtyard": "Outdoor",
        "forest": "Nature",
        "desert": "Desert",
        "urban": "Urban",
        "sky": "Sky",
        "hdri": "HDRI",
        "hdr": "HDRI",
        "neutral": "Neutral",
        "warm": "Warm",
        "cool": "Cool",
    }

    for keyword, tag in tag_keywords.items():
        if keyword in name_lower and tag not in tags:
            tags.append(tag)

    return tags

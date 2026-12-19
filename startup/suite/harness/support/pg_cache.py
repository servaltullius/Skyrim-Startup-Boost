"""Paths of generated caches with separate restoration checks."""

SMART_TALK = "mods/TAKEALOOK - MCM and INI/SKSE/Plugins/SmartTalk_QuestCache.json"


def classification(key):
    if not key.casefold().endswith("/classification.bin"):
        return False
    parts = key.casefold().split("/")
    if not all(p and p not in (".", "..") and not {":", "\\"}.intersection(p) for p in parts):
        return False
    provider = (len(parts) == 7 and parts[0] == "mods") or (len(parts) == 6 and parts[0] == "overwrite")
    return provider and parts[-5:] == ["skse", "plugins", "pglite", "cache", "classification.bin"]

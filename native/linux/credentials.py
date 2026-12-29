"""OS Secret Service integration. Keys never pass through command arguments."""
import getpass
import sys

from vision import VisionError


def credential(action="lookup", value=None, *, provider="nvidia"):
    name = {"gemini": "Gemini", "groq": "Groq", "nvidia": "NVIDIA"}[provider]
    try:
        import gi
        gi.require_version("Secret", "1")
        from gi.repository import Secret
        schema = Secret.Schema.new("org.example.DesktopAssistant." + name,
                                   Secret.SchemaFlags.NONE,
                                   {"provider": Secret.SchemaAttributeType.STRING})
        attrs = {"provider": provider}
        if action == "clear":
            Secret.password_clear_sync(schema, attrs, None)
            return
        if action == "store":
            if value is None and not sys.stdin.isatty():
                raise VisionError("Use an interactive terminal")
            value = value or getpass.getpass(f"New {name} key (hidden): ").strip()
            if not value or not value.isascii() or not value.isprintable() or " " in value:
                raise VisionError("Invalid key")
            if not Secret.password_store_sync(schema, attrs, Secret.COLLECTION_DEFAULT,
                                               "Desktop Assistant " + name, value, None):
                raise VisionError("Key storage failed")
            return
        key = Secret.password_lookup_sync(schema, attrs, None)
        if not key:
            raise VisionError(f"Set {name} key first")
        return key
    except VisionError:
        raise
    except Exception:
        raise VisionError("Check Secret Service keyring") from None

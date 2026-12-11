"""Build deterministic .inkplugin archives and the InkStruct registry index."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent.parent
RELEASES = "https://github.com/lixiang1haoo-glitch/InkStruct-Plugins/releases/download"
MAX_PACKAGE = 512 * 1024
MAX_MEMBER = 128 * 1024
PNG_HEADER = b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR"
LEGACY_PERMISSIONS = {"ui.contribute", "plotter.plan.read", "plotter.start_at.propose"}
MINIMUM_HOSTS = {"plotter.orientation.propose": (0, 2, 10), "plotter.pressure.propose": (0, 2, 12)}
PERMISSIONS = LEGACY_PERMISSIONS | MINIMUM_HOSTS.keys()
VERSION = r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
PLUGIN_ID = r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){2,}"


def read_member(folder, name, pattern):
    if not isinstance(name, str) or not re.fullmatch(pattern, name):
        raise ValueError(f"{folder.name}: invalid package member {name!r}")
    path = folder / name
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_MEMBER:
        raise ValueError(f"{folder.name}: missing or oversized package member {name}")
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n") if path.suffix == ".json" else data


def build(folder):
    manifest_bytes = read_member(folder, "plugin.json", "plugin[.]json")
    manifest = json.loads(manifest_bytes)
    plugin_id, version = manifest["id"], manifest["version"]
    if not re.fullmatch(PLUGIN_ID, plugin_id) or plugin_id != folder.name or len(plugin_id) > 96:
        raise ValueError(f"{folder.name}: plugin identifier must match its directory")
    if not re.fullmatch(VERSION, version) or any(len(part) > 5 for part in version.split(".")):
        raise ValueError(f"{folder.name}: invalid plugin version")
    if manifest.get("manifest_version") != 1 or manifest.get("entrypoints"):
        raise ValueError(f"{folder.name}: only declarative interface packages are supported")
    fields = ("name", "author", "description")
    for field, limit in zip(fields, (80, 120, 1000)):
        value = manifest[field]
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError(f"{folder.name}: invalid {field}")
    host = manifest["host"]
    minimum, maximum = host["min"], host.get("max_exclusive", "")
    for bound in (minimum, maximum) if maximum else (minimum,):
        if not re.fullmatch(VERSION, bound) or any(len(part) > 5 for part in bound.split(".")):
            raise ValueError(f"{folder.name}: invalid supported application version")
    if maximum and tuple(map(int, minimum.split("."))) >= tuple(map(int, maximum.split("."))):
        raise ValueError(f"{folder.name}: invalid compatibility range")
    ui_name = manifest["ui"]
    ui_bytes = read_member(folder, ui_name, r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*\.json")
    if ui_name == "plugin.json":
        raise ValueError(f"{folder.name}: UI and manifest need distinct files")
    ui = json.loads(ui_bytes)
    permissions = ui["permissions"]
    if (ui.get("schema_version") != 1 or not isinstance(permissions, list)
            or not {"ui.contribute"} <= set(permissions) <= PERMISSIONS or len(set(permissions)) != len(permissions)):
        raise ValueError(f"{folder.name}: invalid or unsupported UI permissions")
    views = ui.get("views")
    settings = ui.get("settings_view")
    if not isinstance(views, list) or not views:
        raise ValueError(f"{folder.name}: the package needs one or more views")
    if settings is not None:
        settings_views = [view for view in views if isinstance(view, dict)
                          and view.get("id") == settings and view.get("context") == "plugin.settings"]
        if not isinstance(settings, str) or not settings or len(settings_views) != 1:
            raise ValueError(f"{folder.name}: settings_view must reference one plugin.settings view")
    elif not ui.get("commands"):
        raise ValueError(f"{folder.name}: the package needs a command or a settings view")
    for permission in permissions:
        required = MINIMUM_HOSTS.get(permission)
        if required is not None and tuple(map(int, minimum.split("."))) < required:
            raise ValueError(f"{folder.name}: {permission} requires InkStruct {'.'.join(map(str, required))} or newer")
    files = {"plugin.json": manifest_bytes, ui_name: ui_bytes}
    icon_data = b""
    if icon := manifest.get("icon"):
        icon_data = read_member(folder, icon, r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}\.png")
        if not 33 <= len(icon_data) <= 64 * 1024 or not icon_data.startswith(PNG_HEADER):
            raise ValueError(f"{folder.name}: icon must be a PNG of at most 64 KiB")
        if not all(0 < int.from_bytes(icon_data[i:i + 4], "big") <= 256 for i in (16, 20)):
            raise ValueError(f"{folder.name}: icon dimensions must be at most 256 × 256")
        files[icon] = icon_data
    asset = f"{plugin_id}-{version}.inkplugin"
    target = ROOT / "dist" / asset
    with ZipFile(target, "w", ZIP_STORED) as archive:
        for name, payload in sorted(files.items()):
            member = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = 0o100644 << 16
            archive.writestr(member, payload)
    content = target.read_bytes()
    if len(content) > MAX_PACKAGE:
        raise ValueError(f"{folder.name}: package exceeds 512 KiB")
    tag = f"{plugin_id}-v{version}"
    return {
        "id": plugin_id, "version": version, **{field: manifest[field] for field in fields},
        "host": host, "permissions": sorted(permissions), "icon": base64.b64encode(icon_data).decode("ascii"),
        "url": f"{RELEASES}/{tag}/{asset}", "sha256": sha256(content).hexdigest(), "size": len(content),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    (ROOT / "dist").mkdir(exist_ok=True)
    folders = sorted((ROOT / "plugins").iterdir())
    if len(folders) > 250 or any(not path.is_dir() or path.is_symlink() for path in folders):
        raise ValueError("The plugins folder may contain up to 250 plugin directories.")
    entries = [build(folder) for folder in folders]
    legacy = [entry for entry in entries if set(entry["permissions"]) <= LEGACY_PERMISSIONS]
    for filename, version, clients in (("catalog.json", 1, legacy), ("catalog-v2.json", 2, entries)):
        data = (json.dumps({"schema_version": version, "plugins": clients}, ensure_ascii=False, indent=2)
                + "\n").encode("utf-8")
        if len(data) > 2 * 1024 * 1024:
            raise ValueError(f"{filename} exceeds 2 MiB.")
        destination = ROOT / filename
        if args.check:
            if not destination.exists() or destination.read_bytes() != data:
                raise ValueError(f"Run python tools/build_catalog.py and commit {filename}.")
        else:
            destination.write_bytes(data)
    print(f"Validated {len(entries)} plugins.")


if __name__ == "__main__":
    main()

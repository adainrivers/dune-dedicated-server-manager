"""Refresh the manager catalogs from the Data directory of a Dune game extract."""

import argparse
import json
from pathlib import Path


OUTPUT = Path(__file__).resolve().parents[1] / "crates/dune-server-service/data"
CATEGORIES = {
    "Augments": "weapons", "BuildingBlueprints": "buildings", "BuildingSets": "buildings",
    "FactionReputation": "misc", "ItemMods": "weapons", "MiscEquipment": "misc",
    "ReferenceItem": "misc", "Sinkcharts": "misc", "SolidFuels": "consumables",
}


def assets(path):
    return json.loads(path.read_bytes())


def table(path):
    return next(asset for asset in assets(path) if "Rows" in asset)


def display_name(value, fallback):
    return (value.get("LocalizedString") or value.get("SourceString") or "").strip() or fallback


def items(content):
    base = table(content / "Dune/Systems/Items/CDT_BaseItems.json")
    sources = {}
    for parent in base["Properties"]["ParentTables"]:
        package = parent["ObjectPath"].split(".")[0]
        if not package.startswith("/Game/"):
            raise ValueError(f"Unknown item table mount: {package}")
        path = (content / package.removeprefix("/Game/")).with_suffix(".json")
        source = path.stem.removeprefix("DT_BaseItems_")
        for item_id in table(path)["Rows"]:
            sources[item_id.casefold()] = source

    result = []
    for item_id, row in base["Rows"].items():
        source = sources[item_id.casefold()]
        result.append(dict(id=item_id, name=display_name(row["StaticData"]["Name"], item_id),
                           category=CATEGORIES.get(source, source.lower()), source=source))
    return sorted(result, key=lambda item: (item["source"], item["id"]))


def vehicles(systems):
    result = []
    for key, row in table(systems / "Vehicles/DT_VehicleTemplates.json")["Rows"].items():
        actor = row["m_VehicleActorClass"]["AssetPathName"]
        if actor and actor != "None":
            templates = [entry["Key"] for entry in row["m_Templates"]
                         if entry["Value"]["m_bShowInCheatMenu"]]
            result.append(dict(id=key, actor_class=actor, templates=templates))
    return result


def skills(systems):
    result = []
    for row in table(systems / "Progression/DT_TrainingModules.json")["Rows"].values():
        key = row["Tag"]["TagName"]
        result.append(dict(id=key, name=display_name(row["DisplayName"], key),
                           category=row["SkillArea"].split("::")[-1], maxLevel=row["MaxLevel"]))
    return sorted(result, key=lambda item: (item["category"], item["id"]))


def xp_events(systems):
    result = []
    for row in table(systems / "Progression/DT_XPEventsDataTable.json")["Rows"].values():
        key = row["m_XPEventTag"]["TagName"]
        result.append(dict(id=key, family=".".join(key.split(".")[:2]),
                           constant=row["m_XPConstant"]["Name"]))
    return sorted(result, key=lambda item: item["id"])


def journey_nodes(systems):
    result = {}
    for path in (systems / "MnemonicRecall/Data/JourneyCards").rglob("*.json"):
        names = {}
        for node in assets(path):
            if node["Type"] != "JourneyStoryNode":
                continue
            outer = node["Outer"]["ObjectName"].split("'", 1)[1][:-1]
            separator = "." if ":" in outer else ":"
            names[outer + separator + node["Name"]] = node["Properties"]["m_UniqueName"]

        for address, label in names.items():
            card, tree = address.split(":", 1)
            prefix = card + ":"
            parts = []
            for segment in tree.split("."):
                prefix += segment
                parts.append(names[prefix])
                prefix += "."
            node_id = ".".join(parts)
            result[node_id] = dict(id=node_id, label=label, card=card, category=path.parent.name)
    return sorted(result.values(), key=lambda node: (node["category"], node["card"], node["id"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Extracted Data directory containing DuneSandbox")
    content = parser.parse_args().data / "DuneSandbox/Content"
    systems = content / "Dune/Systems"
    catalogs = {
        "items": items(content),
        "vehicles": vehicles(systems),
        "skill-modules": skills(systems),
        "journey-nodes": journey_nodes(systems),
        "xp-event-tags": xp_events(systems),
    }
    for name, rows in catalogs.items():
        if not rows:
            raise ValueError(f"Empty catalog: {name}")
    for name, rows in catalogs.items():
        style = {"separators": (",", ":")} if name == "items" else {"indent": 2}
        (OUTPUT / f"{name}.json").write_bytes(json.dumps(rows, **style).encode() + b"\n")
        print(f"{name}: {len(rows)}")


if __name__ == "__main__":
    main()

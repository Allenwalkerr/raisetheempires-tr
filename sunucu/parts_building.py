"""Parts of a building that is finished the normal way (all parts collected, "finish" in the parts dialog).

What the client does (assets/ZGame.109338.swf, read with turkce/araclar/abc.py):
- BuildingPartsDialogState.showDialog (and the Cyber, Amity, AMS, Capsule and Surveillance variants) opens
  BuildingPartsGather for the GameItem of the building (@Data.gameData), if the building has parts to collect.
- PartsGather.onFinishClick: when canFinish (haveCount >= requiredCount in every slot), for each slot
  Player.removeInventoryItem(partItem.code, requiredCount), then completePartsItem -> BuildingPartsGather dispatches
  FINISHED -> BuildingPartsDialogState.onFinished -> clickNextState, which reaches the server as a setState.
- PartsGather.updateSlots: a slot for each of the first min(numParts, NUM_SLOTS = 4) parts, requiredCount =
  PartsBuildingItem.getPartCountForIndex(index).
- Player.removeInventoryItem: only if the inventory has at least that many; it subtracts and keeps a 0.
The server does the same when it gets the setState that leaves such a state. The event buildings (volcano and the
others) and the Titan lab have their own part handling (event_buildings.py, titan_lab.py) and other state classes.
"""
from flask import session

from game_settings import lookup_item_by_name, simple_list

# className of the states in the game XML whose parts window removes the parts when it finishes (PartsGather.onFinishClick;
# MechLabPartsDialog: MechLabPartsGather.onFinish removes nothing). SurveillanceScanPartsDialogState extends DialogState,
# not BuildingPartsDialogState: SurveillanceScanPartsGather.onFinishClick removes the parts and
# SurveillanceScanPartsDialogState.onFinished sends the setState only while UnitDropManager.numUnrevealedUnits > 0, so a
# setState that leaves that state still means the parts were taken.
DIALOG_CLASSES = ("BuildingPartsDialog", "AMSBuildingPartsDialog", "BuildingPartsCyber", "BuildingPartsAmity",
                  "CapsuleHousingParts", "SurveillanceScanPartsDialog")
NEIGHBORHOOD_CLASS = "NeighborhoodDialog"  # its states say partsFrom="NeighborhoodParts1" / "NeighborhoodParts2"
NUM_SLOTS = 4  # PartsGather.<cinit>
# ZGlobal.<cinit>: EXPERIMENT_BUILDING_BUILDABLE_PARTS_V2..V6 are 2..6, anything else reads countv1
COUNT_VARIANTS = (2, 3, 4, 5, 6)


def _int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def experiment_variant(name):
    """ExperimentsManager.getExperimentVariant: 0 for an experiment the player is not in."""
    return _int(session['user_object'].get("experiments", {}).get(name, 0))


def part_count(item, part):
    """PartsBuildingItem.getPartCountForIndex for a part (an element of the item's "part") of the item."""
    modifier = item.get("partsAsnCountModifier")
    if modifier and modifier.get("-experiment") is not None \
            and experiment_variant(modifier["-experiment"]) == _int(modifier.get("-variant"), None):
        user = session['user_object']
        asn = user.get("playerAsn", 0)
        initial = user.get("partsGatherInitAsn")
        if isinstance(initial, dict) and initial.get(modifier.get("-asnIdentifier")) is not None:
            asn = initial[modifier["-asnIdentifier"]]
        count = float(asn) * float(modifier.get("-asnMultiplier", 0))
        if count < float(modifier["-min"]):
            count = float(modifier["-min"])
        elif count > float(modifier["-max"]):
            count = float(modifier["-max"])
        return int(count)
    experiment = item.get("partsExperiment")
    if experiment is None:
        return _int(part.get("-count"))
    variant = experiment_variant(experiment)
    return _int(part.get("-countv%d" % variant if variant in COUNT_VARIANTS else "-countv1"))


def remove_parts(world_object, state):
    """The setState that leaves a parts dialog state: the client has just removed the parts it asked for."""
    if state.get("-className") == NEIGHBORHOOD_CLASS and state.get("-partsFrom"):
        item = lookup_item_by_name(state["-partsFrom"])  # NeighborhoodDialogState.showPartDialog: the stage's parts item
    elif state.get("-className") in DIALOG_CLASSES:
        item = lookup_item_by_name(world_object["itemName"])
    else:
        return
    items = session['user_object']["userInfo"]["player"]["inventory"]["items"]
    for part in simple_list(item.get("part", []))[:NUM_SLOTS]:
        count = part_count(item, part)
        code = part["-code"]
        if items.get(code) and items[code] >= count:
            items[code] -= count
            print("Parts of", item["-code"], world_object["id"], ": removed", count, "of", code)

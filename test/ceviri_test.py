"""The Turkish texts (turkce/mod/turkce/assets/29oct2012/en_US.xml) against the game's English ones.

BattleSelectPopup.loadMap shows map_<code>_desc for an island; where its English text is the same as the island's
title (map_<code>_title), the Turkish one must be the same Turkish title, not stay English."""
import os
import xml.etree.ElementTree as ET

HERE = os.path.dirname(__file__)


def campaign(path):
    root = ET.parse(os.path.join(HERE, "..", path)).getroot()
    return {s.get("key"): s.find("original").text for p in root if p.get("name") == "Campaign" for s in p
            if s.find("original") is not None}


ENGLISH = campaign("assets/29oct2012/en_US.xml")
TURKISH = campaign("turkce/mod/turkce/assets/29oct2012/en_US.xml")


def test_island_descriptions_like_their_title_are_turkish():
    pairs = [(key, key[:-len("_desc")] + "_title") for key in ENGLISH if key.startswith("map_") and key.endswith("_desc")]
    same = [(d, t) for d, t in pairs if t in ENGLISH and ENGLISH[d] == ENGLISH[t] and TURKISH.get(t) != ENGLISH[t]]
    assert len(same) >= 30  # C006-C017 and the D islands with a translated title
    assert {d: TURKISH[d] for d, t in same} == {d: TURKISH[t] for d, t in same}


def test_placeholder_descriptions_stay_as_they_are():
    """"C001 Campaign Description" and the like are never shown; they are not translated."""
    assert TURKISH["map_C001_desc"] == ENGLISH["map_C001_desc"] == "C001 Campaign Description"

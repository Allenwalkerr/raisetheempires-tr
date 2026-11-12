"""The Turkish names of units in the game's texts (turkce/mod/turkce/assets/29oct2012/en_US.xml, which the client
reads): no doubled words, no misleading terms, and the same name in the unit's card and in the sentences.

Taken from the game: the combat target labels are CombatChain's grades (GreatTarget, GoodTarget, PoorTarget: a POOR
grade is the lowest chance to hit, so the target is hard, not weak)."""
import os
import re
import xml.etree.ElementTree as ET

import pytest

HERE = os.path.dirname(__file__)


def texts(path):
    root = ET.parse(os.path.join(HERE, "..", path)).getroot()
    return {(p.get("name"), s.get("key")): s.find("original").text or "" for p in root.iter("pkg")
            for s in p.findall("string") if s.find("original") is not None}


ENGLISH = texts("assets/29oct2012/en_US.xml")
TURKISH = texts("turkce/mod/turkce/assets/29oct2012/en_US.xml")


def turkish_where_english(pattern):
    """The translated texts whose English says pattern (texts left English on purpose, as the quest trees the
    server does not offer, are left out)."""
    return {key: TURKISH[key] for key, text in ENGLISH.items()
            if re.search(pattern, text) and key in TURKISH and TURKISH[key] != text}


def test_the_target_labels_say_how_hard_the_target_is():
    assert ENGLISH[("Combat", "GoodTarget")] == "Fair Target!" and ENGLISH[("Combat", "PoorTarget")] == "Poor Target!"
    assert TURKISH[("Combat", "GreatTarget")] == "Harika Hedef!"
    assert TURKISH[("Combat", "GoodTarget")] == "Normal Hedef!"
    assert TURKISH[("Combat", "PoorTarget")] == "Zor Hedef!"


@pytest.mark.parametrize("doubled", ["Er Asker", "Top Topçu", "Topçu Topu", "Harbiyeli Asker", "Bazukacı Asker",
                                     "Roketatar Asker", "Zeplin Hava Gemi"])
def test_no_unit_name_says_the_same_thing_twice(doubled):
    """"er", "harbiyeli", "bazukacı" are soldiers, "top" the gun of the "topçu" (artillery), a zeppelin is an
    airship: "Er Asker", "Top Topçusu", "Bazukacı Asker", "Zeplin Hava Gemisi" say it twice."""
    assert not [t for t in TURKISH.values() if doubled in t]


def test_the_basic_units_have_their_names():
    assert TURKISH[("Items", "infantry02_menuName")] == "Piyadeler"  # Grunt Soldiers
    grunts = turkish_where_english(r"\bGrunt Soldiers\b")
    assert len(grunts) > 20 and all("Piyade" in t for t in grunts.values())
    cannons = turkish_where_english(r"\bCannon Artillery\b")
    assert len(cannons) > 8 and all("Top Bataryası" in t or "Top Batarya" in t or "NLOS Topu" in t
                                    for t in cannons.values())


def test_limited_edition_is_never_ss():
    """LE (Limited Edition) was "SS", which a war game must not say; it is "Sınırlı Seri"."""
    assert not [t for t in TURKISH.values() if re.search(r"\bS\.?S\.?\b", t)]
    le = turkish_where_english(r"\bLE\b|L\.E\.")
    assert len(le) > 15 and all("Sınırlı Seri" in t or "sınırlı seri" in t for t in le.values())


def test_black_ops_is_secret_operations_and_land_ops_stays_land_operations():
    """"Kara harekât" is a land operation: right for Land Ops, wrong for Black Ops."""
    black = turkish_where_english(r"\bBlack Ops\b")
    assert len(black) >= 8 and all("Gizli" in t and "Kara Harekât" not in t for t in black.values())
    land = turkish_where_english(r"\bLand Ops\b")
    assert land and all("Kara Harekât" in t for t in land.values())


def test_turret_takes_its_suffix_by_vowel_harmony():
    """taret -> tareti (front vowel), not "Taretı"."""
    assert not [t for t in TURKISH.values() if "Taretı" in t]
    assert TURKISH[("Items", "LD_RAT_Infantry_menuName")] == "Hızlı Taarruz Tareti"


def test_two_kinds_of_unit_do_not_share_a_name():
    """Buzzard Autogyro was "Akbaba" like the Vulture Copter, the Coyote Artillery "Çakal" like The Jackal."""
    names = {(ENGLISH[key], TURKISH[key]) for key in ENGLISH
             if key[1].endswith("_menuName") and key in TURKISH and TURKISH[key] != ENGLISH[key]}
    vultures = [(e, t) for e, t in names if "Akbaba" in t]
    jackals = [(e, t) for e, t in names if "Çakal" in t]
    assert vultures and all("Vulture" in e for e, t in vultures)
    assert jackals and all("Jackal" in e for e, t in jackals)
    assert TURKISH[("Items", "Buzzard_Autogyro_menuName")] == "Şahin Otojirosu"
    assert TURKISH[("Items", "Spec_Ops_Coyote_Artillery_menuName")] == "Özel Harekât Kır Kurdu Topçusu"

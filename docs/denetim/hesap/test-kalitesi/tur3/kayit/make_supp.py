"""Two mutants the round-2 JSON cannot rebuild as they are: 153 (the line was rewritten since) and 202 (the JSON
records original == mutant; mutmut's own operators on the old source, cb00c06, give the XXsocialLevelGoodXX variant)."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
line = ("return [enrich_save(save, record) for record in get_all_sessions() for save in "
        "[decode_save(want_bytes(record.data))] if save is not None and 'user_object' in save and validate_save(save)]")
a = {"153b": {"line": 225, "original": line, "audit": "survived", "now": "killed",
              "mutant": line.replace("save is not None and", "save is not None or")},
     "153c": {"line": 225, "original": line, "audit": "survived", "now": "killed",
              "mutant": line.replace("'user_object' in save and", "'user_object' in save or")}}
b = {"202b": {"line": 293, "original": 'isinstance(player.get("socialLevelGood", {}), int) and', "audit": "survived",
              "now": "killed",
              "mutant": 'isinstance(player.get("XXsocialLevelGoodXX", {}), int) and'}}
json.dump(a, open(os.path.join(HERE, "supp_get_saves.json"), "w"), indent=1)
json.dump(b, open(os.path.join(HERE, "supp_validate.json"), "w"), indent=1)

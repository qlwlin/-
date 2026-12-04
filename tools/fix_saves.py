"""把已有存档从实体格里挪到最近的空地。碰撞网格更新后跑一次即可。"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import game

con = sqlite3.connect(Path("data/apple-town.sqlite3"))
con.row_factory = sqlite3.Row
changed = 0
for row in list(con.execute("SELECT user_id, progress FROM saves")):
    p = json.loads(row["progress"])
    before = list(p.get("position") or [])
    game.settle(p)
    if list(p.get("position") or []) == before:
        continue
    con.execute("UPDATE saves SET progress=? WHERE user_id=?",
                (json.dumps(p, ensure_ascii=False), row["user_id"]))
    changed += 1
    print("moved user", row["user_id"], before, "->", p["position"])
con.commit()
print("updated", changed, "saves")

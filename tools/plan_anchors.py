"""为 3D 重构校验并吸附全部故事场景的交互锚点。

读取 web/world/*.json 的高度网格，把候选坐标吸附到最近可行走格，
输出生成 game.py SCENES 所需的坐标。
"""
import json
import math
from pathlib import Path

WORLD = Path(__file__).resolve().parent.parent / "web" / "world"


def load(name):
    return json.loads((WORLD / f"{name}.json").read_text(encoding="utf-8"))


class Grid:
    def __init__(self, level):
        self.origin = level["origin"]
        self.step = level["step"]
        self.columns = level["columns"]
        self.rows = level["rows"]
        self.height = level["height"]
        self.blocked = -32768

    def cell(self, x, y):
        col = int((x - self.origin[0]) / self.step)
        row = int((y - self.origin[1]) / self.step)
        if 0 <= col < self.columns and 0 <= row < self.rows:
            return col, row
        return None

    def at(self, x, y):
        cell = self.cell(x, y)
        return self.height[cell[1] * self.columns + cell[0]] if cell else None

    def walkable(self, x, y):
        value = self.at(x, y)
        return value is not None and value != self.blocked

    def snap(self, x, y, max_radius=6.0):
        if self.walkable(x, y):
            return [round(x, 2), round(y, 2)], 0.0
        best = None
        steps = int(max_radius / (self.step / 2))
        cx, cy = x, y
        for dr in range(-steps, steps + 1):
            for dc in range(-steps, steps + 1):
                gx = x + dc * self.step / 2
                gy = y + dr * self.step / 2
                if self.walkable(gx, gy):
                    d = math.hypot(gx - cx, gy - cy)
                    if best is None or d < best[1]:
                        best = ([round(gx, 2), round(gy, 2)], d)
        return best if best else (None, None)


TOWN = load("town")
MAPS = {name: load(name) for name in ("flower", "bakery", "workshop", "library", "community")}

# 候选锚点： (场景, 键, 标签, [x, y], 地图, 层级)
CANDIDATES = [
    # ---- town · 树屋区 ----
    ("treehouse", "save", "挂画 · 存档", [35.6, 39.4], "town", 0),
    ("treehouse", "fire", "壁炉 · 平台", [36.5, 38.9], "town", 0),
    ("treehouse", "bag", "礼物袋", [34.9, 38.8], "town", 0),
    ("treehouse", "cocoa", "热可可", [35.2, 38.3], "town", 0),
    ("treehouse", "sewbox", "针线盒", [36.3, 38.4], "town", 0),
    ("treehouse", "wall_decor", "装饰墙面", [35.0, 38.1], "town", 0),
    ("treehouse", "window", "看看镇子", [34.6, 39.7], "town", 0),
    # ---- town · 公园小路 ----
    ("path", "glasses", "旧墨镜", [29.6, 34.6], "town", 0),
    # ---- town · 公园 ----
    ("park", "park_bench", "长椅", [18.4, 31.6], "town", 0),
    ("park", "picnic", "野餐桌 · 装饰", [21.0, 29.4], "town", 0),
    ("park", "garden", "花圃 · 浇水", [16.8, 33.8], "town", 0),
    ("park", "puddle", "结冰水洼", [22.6, 32.8], "town", 0),
    ("park", "birds", "喂小鸟", [19.8, 28.4], "town", 0),
    ("park", "kids", "三个孩子", [20.4, 30.8], "town", 0),
    # ---- town · 广场 ----
    ("square", "carousel", "旋转木马", [-4.4, 2.2], "town", 0),
    ("square", "well", "许愿井", [2.9, -0.8], "town", 0),
    ("square", "notice", "公告板", [-6.4, -2.6], "town", 0),
    ("square", "tree", "圣诞树", [-2.4, 4.8], "town", 0),
    ("square", "square_decor", "装饰花坛", [4.8, 3.2], "town", 0),
    ("square", "nora_bench", "长椅", [1.6, 4.2], "town", 0),
    ("square", "kids", "三个孩子", [-5.6, 0.6], "town", 0),
    # ---- town · 街巷 ----
    ("lanes", "milk", "牛奶箱", [7.8, -8.4], "town", 0),
    ("lanes", "bike", "旧自行车", [11.6, -10.8], "town", 0),
    ("lanes", "apron", "晾着的围裙", [-6.8, -7.6], "town", 0),
    # ---- town · 商店门（各室外场景共享）----
    ("_doors", "flower", "花店门", [-30.16, -20.52], "town", 0),
    ("_doors", "bakery", "面包房门", [20.72, -15.72], "town", 0),
    ("_doors", "workshop", "手作坊门", [-5.2, -10.44], "town", 0),
    ("_doors", "library", "图书馆门", [20.72, 15.48], "town", 0),
    ("_doors", "community", "社区中心门", [-8.08, 2.04], "town", 0),
    ("_doors", "chimney", "后院烟囱", [-33.2, -16.4], "town", 0),
    # ---- flower · 一楼花店 ----
    ("flower", "wrapping", "包装桌 · 贺卡", [-2.62, 0.16], "flower", 0),
    ("flower", "buttons", "柜台抽屉 · 纽扣", [3.1, -2.24], "flower", 0),
    ("flower", "flowerpots", "拿一盆花", [0.65, 5.7], "flower", 0),
    ("flower", "water", "花架 · 浇水", [-1.75, -2.2], "flower", 0),
    ("flower", "bell", "门铃", [3.95, -3.75], "flower", 0),
    ("flower", "price", "价目板", [4.3, -3.6], "flower", 0),
    ("flower", "finn", "芬恩", [2.15, 2.55], "flower", 0),
    ("flower", "rose", "萝丝", [1.7, -1.2], "flower", 0),
    ("flower", "coin_drawer", "找一枚硬币", [3.62, -1.1], "flower", 0),
    # ---- flower · 二楼住家 ----
    ("home", "diary", "诺拉的练习本", [-1.6, 0.6], "flower", 1),
    ("home", "bedside_day", "床头柜", [2.6, -1.2], "flower", 1),
    ("home", "wardrobe", "衣柜 · 换装", [3.6, 1.4], "flower", 1),
    ("home", "home_plant", "窗台花盆 · 浇水", [-3.4, 1.6], "flower", 1),
    ("home", "photos", "走廊相框", [-0.8, 3.0], "flower", 1),
    ("home", "handrail", "楼梯扶手", [3.9, 2.2], "flower", 1),
    # ---- bakery ----
    ("bakery", "dough", "分面团", [-2.1, 1.2], "bakery", 0),
    ("bakery", "flatten", "压扁面团", [-1.0, 1.2], "bakery", 0),
    ("bakery", "tray", "烤盘", [0.15, 1.2], "bakery", 0),
    ("bakery", "oven", "烤炉", [-4.0, 2.2], "bakery", 0),
    ("bakery", "cardboard", "纸箱堆", [3.7, 1.7], "bakery", 0),
    ("bakery", "cotton", "棉花袋", [2.4, 3.4], "bakery", 0),
    ("bakery", "flour", "面粉袋", [-4.6, 2.2], "bakery", 0),
    ("bakery", "jam", "果酱罐", [-0.9, 3.9], "bakery", 0),
    ("bakery", "hank", "汉克", [3.0, -1.9], "bakery", 0),
    ("bakery", "coin_counter", "找一枚硬币", [4.35, -2.4], "bakery", 0),
    # ---- workshop ----
    ("workshop", "sew", "缝纫工作台", [0.0, -0.9], "workshop", 0),
    ("workshop", "socks", "袜子篮", [-3.5, -2.2], "workshop", 0),
    ("workshop", "pliers", "钳子盒", [3.1, 1.7], "workshop", 0),
    ("workshop", "spools", "线轴架", [-3.2, 3.9], "workshop", 0),
    ("workshop", "scraps", "碎布筐 · 彩旗", [3.3, 0.1], "workshop", 0),
    ("workshop", "samples", "样板墙", [0.0, 3.1], "workshop", 0),
    ("workshop", "gwen", "格温", [0.6, -2.1], "workshop", 0),
    # ---- library ----
    ("library", "thread", "还书车 · 借线", [2.3, -2.4], "library", 0),
    ("library", "paint", "颜料抽屉", [4.8, -2.4], "library", 0),
    ("library", "book", "手工旧杂志", [-3.25, -1.6], "library", 0),
    ("library", "old_sign", "旧站牌", [-5.3, 3.2], "library", 0),
    ("library", "reading", "阅览桌", [-3.25, -1.2], "library", 0),
    ("library", "window_seat", "窗边座位", [-3.25, -3.5], "library", 0),
    ("library", "ada", "艾达", [3.1, -1.5], "library", 0),
    # ---- community ----
    ("community", "backdrop", "背景架", [0.0, 2.9], "community", 0),
    ("community", "curtain", "台口挂布帘", [-3.0, 2.6], "community", 0),
    ("community", "install_lights", "挂灯串", [6.2, 2.4], "community", 0),
    ("community", "lightbox", "旧灯串木箱", [6.6, -1.8], "community", 0),
    ("community", "puppet_stage", "舞台 · 摆木偶", [1.6, 3.0], "community", 0),
    ("community", "cookie_table", "点心桌", [4.4, 1.2], "community", 0),
    ("community", "audience", "观众席长椅", [-3.0, -0.2], "community", 0),
    ("community", "store", "储藏室门", [7.4, 3.4], "community", 0),
    ("community", "poster", "活动海报", [-7.2, -4.6], "community", 0),
    # ---- night_flower ----
    ("night_flower", "hide_counter", "躲到柜台后", [1.7, -1.05], "flower", 0),
    ("night_flower", "hide_cloth", "躲到布卷后", [2.15, 2.7], "flower", 0),
    ("night_flower", "glass", "玻璃杯", [3.4, -2.4], "flower", 0),
    ("night_flower", "creak", "响地板", [-0.4, -0.6], "flower", 0),
    # ---- night_hall（花店二楼）----
    ("night_hall", "hide_curtain", "躲在窗帘后", [3.4, 2.4], "flower", 1),
    ("night_hall", "hall_glass", "玻璃杯", [0.6, 1.4], "flower", 1),
    ("night_hall", "hall_creak", "响地板", [1.8, 0.8], "flower", 1),
    # ---- night_bedroom（花店二楼）----
    ("night_bedroom", "bed", "诺拉睡着了", [-1.2, 0.8], "flower", 1),
    ("night_bedroom", "bedside", "床头柜 · 放卡", [0.6, 0.6], "flower", 1),
    ("night_bedroom", "hide_wardrobe", "躲入衣柜", [3.4, 1.0], "flower", 1),
    ("night_bedroom", "hide_table", "躲到桌下", [-3.0, 0.4], "flower", 1),
    ("night_bedroom", "bed_glass", "玻璃杯", [-1.4, -1.8], "flower", 1),
    ("night_bedroom", "bed_creak", "响地板", [-0.2, -1.4], "flower", 1),
]

TOWN_GRID = Grid(TOWN["levels"][0])


def snap_position(anchor):
    if anchor[4] == "town":
        return TOWN_GRID.snap(anchor[3][0], anchor[3][1])
    data = MAPS[anchor[4]]
    level = anchor[5]
    if level >= len(data["levels"]):
        return None, None
    return Grid(data["levels"][level]).snap(anchor[3][0], anchor[3][1])


print("# 吸附结果（场景, 键, 吸附后坐标, 偏移）")
by_scene = {}
for anchor in CANDIDATES:
    position, moved = snap_position(anchor)
    if position is None:
        print(f"FAIL {anchor[0]}.{anchor[1]} 无可行走格：{anchor[3]}")
        continue
    by_scene.setdefault(anchor[0], []).append((anchor[1], position, moved))
    flag = "" if moved == 0 else f"  (moved {moved:.2f}m)"
    print(f'("{anchor[0]}", "{anchor[1]}", {position}),{flag}')

# 出生点与门
print()
print("# 出生点校验")
SPAWNS = {
    "treehouse": ([36.08, 39.96], "town", 0), "path": ([31.0, 36.4], "town", 0),
    "park": ([19.0, 31.0], "town", 0), "square": ([0.0, 0.8], "town", 0),
    "lanes": ([4.0, -9.0], "town", 0),
    "flower": ([3.53, -3.35], "flower", 0), "home": ([4.5, 2.58], "flower", 1),
    "bakery": ([3.63, -3.75], "bakery", 0), "workshop": ([1.57, -2.74], "workshop", 0),
    "library": ([4.67, -3.7], "library", 0), "community": ([0.02, -5.2], "community", 0),
    "night_flower": ([0.6, 5.9], "flower", 0), "night_hall": ([4.5, 2.58], "flower", 1),
    "night_bedroom": ([-2.4, -1.6], "flower", 1),
}
for scene, (position, map_name, level) in SPAWNS.items():
    grid = TOWN_GRID if map_name == "town" else Grid(MAPS[map_name]["levels"][level])
    ok = grid.walkable(position[0], position[1])
    snapped, moved = grid.snap(position[0], position[1]) if not ok else (position, 0)
    print(f'{scene}: {"OK" if ok else "SNAP"} {snapped}{"" if ok else f" (moved {moved:.2f})"}')

# 室内各网格范围（供 game.py 边界校验）
print()
print("# 网格范围")
for name, data in [("town", TOWN)] + list(MAPS.items()):
    for index, level in enumerate(data["levels"]):
        x0, y0 = level["origin"]
        x1 = x0 + (level["columns"] - 1) * level["step"]
        y1 = y0 + (level["rows"] - 1) * level["step"]
        print(f"{name} L{index}: x {x0:.2f}..{x1:.2f}, y {y0:.2f}..{y1:.2f}")
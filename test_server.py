"""规则与账户接口回归。临时数据库、模型和时钟均隔离于真实存档。"""
import http.cookiejar
import json
import math
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import build_opener, HTTPCookieProcessor, Request
from urllib.error import HTTPError
from unittest.mock import patch
import game
import server


class RuleFlow(unittest.TestCase):
    def setUp(self):
        self.p = game.new_game()
        self.now = 1000.0

    def do(self, action, **data):
        self.now += 1.0
        game.act(self.p, dict(action=action, **data), now=self.now)

    def test_deer_patrol_ride_and_release(self):
        trail = game.DEER_TRAIL
        for a, b in zip(trail, trail[1:] + trail[:1]):
            self.assertTrue(game.slope_path(a, b))
        self.p.update(alias="冬青", position=[47, 30], deer_start=self.now, deer_stop=self.now)
        self.do("pet_deer")
        self.do("mount")
        self.assertTrue(self.p["riding"])
        self.assertGreater(game.SLOPE["speed"], game.SPEED_RUN)
        self.do("move", position=[50, 30])
        self.assertEqual(game.deer_state(self.p, self.now)["position"], [50, 30])
        with self.assertRaises(game.RuleError):
            self.do("enter", target="library")
        self.do("dismount")
        self.assertFalse(self.p["riding"])
        self.assertGreater(math.dist(self.p["position"], [50, 30]), 1)
        self.assertNotEqual(game.deer_state(self.p, self.now + 6)["position"], [50, 30])

    def test_ride_with_quest_cargo(self):
        for item in ("cloth", "lights", "cardboard"):
            with self.subTest(item=item):
                self.p = game.new_game("旅人")
                self.p.update(position=[50.27, 29.86], glasses=True, carrying=item,
                              deer_start=self.now-1.15, deer_stop=self.now)
                self.do("mount")
                self.assertTrue(self.p["riding"])
                self.assertEqual(self.p["carrying"], item)
                self.do("move", position=[51, 30])
                self.do("dismount")
                self.assertFalse(self.p["riding"])
                self.assertEqual(self.p["carrying"], item)
                self.assertFalse(self.p.get("dropped"))
                self.do("drop")
                self.assertEqual(self.p["dropped"]["item"], item)

    def test_deer_boundaries(self):
        self.p.update(alias="冬青", glasses=True)
        with self.assertRaises(game.RuleError):
            self.do("mount")
        for scene, point in (("town", [0, 0]), ("library", [48, 30])):
            self.p.update(scene=scene, position=point, deer_trail=[point])
            with self.assertRaises(game.RuleError):
                self.do("mount")
        self.p.update(scene="town", position=[48, 30], riding=True)
        with self.assertRaises(game.RuleError):
            self.do("move", position=[41, 30])

    def test_deer_stops_for_player_and_resumes(self):
        self.p.update(alias="冬青", position=[47, 30], deer_start=self.now)
        self.do("move", position=[47.5, 30])
        stopped = game.deer_state(self.p, self.now)
        self.assertTrue(stopped["stopped"])
        self.assertEqual(stopped, game.deer_state(self.p, self.now + 5))
        self.do("move", position=[44, 30])
        self.assertFalse(game.deer_state(self.p, self.now)["stopped"])
        self.assertNotEqual(stopped["position"], game.deer_state(self.p, self.now + 1)["position"])

    def test_street_props_and_park_exit(self):
        for point in [(-8.4, -4.6), (9.4, -10.5), (31.08, 42.7), (33.88, 38.2)]:
            with self.subTest(point=point):
                self.assertIsNone(game.elevation("town", 0, *point))
        self.assertIsNotNone(game.elevation("town", 0, *game.TOWN_START))
        self.p.update(scene="town", position=[36.08, 39.96])
        game.settle(self.p)
        self.assertLess(math.dist(self.p["position"], game.TOWN_START), 2)
        self.assertIsNotNone(game.elevation("town", 0, *self.p["position"]))

    def test_bakery_plaza_solids_and_save_recovery(self):
        for point in ([28.98, 1.58], [25.6, -4.3], [-27, 4.2]):
            with self.subTest(point=point):
                self.assertIsNone(game.elevation("town", 0, *point))
                self.p.update(scene="town", position=point[:], foot=-1.11)
                game.settle(self.p)
                self.assertNotEqual(self.p["position"], point)
                self.assertIsNotNone(self.p["foot"])
                self.assertEqual(self.p["foot"], game.elevation("town", 0, *self.p["position"]))
        self.assertAlmostEqual(game.elevation("town", 0, 28.9, 4), -.14, places=2)
        self.assertAlmostEqual(game.elevation("town", 0, 26, -15), .06, places=2)

    def test_ring_road_stairs_round_trip(self):
        for x in (37.8, 39.57, 40.2):
            with self.subTest(x=x):
                self.p.update(alias="旅人", glasses=True, position=[x, 3.0],
                              foot=game.elevation("town", 0, x, 3.0))
                route = [round(3.0 - i * .24, 2) for i in range(123)]
                for y in route:
                    self.do("move", position=[x, y])
                self.assertGreater(self.p["foot"], 8.5)
                for y in reversed(route):
                    self.do("move", position=[x, y])
                self.assertLess(self.p["foot"], .8)

    def test_flower_stairs_round_trip(self):
        self.p.update(alias="旅人", glasses=True)
        self.hit("flower")
        floor = [3.53, -3.35]
        self.assertEqual(self.p["position"], floor)
        route = [[4.67, -3.35], [4.67, -2.7], [4.67, -2.1], [4.67, -1.5], [4.67, -.9]]
        route += [[4.67, y] for y in (-.7, -.45, -.2, .05, .3, .55, .8, 1.05, 1.3, 1.55, 1.8, 2.1)]
        route += [[x, 2.1] for x in (4.46, 4.15, 3.87, 3.62, 3.37, 3.12, 2.87, 2.62, 2.37, 2.12, 1.87, 1.65)]
        for pos in route:
            self.do("move", position=pos)
        self.assertGreater(self.p["foot"], 3.5)
        self.do("interact", target="stairs")
        self.assertEqual(self.p["scene"], "home")
        self.do("move", position=[.8, 2.1])
        self.assertAlmostEqual(self.p["foot"], 3.56, places=2)
        self.assertIsNone(game.elevation("flower", 1, 2.4, 2.1))
        self.do("interact", target="stairs")
        for pos in reversed(route):
            self.do("move", position=pos)
        self.assertEqual((self.p["scene"], self.p["foot"]), ("flower", 0))

    def test_flower_landing_with_cloth(self):
        self.p.update(alias="旅人", scene="flower", position=[1.2, 2.1], carrying="cloth")
        with self.assertRaises(game.RuleError):
            self.do("interact", target="stairs")
        self.p["position"] = [2.4, 2.1]
        self.do("interact", target="stairs")
        self.assertEqual((self.p["scene"], self.p["carrying"]), ("home", "cloth"))
        self.do("move", position=[.8, 2.1])
        self.do("interact", target="stairs")
        self.assertEqual((self.p["scene"], self.p["carrying"]), ("flower", "cloth"))

    def hit(self, key, **data):
        obj = next(o for o in game.objects(self.p) if o["id"] == key)
        scene = game.SCENES[self.p["scene"]]
        self.p["position"] = [obj["x"], obj["y"]]
        self.p["foot"] = game.elevation(scene["map"], scene["level"], obj["x"], obj["y"])
        self.do("interact", target=key, **data)

    def test_exits_return_to_their_own_outdoor_door(self):
        for entrance in game.SCENES["town"]["objects"]:
            if entrance["kind"] != "door":
                continue
            with self.subTest(door=entrance["id"]):
                self.p = game.new_game("旅人")
                self.p.update(glasses=True, phase="night" if entrance["id"] == "chimney" else "morning")
                self.hit(entrance["id"])
                self.assertEqual(self.p["scene"], entrance["dest"])
                exit_door = next(o for o in game.objects(self.p) if o.get("dest") == "town")
                self.hit(exit_door["id"])
                self.assertEqual(self.p["scene"], "town")
                self.assertTrue(game.nearby(self.p, entrance))
                self.assertEqual(self.p["position"], exit_door["spawn"])
                x, y = self.p["position"]
                height = game.elevation_exact("town", 0, x, y)
                self.assertIsNotNone(height)
                self.assertTrue(any(game.walkable("town", 0, x+dx, y+dy, height) is not None
                                    for dx, dy in ((.48, 0), (-.48, 0), (0, .48), (0, -.48))))
                self.do("interact", target=entrance["id"])
                self.assertEqual(self.p["scene"], entrance["dest"])

    def visit(self, scene):
        if self.p["scene"] == scene:
            return
        if self.p["scene"] != "town":
            self.hit("out")
        self.hit(scene)

    def preparation(self, order):
        for module in order:
            if module == "puppets":
                self.visit("workshop"); self.hit("socks")
                self.visit("library"); self.hit("thread")
                self.visit("bakery"); self.hit("cotton")
                self.visit("flower"); self.hit("buttons")
                self.visit("workshop")
                for _ in range(7):
                    self.hit("sew")
                self.assertEqual(self.p["puppet_count"], 3)
                self.visit("community"); self.hit("puppet_stage")
            elif module == "backdrop":
                self.visit("flower"); self.hit("stairs")
                self.assertEqual(self.p["scene"], "home")
                self.hit("diary"); self.hit("stairs")
                self.visit("library"); self.hit("paint")
                self.visit("bakery"); self.hit("cardboard")
                with self.assertRaises(game.RuleError):  # 抱着纸箱不能上楼。
                    self.visit("flower"); self.hit("stairs")
                self.visit("community"); self.hit("backdrop")
            elif module == "curtain":
                self.visit("flower"); self.hit("rose")
                self.visit("community"); self.hit("curtain")
            elif module == "lights":
                self.visit("community"); self.hit("lightbox")
                self.visit("workshop"); self.hit("pliers"); self.hit("pliers")
                self.visit("community"); self.hit("install_lights")
            elif module == "cookies":
                self.visit("bakery")
                with self.assertRaises(game.RuleError):
                    self.hit("tray")
                for key in ("dough", "flatten", "tray", "oven"):
                    self.hit(key)
                self.now += 4
                self.hit("oven")
                self.visit("community"); self.hit("cookie_table")
            self.assertTrue(self.p["prepared"][module])
            self.assertLessEqual(len(self.p["inventory"]), 6)

    def test_full_story_two_preparation_orders(self):
        for order in (["puppets", "backdrop", "curtain", "lights", "cookies"],
                      ["lights", "cookies", "curtain", "backdrop", "puppets"]):
            with self.subTest(order=order):
                self.setUp()
                self.do("alias", text="艾拉")
                self.hit("glasses")
                self.do("glasses")
                self.hit("kids")
                self.hit("nora")
                self.assertTrue(self.p["met_nora"])
                self.preparation(order)
                self.assertEqual(self.p["phase"], "dusk")
                self.visit("flower")
                self.hit("wrapping", choice="星星")
                self.hit("wrapping")
                self.hit("wrapping")
                self.assertEqual(self.p["phase"], "night")
                self.assertIn("card", self.p["inventory"])
                self.hit("out")
                self.hit("chimney")
                self.assertEqual(self.p["scene"], "night_flower")
                self.hit("stairs")
                self.assertEqual(self.p["scene"], "night_home")
                self.hit("bedside")
                self.do("hold_card")
                self.now += 3
                with self.assertRaises(game.RuleError):  # 中途发出响动要重来。
                    self.hit("bed_glass")
                    self.do("hold_card")
                self.p["position"] = [2.60, 0.30]
                self.do("hold_card", start=True)
                self.now += 3
                self.do("hold_card")
                self.assertTrue(self.p["card_placed"])
                self.hit("stairs")
                self.hit("chimney_out")
                self.assertEqual(self.p["phase"], "christmas")
                self.assertFalse(self.p["ending"])
                self.now += 40
                self.do("tick")
                self.assertTrue(self.p["ending"])
                self.do("restart")
                self.assertFalse(self.p["met_nora"])
                self.assertEqual(self.p["alias"], "艾拉")

    def test_tutorial_blocking_and_six_slots(self):
        self.do("alias", text="艾拉")
        self.hit("glasses")
        self.do("glasses")
        self.do("move", position=[20.5, 24.9], sprint=False)
        self.assertEqual(self.p["position"], [20.5, 24.9])
        with self.assertRaises(game.RuleError):  # 目标格被挡（树）。
            self.do("move", position=[22.88, 5.16])
        with self.assertRaises(game.RuleError):  # 一步跨太远。
            self.do("move", position=[30.0, 33.0])
        self.p["glasses"] = False
        self.do("move", position=[20.9, 25.0])  # 小路上自由走动。
        with self.assertRaises(game.RuleError):  # 出了小路会被孩子围住。
            self.do("move", position=[12.0, 12.0])
        self.do("glasses")
        for item in ("socks", "thread", "cotton", "buttons", "paint"):
            game.put(self.p, item)
        with self.assertRaises(game.RuleError):
            game.put(self.p, "coin")

    def test_card_noise_and_detection_preserve_progress(self):
        self.p.update(alias="艾拉", scene="night_home", phase="night",
                      position=[2.60, 0.30], night_entered_at=self.now)
        game.put(self.p, "card")
        self.do("hold_card")
        self.hit("bed_glass")
        self.assertIsNone(self.p["hold_at"])
        self.p["position"] = [2.60, 0.30]
        self.do("hold_card", start=True)
        self.now += 10
        self.do("hold_card", start=True)  # 松开后重新按，不能沿用上次计时。
        with self.assertRaises(game.RuleError):
            self.do("hold_card")
        self.do("hold_card")
        self.assertTrue(self.p["card_placed"])
        self.p.update(scene="night_flower", position=[3.0, 1.6], night_entered_at=self.now - 4, hiding=None)
        self.do("tick")
        self.assertEqual(self.p["detected"], 1)
        self.assertTrue(self.p["card_placed"])
        self.assertEqual(self.p["position"], [-6.64, 5.36])
        self.p.update(hiding="hide_counter", position=[3.0, 1.6], night_entered_at=self.now)
        self.do("tick")
        self.assertEqual(self.p["detected"], 1)
        self.p.update(position=[3.5, -1.5], hiding=None, night_entered_at=self.now - 4)
        self.do("tick")  # 柜台挡住视线。
        self.assertEqual(self.p["detected"], 1)
        self.assertTrue(game.occluded([1.05, 1.6], [3.5, -1.5], game.OBSTACLES["night_flower"]))

    def test_nora_fallback_and_no_backstage_context(self):
        self.p.update(alias="艾拉", scene="town", position=[8.0, -6.0])
        game.chat(self.p, "在写什么")
        with patch("game.fallback", wraps=game.fallback):
            def broken(*args):
                raise OSError("disconnected")
            game.chat(self.p, "舞台", broken)
            self.assertEqual(self.p["message"], "那个舞台是空的。我觉得空着有点可惜。")
        prompts = []
        seen = []
        def model(prompt, history, text):
            prompts.append(prompt)
            seen.append((list(history), text))
            return "因为纸板能画成山。然后木偶就能走过去。"
        game.chat(self.p, "你会演吗", model)
        self.assertEqual(len(prompts), 1)
        self.assertNotIn("prepared", prompts[0])
        self.assertIn("追问", prompts[0])
        self.assertEqual(self.p["message"], "因为纸板能画成山。然后木偶就能走过去。")
        self.assertEqual(self.p["nora_hold"], "square")
        game.chat(self.p, "然后木偶呢", model)
        self.assertEqual(seen[-1][1], "然后木偶呢")
        self.assertTrue(any(item["content"] == "你会演吗" for item in seen[-1][0]))
        self.assertEqual(game.nora_scene(self.p), "square")
        self.assertEqual(len(self.p["chat"]), 8)
        game.chat(self.p, "再见", model)
        self.assertIsNone(self.p.get("nora_hold"))
        away = game.new_game()
        away.update(alias="艾拉", scene="town", position=[8.0, -6.0])
        for line in ("在写什么", "舞台", "今天做什么"):
            game.chat(away, line)
        self.assertEqual(game.nora_scene(away), "park")
        self.assertIn("皮普", away["message"])

    def test_pickups_do_not_respawn_and_can_be_dropped(self):
        with self.assertRaises(game.RuleError):
            self.do("drop_item", item="socks")
        self.do("alias", text="艾拉")
        self.hit("glasses")
        self.assertEqual(self.p["inventory"].get("glasses"), 1)
        self.assertFalse(any(obj["id"] == "glasses" for obj in game.objects(self.p)))
        self.do("glasses")
        self.assertTrue(self.p["glasses"])
        self.do("drop_item", item="glasses")
        self.assertNotIn("glasses", self.p["inventory"])
        self.assertFalse(self.p["glasses"])
        ground = [obj for obj in game.objects(self.p) if obj["kind"] == "pickup"]
        self.assertEqual([(obj["item"], obj["amount"]) for obj in ground], [("glasses", 1)])
        self.hit(ground[0]["id"])
        self.assertEqual(self.p["inventory"].get("glasses"), 1)
        self.assertFalse(any(obj["kind"] == "pickup" for obj in game.objects(self.p)))
        self.do("glasses")
        self.visit("square") if False else None
        self.hit("well")
        self.assertEqual(self.p["inventory"].get("coin"), 1)
        self.assertFalse(any(obj["id"] == "well" for obj in game.objects(self.p)))
        self.do("glasses")
        flower_door = next(obj for obj in game.objects(self.p) if obj["id"] == "flower")
        self.p["position"] = [flower_door["x"], flower_door["y"]]
        with self.assertRaises(game.RuleError):  # 不戴墨镜会被围住，进不了门。
            self.do("interact", target="flower")
        self.do("glasses")
        self.hit("flower")
        self.assertEqual(self.p["scene"], "flower")
        self.hit("socks") if False else None
        self.hit("flowerpots")
        self.assertEqual(self.p["inventory"].get("flower"), 1)


class ApiRange(unittest.TestCase):
    def test_provider_endpoints_and_reply_shapes(self):
        url, kind = server.conversation_endpoint("https://api.deepseek.com/v1", "auto", "deepseek-chat")
        self.assertEqual((kind, url), ("openai", "https://api.deepseek.com/v1/chat/completions"))
        url, kind = server.conversation_endpoint("https://api.anthropic.com/v1", "auto", "claude")
        self.assertEqual((kind, url), ("anthropic", "https://api.anthropic.com/v1/messages"))
        url, kind = server.conversation_endpoint("https://generativelanguage.googleapis.com/v1beta", "gemini", "gemini-2.5-flash")
        self.assertEqual(kind, "gemini")
        self.assertIn("/models/gemini-2.5-flash:generateContent", url)
        url, kind = server.conversation_endpoint("http://127.0.0.1:11434", "ollama", "llama3.2")
        self.assertEqual((kind, url), ("ollama", "http://127.0.0.1:11434/api/chat"))
        url, kind = server.conversation_endpoint(
            "https://example.openai.azure.com/openai/deployments/gpt-4o/chat/completions?api-version=2024-10-21",
            "openai", "gpt-4o")
        self.assertEqual(url.count("chat/completions"), 1)
        self.assertIn("api-version=2024-10-21", url)
        with self.assertRaises(server.GameError):
            server.conversation_endpoint("http://example.com/v1", "openai", "x")
        self.assertEqual(server.message_text({"choices": [{"message": {"content": [{"type": "text", "text": "因为。"}]}}]}), "因为。")
        self.assertEqual(server.message_text({"content": [{"type": "text", "text": "然后。"}]}), "然后。")
        self.assertEqual(server.message_text({"candidates": [{"content": {"parts": [{"text": "可是。"}]}}]}), "可是。")
        self.assertEqual(server.message_text({"message": {"content": "大概。"}}), "大概。")
        long_line = "因为纸板能画成山。然后木偶从山上走下来。可是山有点歪。再画一笔画平。"
        self.assertEqual(game.nora_line(long_line).count("。"), 3)
        self.assertIsNone(game.nora_line("你应该去社区中心。"))

    def test_anchor_walkability(self):
        # 交互点可以落在实体上（柜台、井沿、长椅），但要能站在伸手可及的地方。
        for scene_id, scene in game.SCENES.items():
            for obj in scene["objects"]:
                height = game.elevation(scene["map"], scene["level"], obj["x"], obj["y"])
                if height is None and obj["kind"] != "door":
                    height = self.nearest_stand(scene, obj["x"], obj["y"], game.REACH)
                self.assertIsNotNone(height, f"{scene_id}.{obj['id']} 附近没有能站的位置")

    def test_settle_moves_saves_out_of_solid_cells(self):
        # 碰撞网格换过几次，落在实体格里的旧存档会被挪到最近空地，否则一进游戏就动不了。
        p = game.new_game("测试")
        p["scene"] = "town"
        p["position"] = [-1.67, -25.99]
        game.settle(p)
        self.assertIsNotNone(game.elevation("town", 0, *p["position"]))
        self.assertLess(math.dist(p["position"], [-1.67, -25.99]), 3.0)

    def test_doors_land_on_walkable_ground(self):
        p = game.new_game("测试")
        p["glasses"] = True
        p["inventory"]["glasses"] = 1
        for door in ("flower", "bakery", "workshop", "library", "community"):
            obj = next(o for o in game.SCENES["town"]["objects"] if o["id"] == door)
            p["scene"] = "town"
            p["position"] = [obj["x"], obj["y"]]
            p["foot"] = game.elevation("town", 0, obj["x"], obj["y"])
            game.act(p, {"action": "interact", "target": door}, now=1000.0)
            scene = game.SCENES[p["scene"]]
            self.assertEqual(p["scene"], door)
            self.assertIsNotNone(game.elevation(scene["map"], scene["level"], *p["position"]),
                                 f"{door} 进门后站在了实体格里")

    def nearest_stand(self, scene, x, y, radius):
        origin, step, columns, rows, heights = game.grid(scene["map"], scene["level"])
        reach = int(radius / step) + 1
        col = int(round((x - origin[0]) / step))
        row = int(round((y - origin[1]) / step))
        for dr in range(-reach, reach + 1):
            for dc in range(-reach, reach + 1):
                if (dc * step) ** 2 + (dr * step) ** 2 > radius ** 2:
                    continue
                nc, nr = col + dc, row + dr
                if not (0 <= nc < columns and 0 <= nr < rows):
                    continue
                value = heights[nr * columns + nc]
                if value != -32768:
                    return value / 100


class MockModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if self.headers.get("Authorization") != "Bearer test-secret-only":
            self.send_response(401); self.end_headers(); return
        body = json.dumps({"choices": [{"message": {"content": "因为纸板能画成山。然后木偶就能走过去。"}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AccountFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.old_db = server.DB
        server.DB = Path(cls.temp.name) / "game.sqlite3"
        server.initialize()
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.http.login_attempts = {}
        cls.mock = ThreadingHTTPServer(("127.0.0.1", 0), MockModel)
        for instance in (cls.http, cls.mock):
            threading.Thread(target=instance.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.http.server_port}"

    @classmethod
    def tearDownClass(cls):
        for instance in (cls.http, cls.mock):
            instance.shutdown(); instance.server_close()
        server.DB = cls.old_db
        cls.temp.cleanup()

    def stand_near(self, scene, x, y, start):
        origin, step, columns, rows, heights = game.grid(scene["map"], scene["level"])
        if game.elevation(scene["map"], scene["level"], x, y) is not None:
            return x, y
        reach = int(game.REACH / step) + 1
        col = int(round((x - origin[0]) / step))
        row = int(round((y - origin[1]) / step))
        best = None
        for dr in range(-reach, reach + 1):
            for dc in range(-reach, reach + 1):
                px, py = origin[0] + (col + dc) * step, origin[1] + (row + dr) * step
                anchor_dist = ((px - x) ** 2 + (py - y) ** 2) ** .5
                if anchor_dist > game.REACH:
                    continue
                nc, nr = col + dc, row + dr
                if not (0 <= nc < columns and 0 <= nr < rows):
                    continue
                if heights[nr * columns + nc] == -32768:
                    continue
                score = anchor_dist + ((px - start[0]) ** 2 + (py - start[1]) ** 2) ** .5 * .5
                if best is None or score < best[0]:
                    best = score, px, py
        self.assertIsNotNone(best, f"{x},{y} 附近没有能站的位置")
        return best[1], best[2]

    def request(self, client, path, data=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        req = Request(self.base + "/api/" + path, data=None if data is None else json.dumps(data).encode(), headers=headers)
        try:
            with client.open(req, timeout=35) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_move_patch_and_idle_tick(self):
        client = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request(client, "register", dict(username="LocalDelta", password="winter12345"))
        _, state = self.request(client, "mode", dict(mode="offline"))
        _, state = self.request(client, "action", dict(action="alias", revision=state["revision"], text="试跑"))
        rev = state["revision"]
        x, y = state["progress"]["position"]
        data = dict(action="move", delta=1, position=[x+.12, y], revision=rev)
        code, packet = self.request(client, "action", data)
        self.assertEqual(code, 200, packet)
        self.assertEqual(packet["base"], rev)
        self.assertEqual(packet["revision"], rev+1)
        self.assertTrue({"slots","settings","username"}.isdisjoint(packet))
        state["progress"].update(packet["progress"])
        for key in packet.get("removed", []):
            state["progress"].pop(key)
        _, full = self.request(client, "session")
        self.assertEqual(full["progress"], state["progress"])
        self.assertEqual(self.request(client, "action", data)[0], 409)
        _, idle = self.request(client, "action", dict(action="tick", delta=1, revision=rev+1))
        self.assertEqual(idle["revision"], rev+1)
        self.assertNotIn("progress", idle)
        self.assertLess(len(json.dumps(packet)), len(json.dumps(full)) / 5)
        sizes = len(json.dumps(full,ensure_ascii=False).encode()), len(json.dumps(packet,ensure_ascii=False,separators=(",",":")).encode())
        print("Full and delta bytes", sizes)

    def test_static_and_private_cache(self):
        import gzip
        client = build_opener()
        version = server.asset_versions()["/world/town.json"]
        url = self.base + "/world/town.json?v=" + version
        with client.open(Request(url, headers={"Accept-Encoding":"gzip"})) as resp:
            self.assertIn("immutable", resp.headers["Cache-Control"])
            self.assertEqual(gzip.decompress(resp.read()), (server.ROOT/"web/world/town.json").read_bytes())
        with client.open(self.base + "/api/session") as resp:
            self.assertEqual(resp.headers["Cache-Control"], "no-store")
        with client.open(self.base + "/world/reindeer.glb") as resp:
            self.assertEqual(resp.read()[:4], b"glTF")
        with client.open(Request(self.base + "/world/reindeer.glb", headers={"Accept-Encoding":"gzip"})) as resp:
            self.assertEqual(gzip.decompress(resp.read())[:4], b"glTF")

    def test_login_film_byte_ranges(self):
        film = server.ROOT / "web/game/login-night.mp4"
        size = film.stat().st_size
        client = build_opener()
        url = self.base + "/game/login-night.mp4"
        with film.open("rb") as source:
            for span, start, end in (("bytes=0-63", 0, 63), ("bytes=-32", size-32, size-1)):
                with client.open(Request(url, headers={"Range": span})) as res:
                    self.assertEqual(res.status, 206)
                    self.assertEqual(res.headers.get_content_type(), "video/mp4")
                    self.assertEqual(res.headers["Content-Range"], f"bytes {start}-{end}/{size}")
                    source.seek(start)
                    self.assertEqual(res.read(), source.read(end-start+1))
        with self.assertRaises(HTTPError) as caught:
            client.open(Request(url, headers={"Range": f"bytes={size}-"}))
        self.assertEqual(caught.exception.code, 416)
        caught.exception.close()

    def test_auth_config_three_slots_isolation_and_revisions(self):
        a = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        b = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        account = dict(username="WinterPlayer", password="winter12345")
        self.assertEqual(self.request(a, "action", dict(action="tick", revision=0))[0], 401)
        code, state = self.request(a, "register", account)
        self.assertEqual(code, 200)
        self.assertEqual(state["settings"]["mode"], "pending")
        self.assertEqual(self.request(b, "register", {**account, "username": "winterplayer"})[0], 409)
        self.assertEqual(self.request(b, "login", {**account, "password": "wrongwrong"})[0], 401)
        self.assertEqual(self.request(a, "mode", dict(mode="offline"), "https://evil.example")[0], 403)
        _, state = self.request(a, "mode", dict(mode="offline"))

        def action(kind, **data):
            nonlocal state
            code, state = self.request(a, "action", dict(action=kind, revision=state["revision"], **data))
            self.assertEqual(code, 200, state)

        action("alias", text="艾拉")
        # 从出生点逐步走到老橡树旁的三幅挂画；挂画挂在冰池塘沿上，站在旁边存取。
        with patch("game.time.time", side_effect=iter(range(10000, 20000))):
            for slot, x, y in ((1, 36.55, 38.35), (2, 36.10, 38.10), (3, 35.65, 37.85)):
                x, y = self.stand_near(game.SCENES["town"], x, y, state["progress"]["position"])
                while True:
                    pos = state["progress"]["position"]
                    dist = ((pos[0] - x) ** 2 + (pos[1] - y) ** 2) ** .5
                    if dist < 1:
                        break
                    scale = min(1, 1.2 / dist)
                    action("move", position=[pos[0] + (x - pos[0]) * scale, pos[1] + (y - pos[1]) * scale])
                action("save_slot", slot=slot)
            action("journal", text="三幅画都有存档了")
            action("load_slot", slot=3)
        self.assertEqual(len(state["slots"]), 3)
        self.assertEqual(state["progress"]["journal"], "")
        self.assertEqual(self.request(a, "action", dict(action="tick", revision=0))[0], 409)
        saved = state["progress"].copy()
        self.request(a, "logout", {})
        self.assertFalse(self.request(a, "session")[1]["authenticated"])
        server.initialize()
        _, state = self.request(a, "login", account)
        self.assertEqual(saved, state["progress"])
        self.request(b, "register", dict(username="AnotherPlayer", password="winter12345"))
        self.assertEqual(self.request(b, "session")[1]["slots"], [])
        self.assertEqual(self.request(b, "session")[1]["progress"]["alias"], "")
        model_base = f"http://127.0.0.1:{self.mock.server_port}/v1"
        code, _ = self.request(a, "config", dict(base_url=model_base, model="mock-model", key="wrong"))
        self.assertEqual(code, 502)
        code, state = self.request(a, "config", dict(base_url=model_base, model="mock-model", key="test-secret-only"))
        self.assertEqual(code, 200)
        self.assertEqual(state["settings"]["mode"], "local")
        self.assertNotIn("test-secret-only", json.dumps(state))
        with server.connect() as conn:
            encrypted = conn.execute("SELECT encrypted_key FROM settings WHERE mode='local'").fetchone()[0]
            self.assertNotIn("test-secret-only", encrypted)
            self.assertEqual(server.protect_key(encrypted, True), "test-secret-only")
            row = conn.execute("SELECT password_hash FROM users WHERE username='WinterPlayer'").fetchone()
            self.assertNotEqual(row[0], account["password"])
            fixture = state["progress"].copy()
            fixture.update(scene="town", position=list(game.NORA_SPOTS["square"]), met_nora=True)
            conn.execute("UPDATE saves SET progress=? WHERE user_id=(SELECT id FROM users WHERE username='WinterPlayer')",
                         (json.dumps(fixture),))
        _, state = self.request(a, "session")
        action("chat", text="你会演吗")
        self.assertEqual(state["progress"]["chat"][-1]["content"], "因为纸板能画成山。然后木偶就能走过去。")

    def test_legacy_migration_preserves_users_settings_and_backup(self):
        with server.connect() as conn:
            conn.execute("INSERT INTO users(username,salt,password_hash,created_at) VALUES('LegacyPlayer','00','00',1)")
            uid = conn.execute("SELECT id FROM users WHERE username='LegacyPlayer'").fetchone()[0]
            conn.execute("INSERT INTO settings(user_id,mode) VALUES(?,'offline')", (uid,))
            old = json.dumps(dict(location="attic", clues=["C1"], journal="旧故事"))
            conn.execute("INSERT INTO saves(user_id,progress,updated_at) VALUES(?,?,1)", (uid, old))
        server.initialize()
        with server.connect() as conn:
            self.assertEqual(conn.execute("SELECT progress FROM legacy_saves WHERE user_id=?", (uid,)).fetchone()[0], old)
            current = json.loads(conn.execute("SELECT progress FROM saves WHERE user_id=?", (uid,)).fetchone()[0])
            self.assertEqual(current["story"], "puppet")
            self.assertEqual(conn.execute("SELECT mode FROM settings WHERE user_id=?", (uid,)).fetchone()[0], "offline")


if __name__ == "__main__":
    unittest.main()

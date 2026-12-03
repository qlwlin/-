"""In-process story smoke test for the 3D rule engine (no HTTP)."""
import sys
import time
sys.path.insert(0, r"C:\Users\Justin\Desktop\苹果镇的圣诞夜")
import game


class Story:
    def __init__(self):
        self.p = game.new_game()
        self.now = 1000.0

    def do(self, action, **data):
        self.now += 1.0
        game.act(self.p, dict(action=action, **data), now=self.now)

    def hit(self, key, scene=None, **data):
        if scene:
            self.p["scene"] = scene
        obj = next(o for o in game.objects(self.p) if o["id"] == key)
        self.p["position"] = [obj["x"], obj["y"]]
        self.p["foot"] = game.elevation(game.SCENES[self.p["scene"]]["map"],
                                        game.SCENES[self.p["scene"]]["level"], obj["x"], obj["y"])
        self.do("interact", target=key, **data)

    def expect_fail(self, key, scene=None):
        try:
            self.hit(key, scene)
            raise AssertionError(f"{key} should have failed")
        except game.RuleError:
            pass

    def walk_to(self, x, y):
        height = game.walkable(game.SCENES[self.p["scene"]]["map"],
                               game.SCENES[self.p["scene"]]["level"], x, y)
        assert height is not None, f"walk target blocked ({x}, {y})"
        self.p["position"] = [x, y]
        self.p["foot"] = height


def main():
    story = Story()
    p = story.p
    # 化名 + 墨镜教程
    story.do("alias", text="艾拉")
    story.hit("glasses")
    story.do("glasses")
    story.hit("kids")
    assert p["glasses"]
    # 见诺拉
    story.hit("nora", scene="town")
    assert p["met_nora"]
    # 木偶线
    story.hit("socks", scene="workshop")
    story.hit("thread", scene="library")
    story.hit("cotton", scene="bakery")
    story.hit("buttons", scene="flower")
    for _ in range(7):
        story.hit("sew", scene="workshop")
    assert p["puppet_count"] == 3
    story.hit("puppet_stage", scene="community")
    assert p["prepared"]["puppets"]
    # 背景线
    story.hit("diary", scene="home")
    assert "舞台草图 · 诺拉的练习本" in p["clues"]
    story.hit("paint", scene="library")
    story.hit("cardboard", scene="bakery")
    story.expect_fail("upstairs", scene=None) if False else None
    story.hit("backdrop", scene="community")
    assert p["prepared"]["backdrop"]
    # 布帘线
    story.hit("rose", scene="flower")
    assert p["carrying"] == "cloth"
    story.hit("curtain", scene="community")
    assert p["prepared"]["curtain"]
    # 灯串线
    story.hit("lightbox", scene="community")
    story.hit("pliers", scene="workshop")
    story.hit("pliers", scene="workshop")
    story.hit("install_lights", scene="community")
    assert p["prepared"]["lights"]
    # 点心线
    story.hit("dough", scene="bakery")
    story.hit("flatten", scene="bakery")
    story.hit("tray", scene="bakery")
    story.hit("oven", scene="bakery")
    story.now += 5
    story.hit("oven", scene="bakery")
    assert "cookies" in p["inventory"]
    story.hit("cookie_table", scene="community")
    assert p["prepared"]["cookies"]
    assert p["phase"] == "dusk", p["phase"]
    # 贺卡
    story.hit("wrapping", scene="flower", choice="星星")
    story.hit("wrapping", scene="flower")
    story.hit("wrapping", scene="flower")
    assert p["phase"] == "night" and "card" in p["inventory"]
    # 夜潜
    story.hit("chimney", scene="town")
    assert p["scene"] == "night_flower"
    story.hit("stairs", scene="night_flower")
    assert p["scene"] == "night_home"
    story.hit("bedside", scene="night_home")
    story.do("hold_card")
    story.now += 3
    story.do("hold_card")
    assert p["card_placed"]
    story.hit("stairs", scene="night_home")
    story.hit("chimney_out", scene="night_flower")
    assert p["phase"] == "christmas" and p["scene"] == "community"
    story.now += 40
    story.do("tick")
    assert p["ending"]
    story.do("restart")
    assert not p["met_nora"] and p["alias"] == "艾拉"
    print("SMOKE OK — full story loop passes")


if __name__ == "__main__":
    main()
"""英伦圣诞极繁风场景生成框架 + 花店／玻璃花房样板。

本文件只准备代码，不会在导入时修改 Blender。
直接运行也仅打印计划；必须显式添加 --execute 才会创建新场景。

Blender 文本编辑器示例（确认后再执行）：
    通过命令行传入：-- --scene flower_shop --execute

命令行示例：
    blender --background --python christmas_scene_builder.py -- --scene flower_shop --execute
    blender --background --python christmas_scene_builder.py -- --scene flower_shop --execute --output flower_shop.blend

尚未实现：bakery、workshop、library、community_center 的详细建模函数。
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector


SEED = 20261225
RNG = random.Random(SEED)

# 五个场景共享的后续制作边界；尺寸单位为米。
SCENE_PLAN = {
    "flower_shop": {
        "title": "诺拉家花店 + L 形玻璃花房",
        "size": (13.0, 11.0, 4.1),
        "status": "sample_implemented",
        "zones": ("橱窗花架", "纵向包装桌", "右前柜台", "后段＋左段玻璃花房"),
        "interactions": ("贺卡制作", "纽扣抽屉", "浇花", "门口小铃"),
    },
    "bakery": {
        "title": "面包房营业区 + 后厨",
        "size": (11.0, 9.0, 3.8),
        "status": "planned",
        "zones": ("面包橱窗", "揉面台", "砖炉", "后厨储藏"),
        "interactions": ("分面", "压扁", "装盘", "烘烤", "纸箱与棉花"),
    },
    "workshop": {
        "title": "布艺与木偶手作坊",
        "size": (9.0, 7.0, 3.4),
        "status": "planned",
        "zones": ("缝纫工作台", "样板墙", "线轴架", "工具维修角"),
        "interactions": ("缝木偶", "取袜子", "取线轴", "修灯串"),
    },
    "library": {
        "title": "图书馆阅览室 + 雪景窗角",
        "size": (12.0, 9.0, 4.2),
        "status": "planned",
        "zones": ("三面书墙", "雪景阅读窗", "借阅柜台", "阁楼梯"),
        "interactions": ("翻书", "还书车", "颜料抽屉", "窗边座位"),
    },
    "community_center": {
        "title": "社区中心大厅 + 舞台 + 后台",
        "size": (16.0, 12.0, 5.5),
        "status": "planned",
        "zones": ("观众席", "小舞台", "右侧后台", "点心桌"),
        "interactions": ("挂幕布", "装背景", "修挂灯串", "结尾三机位"),
    },
}

# 已逐轮确认的平面与陈设方案。坐标单位为米；front=-Y，left=-X，地面 Z=0。
# 家具 center 为地面投影中心，height 为台面／座面／柜顶高度；小物记录所属工作面与相对方位。
CONFIRMED_LAYOUTS = {
    "flower_shop": {
        "bounds": {"main_shop": ((-5.0, 5.0), (-4.0, 4.0)), "l_greenhouse": ((-8.0, 5.0), (-4.0, 7.0))},
        "architecture": {
            "front": "左侧6.9米凸窗为四列×两层，窗台进深0.48米；右前1.6米单门下1/3木板、上2/3玻璃；窗上松枝暖灯、两侧酒红蝴蝶结、下缘卡片，门上花环。",
            "divider": "主店后墙Y=4与左墙X=-5均为墨绿木框淡绿玻璃隔断；后段X=-4.55…-3.35、左段Y=1.9…3.1各留净宽1.20米无门通道。",
            "greenhouse": "后段Y=4…7横向贯通，左段X=-8…-5纵向贯通；玻璃双坡顶，L形内通道最窄净宽0.90米。",
            "floors": "主店深木错缝地板，包装区局部拼花，右前门内门垫；花房独立浅色石砖。",
        },
        "furniture": {
            "wrapping_table": {"center": (-3.45, 0.05), "size": (1.15, 2.55), "height": 1.0, "axis": "Y", "working_side": "right", "right_clearance": 0.90, "under_storage": "完全开放"},
            "wrapping_stool": {"center": (-2.45, 0.10), "height": 0.72},
            "counter": {"center": (2.90, -1.55), "size": (2.85, 1.05), "height": 1.10, "axis": "X", "front": "酒红框板＋细铜条", "drawer_handle": "古铜小吊环"},
            "flower_stand": {"center": (-1.75, -2.72), "tiers": 3, "tier_depth": 0.58, "front_species": "花卉", "rear_species": "绿植"},
            "back_cabinets": {"center": (2.15, 3.52), "size": (4.75, 0.62), "height": 1.05, "type": "下封闭柜＋中开放架＋上部满框画贺卡", "doors": "酒红框式门板", "handles": "古铜小吊环", "shelf_fill": 0.85},
            "greenhouse_back_bench": {"center": (0.65, 6.35), "size": (7.30, 0.80), "height": 0.90, "use": "长育苗桌"},
            "greenhouse_left_rack": {"center": (-7.48, 0.20), "size": (0.72, 6.20), "tiers": 2, "use": "两层植物架"},
            "greenhouse_corner_bench": {"center": (-6.55, 6.10), "size": (1.80, 0.75), "height": 0.90, "use": "转角育苗工作台"},
            "greenhouse_stool": {"center": (-6.10, 5.20), "height": 0.48},
        },
        "props": {
            "wrapping_rear": "两卷横放包装纸与缎带；纸卷以酒红、墨绿、米白为主，少量旧牛皮纸过渡。",
            "wrapping_front_left": "三张封面贺卡错位扇形叠放；中央保持空白操作面。",
            "wrapping_front_right": "圣诞老人印章、印泥与剪刀。",
            "wrapping_below": "八卷竖放包装纸靠后且完全开放，废纸篮在桌下左前。",
            "counter": "左收银机，中操作面，右小圣诞树、蜡烛与纽扣盒；纽扣盒对应下方古铜吊环抽屉。",
            "wall_and_tools": "麻绳挂左墙，围裙挂在两条花房通道之间，浇水壶放左通道花房入口。",
            "back_wall": "封闭柜上摆开放架、旧书、玻璃罐、纸卡；开放架约85%填充，全场装饰密度最高。",
        },
        "lighting": "包装桌与柜台使用小铜吊灯，花房后段与左段使用暖壁灯；橱窗暖光，日夜共用灯具。",
    },
    "bakery": {
        "bounds": ((-5.5, 5.5), (-4.5, 4.5)),
        "architecture": {
            "front": "左凸窗、右单门；营业区与后厨之间为宽门洞＋半高传递台。",
            "windows": "后墙砖炉右侧高小窗；后厨右墙另设一格木窗。",
            "upstairs": "右后仅建楼梯与二楼预留口，不制作二楼内部；楼梯下放纸箱，棉花靠后墙。",
            "density": "前部营业陈列繁，后部工作区简洁，保留烤盘与揉面操作空间。",
        },
        "furniture": {
            "display_case": {"center": (-3.35, -2.80), "size": (3.40, 1.00), "height": 1.45},
            "cashier": {"center": (3.75, -2.80), "size": (2.00, 0.90), "height": 1.05},
            "kneading_table": {"center": (-0.45, 1.95), "size": (4.20, 1.25), "height": 0.92, "axis": "X"},
            "brick_oven": {"center": (-4.00, 3.45), "size": (2.30, 1.65), "height": 2.45},
            "tray_rack": {"center": (-2.15, 3.55), "size": (0.85, 0.65), "height": 2.20, "tiers": 3},
            "cooling_table": {"center": (-0.65, 3.55), "size": (1.35, 0.70), "height": 0.88},
            "work_stool": {"center": (3.75, -1.85), "height": 0.68},
            "stairs": {"center": (4.40, 2.65), "size": (1.35, 3.20), "reserved_only": True},
            "outdoor_tables": ((-3.50, -5.80), (0.0, -5.80)),
        },
        "props": {
            "display_case": "下层面包，中层派与果酱点心，上层姜饼、饼干与小蛋糕。",
            "kneading_left_to_right": "分面 → 压扁 → 烤盘 → 待入炉，动作方向与游戏流程一致。",
            "oven_and_storage": "面粉在炉左，三层烤盘架与窄冷却桌在炉右，瓷盘收在冷却桌下。",
            "counter_and_shelves": "天平在收银台内侧，果酱在后架；纸箱集中楼梯下，棉花靠后墙。",
            "outdoor": "两张圆桌各配铁椅，不堵店门与橱窗动线。",
        },
        "refinements": {
            "display_case": "宽3.40米、高1.45米，三面玻璃＋店员侧后滑门；下层最高，中层次之，上层较矮。",
            "cashier": "右前短台宽2.00米。",
            "kneading_table": "长4.20米、高0.92米；分面、压扁、烤盘、待入炉四区等宽。",
            "oven": "半圆拱口暗红砖炉，常态炉口见小火，交互时只增强火光。",
            "tray_rack": "炉右三层架宽0.85米。",
            "partition": "宽门洞净宽1.60米；半高传递台台面高1.05米。",
            "stairs": "整段直楼梯进入顶部暗色封口预留口，不建二楼内部。",
            "outdoor": "两张圆桌各配两把对坐铁椅。",
            "window_display": "橱窗下缘陈列面包，上缘与角落布置蜡烛星灯。",
        },
        "lighting": "砖炉火光＋揉面台吊灯＋柜台小灯＋橱窗蜡烛星灯。",
    },
    "workshop": {
        "bounds": ((-4.5, 4.5), (-3.5, 3.5)),
        "architecture": {
            "front": "前左大格窗、右前单门；左墙另设高窗。",
            "walls": "深木墙裙＋米灰墙，后墙中央为纸样草图样板墙，配窄搁板与暖灯。",
            "floor": "深木地板，主桌下与缝纫角局部拼布，不做满屋花地板。",
        },
        "furniture": {
            "main_table": {"center": (0.0, 0.0), "size": (3.80, 1.45), "height": 0.94, "axis": "X"},
            "main_stools": ((-0.90, -1.05), (0.90, -1.05)),
            "sewing_machine": {"center": (-3.20, 2.35), "size": (1.45, 0.70), "height": 0.82, "type": "脚踏缝纫机"},
            "sewing_stool": {"center": (-3.20, 1.48), "height": 0.46},
            "repair_table": {"center": (3.15, 2.35), "size": (1.75, 0.75), "height": 0.90},
            "puppet_cabinet": {"center": (3.85, -1.75), "size": (0.75, 2.20), "height": 2.35},
            "sock_basket": {"center": (-3.70, -2.35)},
            "scrap_basket": {"center": (3.45, 0.20)},
        },
        "props": {
            "main_table": "中央缝木偶，左侧布料与纸样，右侧针线、纽扣、剪刀和针插；后沿排列样品。",
            "rear_tray": "茶壶、热可可、点心与两本旧书集中在主桌后沿托盘，避免侵占中央操作面。",
            "custom_details": "线盒在右侧手边，待修补篮靠维修桌，伞桶靠门；主桌前两脚旁各一盆小多肉。",
            "sewing_corner": "布卷靠后左墙，小凳正对脚踏缝纫机。",
            "repair_table": "左工具箱，中钳子与接线，右待修灯串。",
            "storage": "右中碎布筐，主桌下两个布盒；右墙短挂杆挂围裙、酒红儿童斗篷、格纹样衣和半成品外套。",
            "cabinet": "上层三木偶，中层木偶头与木玩具，下层布盒和缝纫盒。",
            "left_wall": "线轴架按渐变色排列，袜篮在前左。",
        },
        "refinements": {
            "main_table": "台面3.80×1.45米、高0.94米；前侧两张独立圆凳面向后样板墙，桌下两只布盒左右各一。",
            "sewing_corner": "黑铁机身＋金色花纹脚踏缝纫机，布卷竖插布卷篮。",
            "repair_table": "宽1.75米；灯串右侧盘起，中间拉出一股接线。",
            "puppet_cabinet": "展示面朝店内左侧；上层最高并站三只完整木偶，中层头部玩具，下层扁布盒。",
            "hanging_order": "右墙短挂杆从前到后为围裙、酒红斗篷、格纹样衣、半成品外套。",
            "thread_gradient": "左墙线轴上浅下深，顶部米白，中部灰粉灰绿，底部酒红深棕。",
            "rear_tray": "同一长托盘内左茶、中央点心、右侧两本旧书。",
            "puppet_pose": "中央袜子木偶常态平躺为半成品，露出纽扣眼、填棉口和缝线。",
            "umbrella_bucket": "门旁伞桶放两把伞与一卷长布。",
            "christmas_decor": "仅主桌角小花环、木偶柜顶松枝、前窗布袜挂饰三处重点装饰。",
        },
        "lighting": "主桌、缝纫机、维修桌三工位独立暖灯；布艺圣诞装饰与局部暖光。",
    },
    "library": {
        "bounds": ((-6.0, 6.0), (-4.5, 4.5)),
        "architecture": {
            "window": "前左为唯一真实大格雪景窗，深窗台；其余墙面不得再复制雪景窗。",
            "back_wall": "后墙中央为大型雪景挂画而非窗，画两侧为书架，画框上方独立暖灯。",
            "book_walls": "左、右、后三面书墙，约 80% 旧书，穿插少量藏品、贺卡与小摆件。",
            "attic": "后右短阁楼梯与锁门，梯下书箱和旧杂志；不扩展阁楼内部。",
            "floor": "深木地板，阅读窗角与皮椅区两张不同旧地毯，局部旧书页装饰墙。",
        },
        "furniture": {
            "window_low_bookcase_bench": {"center": (-3.25, -4.02), "size": (4.20, 0.75), "height": 0.50},
            "reading_table": {"center": (-3.25, -2.05), "size": (2.35, 1.10), "height": 0.78},
            "reading_chairs": {"centers": ((-3.25, -2.90), (-3.25, -1.20)), "layout": "两侧对坐", "facings": ("back", "front")},
            "leather_chair": {"center": (-0.95, 2.60), "facing": "front_left_45"},
            "round_side_table": {"center": (0.35, 2.35), "height": 0.58},
            "floor_lamp": {"center": (0.55, 3.10)},
            "checkout": {"center": (4.25, -2.75), "size": (2.45, 1.05), "height": 1.05},
            "return_cart": {"center": (2.30, -2.55)},
            "globe_cabinet": {"center": (-4.85, 3.45)},
            "attic_stairs": {"center": (4.90, 2.70), "size": (1.10, 2.60)},
        },
        "props": {
            "sill_left_high": "高植物、旧相机、盆栽小圣诞树，左端再叠旧书。",
            "sill_middle_low": "翻开的书、热可可、雪花玻璃球，保持轮廓低，不挡雪景。",
            "sill_right_medium": "相框、台灯、蜡烛，右端再叠旧书。",
            "reading_table": "左后绿罩银行灯，中书与放大镜，右后热可可，右前叠书与贺卡。",
            "checkout": "左登记簿与日期章，中书堆，右台灯；颜料抽屉在店员右侧，还书车在柜台左。",
            "reading_corner": "皮椅右圆几、后落地灯，椅旁毛毯篮；入口左旧站牌，后左地球仪矮柜。",
            "christmas": "书架小树、两条卡片线、窗台蜡烛、柜台花环与画框灯；冷窗光对照局部暖灯。",
        },
        "refinements": {
            "window": "唯一雪景窗宽4.00米，四列×三层；窗台高0.85米、进深0.75米。",
            "window_seat": "窗下通长矮书格，上加局部坐垫形成阅读长凳。",
            "reading_table": "桌面2.35×1.10米，两椅两侧对坐；左后仅一盏绿玻璃罩银行灯。",
            "leather_corner": "皮椅斜朝前左雪景窗约45°；圆几放翻开书、茶杯和蜡烛。",
            "checkout": "借阅台宽2.45米；店员右侧颜料抽屉常态半开并露出色块。",
            "book_arrangement": "约80%旧书以竖放为主，夹横向书堆和少量歪书。",
            "attic": "后右整段短梯顶部小门用黄铜挂锁，梯下书箱与杂志保持可见。",
            "back_painting": "后墙中央挂画为雪夜村庄远景，含雪山、松林、小屋与暖窗。",
            "rugs": "窗角酒红旧纹毯，皮椅区墨绿格纹毯。",
        },
        "lighting": "前左冷窗光＋阅读桌银行灯＋皮椅落地灯＋柜台台灯＋挂画灯。",
    },
    "community_center": {
        "bounds": ((-8.0, 8.0), (-6.0, 6.0)),
        "architecture": {
            "stage": {"center": (0.0, 4.0), "size": (6.0, 3.0), "height": 0.35, "steps": "正前两级台阶"},
            "backstage": "右侧后台，入口放开灯串木箱；最右锁储藏门，墙钩备用布，下部海报纸箱。",
            "front": "前墙中央正门，门上半圆窗；左右墙各两扇高多格木窗。",
            "sightlines": "窗间海报、沿墙卡片、满厅松枝彩旗与天花挂饰均避开灯线、舞台和主镜头视线。",
        },
        "furniture": {
            "bench_rows_y": (-3.50, -2.00, -0.50, 1.00),
            "bench_centers_x": (-3.0, 3.0),
            "bench_size": (4.40, 0.55),
            "capacity": "每椅 3–4 人，中央通道净宽 1.4 米，前排右内侧为诺拉位。",
            "cushions": "全部统一酒红／墨绿／米白坐垫与毛毯。",
            "christmas_tree": {"center": (-6.20, -4.15), "gifts": "树下成组礼物"},
            "dessert_table": {"center": (4.70, 1.70), "size": (3.20, 0.85), "height": 0.90, "clear_of_steps": True},
        },
        "props": {
            "dessert_left_to_right": "从观众方向看：饼干 → 姜饼屋 → 热饮杯。",
            "empty_stage_hooks": "后背景架、台口幕杆／环、上方裸钩／垂线三处任务挂点初始保留。",
            "finished_curtains": "酒红双侧幕布系起，金绳与短顶帷；不遮中央表演区。",
            "finished_background": "手绘雪山、松林、小屋瓦楞纸板，固定于后背景架。",
            "wall_decoration": "窗间活动海报、沿墙圣诞卡、满厅松枝彩旗和天花挂饰。",
        },
        "performance": {
            "santa": (0.0, 3.05, 0.35),
            "children": ((-1.10, 3.55, 0.35), (1.10, 3.55, 0.35)),
            "blocking": "圣诞老人中央偏前，两儿童左右稍后。",
        },
        "refinements": {
            "stage_finish": "台口酒红竖木板＋中央小铜牌，台面深木板。",
            "steps": "正前两级台阶总宽1.80米并居中，每级踏面进深0.32米，总高仍为0.35米。",
            "curtains": "完成后每侧酒红幕布占0.85米并系起，中央表演开口约4.30米。",
            "background": "三联瓦楞纸板略有折角；后方平画雪山小屋，前缘加两棵独立剪纸松树。",
            "benches": "每椅长4.40米、排间距1.50米；所有椅子统一米白坐垫、酒红毛毯、墨绿小靠垫。",
            "nora_seat": "前排右内侧放卷边练习本与折好的酒红毛毯。",
            "dessert_table": "桌面3.20×0.85米；中央姜饼屋高0.45米。",
            "christmas_tree": "前左圣诞树高3.20米，树下礼物成组。",
            "hanging_decoration": "松枝彩旗与天花挂饰最低点3.20米，避开灯线、舞台和主要镜头。",
            "state_organization": "同一场景内用empty_stage、dressed_stage、final_performance三集合切换。",
        },
        "lighting": "day／night／morning 三套状态，保留分区灯具与舞台暖光。",
        "cameras": {
            "main": "前右斜俯全景",
            "nora_close": "前排诺拉近景",
            "stage_medium": "舞台正面中景",
            "reverse_high": "舞台后高位反打观众",
        },
        "states": ("empty_stage", "dressed_stage", "final_performance"),
    },
}

# 第85–100题确定的跨场景制作与交付规则。
SHARED_DETAIL_RULES = {
    "window_frames": "五场景统一墨绿木框，各建筑仅以酒红或原木局部点缀。",
    "bevel": "家具外露边缘使用约1–2厘米的一段小倒角，保留低模切面。",
    "wood_wear": "仅桌沿、柜门和踏板做轻度边角磨损，不做重污渍。",
    "glass": "淡绿薄旧玻璃，轻微色差和反射，内部陈设保持清楚。",
    "prop_variants": "花盆、书、杯子、礼物每类使用3–4种尺寸／颜色／轮廓变体。",
    "textiles": "毛毯、围裙、斗篷使用折面布形与短流苏，不做完整布料模拟。",
    "books": "书页块＋封面＋少量古铜书脊饰带，不制作逐本可读标题。",
    "metals": "暗黄铜用于拉手、灯具和小饰边，黑铁用于结构。",
    "warm_light_kelvin": 2700,
    "day_night": "陈设对象不变，只切换灯光能量与窗外状态。",
    "exterior_snow": "窗外采用浅层低模房屋、松树、远景板与少量像素飘雪，不建完整地形的额外区域。",
    "cutaway": "前墙、右墙与可隐藏屋顶归入独立11_CUTAWAY集合，供固定斜俯视切换。",
    "collision": "桌椅使用简化盒体，玻璃和窗框阻挡，无门通道单独留空。",
    "export_batching": "任务交互物保持独立，普通静态装饰按区域与材质合批。",
    "acceptance_priority": ("通道净宽", "镜头遮挡", "交互操作朝向", "装饰密度"),
    "current_delivery": "仅更新配置与Python样板代码，不调用Blender。",
}

COLLECTION_NAMES = (
    "00_GUIDES",
    "10_ARCHITECTURE",
    "11_CUTAWAY",
    "20_FURNITURE",
    "30_PROPS",
    "40_PLANTS",
    "50_CHRISTMAS",
    "60_LIGHTS",
    "70_CAMERAS",
    "80_COLLISION",
    "90_STATE",
)


def srgb(hex_color: str, alpha: float = 1.0):
    """把十六进制 sRGB 转为 Blender 使用的线性颜色。"""
    value = hex_color.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return (*linear, alpha)


def find_node(mat_or_none, node_type):
    """按 bl_idname 查找节点，避免受 Blender 界面语言影响。"""
    if mat_or_none is None:
        return None
    for node in mat_or_none.node_tree.nodes:
        if node.bl_idname == node_type:
            return node
    return None


def node_socket(node, names, outputs=False):
    """按 identifier 或名称查找插槽，兼容中英文界面。"""
    collection = node.outputs if outputs else node.inputs
    for name in names:
        for item in collection:
            if item.identifier == name or item.name == name:
                return item
    return None


def set_socket(node, names, value):
    target = node_socket(node, names)
    if target is not None:
        target.default_value = value


def material(name, color, roughness=0.72, metallic=0.0, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    rgba = srgb(color)
    mat.diffuse_color = rgba
    principled = find_node(mat, "ShaderNodeBsdfPrincipled")
    set_socket(principled, ("Base Color",), rgba)
    set_socket(principled, ("Roughness",), roughness)
    set_socket(principled, ("Metallic",), metallic)
    if emission:
        set_socket(principled, ("Emission Color", "Emission"), srgb(emission))
        set_socket(principled, ("Emission Strength",), strength)
    return mat


def wood_material(name, dark, light):
    mat = material(name, dark, roughness=0.78)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    principled = find_node(mat, "ShaderNodeBsdfPrincipled")
    coord = nodes.new("ShaderNodeTexCoord")
    stretch = nodes.new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    node_socket(stretch, ("Vector",)).default_value = (3.0, 38.0, 4.0)
    noise = nodes.new("ShaderNodeTexNoise")
    set_socket(noise, ("Scale",), 2.8)
    set_socket(noise, ("Detail",), 1.2)
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = srgb(dark)
    ramp.color_ramp.elements[1].position = 0.82
    ramp.color_ramp.elements[1].color = srgb(light)
    links.new(node_socket(coord, ("Generated",), outputs=True), node_socket(stretch, ("Vector",)))
    links.new(node_socket(stretch, ("Vector",), outputs=True), node_socket(noise, ("Vector",)))
    links.new(node_socket(noise, ("Fac",), outputs=True), node_socket(ramp, ("Fac",)))
    links.new(node_socket(ramp, ("Color",), outputs=True), node_socket(principled, ("Base Color",)))
    return mat


def make_materials():
    # 鲜亮配色：马卡龙底色＋圣诞红绿＋费尔岛织物的粉／薄荷／奶油调。
    mats = {
        "walnut": wood_material("M_Walnut_Worn", "6B4A33", "A97A4E"),
        "oak": wood_material("M_Oak_Honey", "8A5F35", "D2A06B"),
        "wood_red": wood_material("M_Painted_Wood_Oxblood", "8E3E4C", "D0727F"),
        "wood_green": wood_material("M_Painted_Wood_Forest", "2C6B57", "6FA98B"),
        "cream": material("M_Parchment_Plaster", "F2E7CD"),
        "ivory": material("M_Warm_Ivory", "FFF6E4"),
        "burgundy": material("M_Burgundy_Velvet", "B2455B", roughness=0.92),
        "forest": material("M_Forest_Fabric", "3C8467", roughness=0.95),
        "sage": material("M_Faded_Sage", "BBD3AE"),
        "rose": material("M_Faded_Rose", "F0A8B4"),
        "brass": material("M_Antique_Brass", "D8A651", roughness=0.34, metallic=0.70),
        "iron": material("M_Blackened_Iron", "3E4644", roughness=0.5, metallic=0.60),
        "soil": material("M_Potting_Soil", "4A3527"),
        "terracotta": material("M_Terracotta", "D98E6E"),
        "leaf": material("M_Leaf_Olive", "8FBF63"),
        "leaf_dark": material("M_Leaf_Fir", "3E9463"),
        "petal_red": material("M_Poinsettia_Red", "E05A64"),
        "petal_cream": material("M_Rose_Cream", "FBEBD0"),
        "paper": material("M_Old_Paper", "EBDCB8"),
        "paper_red": material("M_Card_Red", "D9787F"),
        "paper_green": material("M_Card_Green", "8FBFA1"),
        "coal": material("M_Soot", "34322F"),
        "flame": material("M_Flame", "FFDE9E", emission="FFDE9E", strength=6.0),
        "bulb": material("M_Warm_Bulb", "FFECC0", emission="FFDFA0", strength=5.0),
        "snow": material("M_Thin_Snow", "F2F8F3", roughness=0.95),
        "brick": material("M_Warm_Brick", "C4695F", roughness=0.88),
        "bread": material("M_Bread_Crust", "E2B173", roughness=0.82),
        "bread_dark": material("M_Bread_Deep", "B98247", roughness=0.82),
        "filling": material("M_Cream_Filling", "FBEED2", roughness=0.7),
        "jam": material("M_Jam_Raspberry", "D2586B", roughness=0.35),
        "ginger": material("M_Gingerbread", "C98B52", roughness=0.8),
        "chocolate": material("M_Dark_Chocolate", "7A5340", roughness=0.6),
    }
    glass = material("M_Old_Glass", "CFE6DF", roughness=0.18)
    glass.diffuse_color = srgb("CFE6DF", 0.30)
    principled = find_node(glass, "ShaderNodeBsdfPrincipled")
    set_socket(principled, ("Alpha",), 0.30)
    set_socket(principled, ("Transmission Weight", "Transmission"), 0.25)
    set_socket(principled, ("IOR",), 1.45)
    if hasattr(glass, "surface_render_method"):
        glass.surface_render_method = "BLENDED"
    elif hasattr(glass, "blend_method"):
        glass.blend_method = "BLEND"
    mats["glass"] = glass
    return mats


class SceneBuilder:
    """只创建新场景，不删除或清空任何已有场景。"""

    def __init__(self, key):
        self.key = key
        self.spec = SCENE_PLAN[key]
        self.layout = CONFIRMED_LAYOUTS[key]
        self.detail_rules = SHARED_DETAIL_RULES
        self.scene = bpy.data.scenes.new(f"XMAS_{key}")
        if bpy.context.window:
            bpy.context.window.scene = self.scene
        self.scene.unit_settings.system = "METRIC"
        self.scene.unit_settings.scale_length = 1.0
        self.scene["style"] = "Refined low-poly / English Christmas maximalism"
        self.scene["seed"] = SEED
        self.collections = {}
        for label in COLLECTION_NAMES:
            collection = bpy.data.collections.new(f"{key.upper()}_{label}")
            self.scene.collection.children.link(collection)
            self.collections[label] = collection
        self.current = self.collections["00_GUIDES"]
        self.m = make_materials()
        self.setup_render()

    def use(self, label):
        self.current = self.collections[label]
        return self

    def link(self, obj):
        self.current.objects.link(obj)
        return obj

    def mesh_object(self, name, vertices, faces, mat, location=(0, 0, 0), rotation=(0, 0, 0)):
        mesh = bpy.data.meshes.new(f"{name}_Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = self.link(bpy.data.objects.new(name, mesh))
        obj.location = location
        obj.rotation_euler = rotation
        if mat:
            mesh.materials.append(mat)
        return obj

    def box(self, name, location, dimensions, mat, bevel=0.0, rotation=(0, 0, 0)):
        x, y, z = (d / 2 for d in dimensions)
        vertices = [
            (-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z),
            (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z),
        ]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        obj = self.mesh_object(name, vertices, faces, mat, location, rotation)
        if bevel:
            modifier = obj.modifiers.new("Low_poly_edge_bevel", "BEVEL")
            modifier.width = bevel
            modifier.segments = 1
        return obj

    def cylinder(self, name, location, radius, depth, mat, vertices=12, radius_top=None, rotation=(0, 0, 0)):
        top_radius = radius if radius_top is None else radius_top
        verts = []
        for z, r in ((-depth / 2, radius), (depth / 2, top_radius)):
            for i in range(vertices):
                angle = math.tau * i / vertices
                verts.append((r * math.cos(angle), r * math.sin(angle), z))
        faces = [tuple(reversed(range(vertices))), tuple(range(vertices, vertices * 2))]
        for i in range(vertices):
            j = (i + 1) % vertices
            faces.append((i, j, j + vertices, i + vertices))
        return self.mesh_object(name, verts, faces, mat, location, rotation)

    def ellipsoid(self, name, location, scale, mat, segments=12, rings=6, rotation=(0, 0, 0)):
        verts = [(0, 0, 1)]
        for ring in range(1, rings):
            theta = math.pi * ring / rings
            for i in range(segments):
                phi = math.tau * i / segments
                verts.append((math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta)))
        bottom = len(verts)
        verts.append((0, 0, -1))
        faces = []
        for i in range(segments):
            faces.append((0, 1 + i, 1 + (i + 1) % segments))
        for ring in range(rings - 2):
            start = 1 + ring * segments
            nxt = start + segments
            for i in range(segments):
                j = (i + 1) % segments
                faces.append((start + i, nxt + i, nxt + j, start + j))
        last = 1 + (rings - 2) * segments
        for i in range(segments):
            faces.append((last + i, bottom, last + (i + 1) % segments))
        obj = self.mesh_object(name, verts, faces, mat, location, rotation)
        obj.scale = scale
        return obj

    def tube(self, name, points, radius, mat, closed=False):
        curve = bpy.data.curves.new(name, "CURVE")
        curve.dimensions = "3D"
        curve.resolution_u = 1
        curve.bevel_depth = radius
        curve.bevel_resolution = 0
        curve.resolution_u = 1
        spline = curve.splines.new("POLY")
        spline.points.add(len(points) - 1)
        for point, co in zip(spline.points, points):
            point.co = (*co, 1)
        spline.use_cyclic_u = closed
        obj = self.link(bpy.data.objects.new(name, curve))
        curve.materials.append(mat)
        return obj

    def beam(self, name, start, end, width, mat, depth=None):
        start_v, end_v = Vector(start), Vector(end)
        direction = end_v - start_v
        obj = self.box(name, (start_v + end_v) / 2, (width, depth or width, direction.length), mat, bevel=0.008)
        obj.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
        return obj

    def text(self, name, body, location, size, mat, rotation=(math.pi / 2, 0, 0)):
        data = bpy.data.curves.new(name, "FONT")
        data.body = body
        data.align_x = "CENTER"
        data.align_y = "CENTER"
        data.size = size
        data.extrude = 0.001
        obj = self.link(bpy.data.objects.new(name, data))
        obj.location = location
        obj.rotation_euler = rotation
        data.materials.append(mat)
        return obj

    def light(self, name, kind, location, color, day_energy, night_energy, size=1.0, target=None):
        data = bpy.data.lights.new(name, kind)
        data.color = srgb(color)[:3]
        if kind == "AREA":
            data.shape = "DISK"
            data.size = size
        elif kind == "POINT":
            data.shadow_soft_size = size
        obj = self.link(bpy.data.objects.new(name, data))
        obj.location = location
        obj["day_energy"] = day_energy
        obj["night_energy"] = night_energy
        if target is not None:
            obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    def camera(self, name, location, target, ortho_scale):
        data = bpy.data.cameras.new(name)
        data.type = "ORTHO"
        data.ortho_scale = ortho_scale
        data.lens = 48
        obj = self.link(bpy.data.objects.new(name, data))
        obj.location = location
        obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
        return obj

    def setup_render(self):
        try:
            self.scene.render.engine = "BLENDER_EEVEE_NEXT"
        except TypeError:
            self.scene.render.engine = "BLENDER_EEVEE"
        self.scene.render.resolution_x = 1280
        self.scene.render.resolution_y = 960
        self.scene.render.resolution_percentage = 100
        self.scene.render.image_settings.file_format = "PNG"
        self.scene.world = bpy.data.worlds.new(f"{self.key}_World")
        self.scene.world.use_nodes = True
        try:
            self.scene.view_settings.view_transform = "AgX"
            self.scene.view_settings.look = "AgX - Medium High Contrast"
        except TypeError:
            pass


def collision_box(builder, name, location, dimensions):
    """建立独立、不可渲染的线框碰撞盒，不改变当前建模集合。"""
    previous = builder.current
    builder.use("80_COLLISION")
    obj = builder.box(name, location, dimensions, None)
    obj.display_type = "WIRE"
    obj.hide_render = True
    obj["collision_role"] = "static"
    builder.current = previous
    return obj


def table(builder, name, x, y, width, depth, height, mat=None):
    mat = mat or builder.m["walnut"]
    builder.box(f"{name}_Top", (x, y, height), (width, depth, 0.16), mat, bevel=0.025)
    for dx in (-width / 2 + 0.16, width / 2 - 0.16):
        for dy in (-depth / 2 + 0.16, depth / 2 - 0.16):
            builder.box(f"{name}_Leg", (x + dx, y + dy, height / 2), (0.13, 0.13, height), mat, bevel=0.012)
    collision_box(builder, f"{name}_Collider", (x, y, height / 2), (width, depth, height))


def stool(builder, name, x, y, height=0.65, mat=None):
    """四脚工作凳；座面高度不含座板厚度。"""
    mat = mat or builder.m["walnut"]
    builder.cylinder(f"{name}_Seat", (x, y, height), 0.30, 0.12, mat, vertices=12)
    for dx, dy in ((-0.18, -0.18), (0.18, -0.18), (0.18, 0.18), (-0.18, 0.18)):
        builder.beam(
            f"{name}_Leg",
            (x + dx * 1.18, y + dy * 1.18, 0.05),
            (x + dx, y + dy, height - 0.05),
            0.075,
            mat,
        )
    builder.box(f"{name}_Footrest_X", (x, y, height * 0.38), (0.48, 0.055, 0.055), mat, bevel=0.006)
    builder.box(f"{name}_Footrest_Y", (x, y, height * 0.38), (0.055, 0.48, 0.055), mat, bevel=0.006)
    collision_box(builder, f"{name}_Collider", (x, y, height / 2), (0.55, 0.55, height))


def potted_plant(builder, name, location, scale=1.0, species="rose"):
    x, y, z = location
    pot_mat = builder.m["terracotta"] if RNG.random() > 0.25 else builder.m["cream"]
    builder.cylinder(f"{name}_Pot", (x, y, z + 0.16 * scale), 0.15 * scale, 0.32 * scale, pot_mat, radius_top=0.21 * scale)
    builder.cylinder(f"{name}_Soil", (x, y, z + 0.325 * scale), 0.18 * scale, 0.025 * scale, builder.m["soil"])
    petal = builder.m["petal_red"] if species == "poinsettia" else builder.m["petal_cream"]
    for stem_index in range(4):
        angle = stem_index * math.tau / 4 + RNG.uniform(-0.25, 0.25)
        height = RNG.uniform(0.50, 0.82) * scale
        sx = x + math.cos(angle) * 0.09 * scale
        sy = y + math.sin(angle) * 0.09 * scale
        builder.cylinder(f"{name}_Stem_{stem_index}", (sx, sy, z + 0.32 * scale + height / 2), 0.018 * scale, height, builder.m["leaf_dark"], vertices=6)
        for side in (-1, 1):
            builder.ellipsoid(
                f"{name}_Leaf_{stem_index}_{side}",
                (sx + side * 0.09 * scale, sy, z + 0.48 * scale + stem_index * 0.055 * scale),
                (0.15 * scale, 0.055 * scale, 0.035 * scale),
                builder.m["leaf"],
                segments=8,
                rings=4,
                rotation=(0, side * 0.35, angle),
            )
        if species != "foliage":
            flower_z = z + 0.32 * scale + height
            builder.ellipsoid(f"{name}_Flower_Center_{stem_index}", (sx, sy, flower_z), (0.055 * scale,) * 3, builder.m["brass"], segments=8, rings=4)
            for petal_index in range(6):
                petal_angle = petal_index * math.tau / 6
                builder.ellipsoid(
                    f"{name}_Petal_{stem_index}_{petal_index}",
                    (sx + math.cos(petal_angle) * 0.075 * scale, sy + math.sin(petal_angle) * 0.075 * scale, flower_z),
                    (0.10 * scale, 0.045 * scale, 0.025 * scale),
                    petal,
                    segments=8,
                    rings=4,
                    rotation=(0, 0, petal_angle),
                )


def book(builder, name, location, dimensions=(0.16, 0.32, 0.48), color_key="paper_red"):
    x, y, z = location
    w, d, h = dimensions
    cover = builder.m[color_key]
    builder.box(f"{name}_Pages", location, (w * 0.78, d * 0.92, h * 0.90), builder.m["paper"])
    for side in (-1, 1):
        builder.box(f"{name}_Cover_{side}", (x + side * (w / 2 - 0.01), y, z), (0.02, d, h), cover, bevel=0.004)
    builder.box(f"{name}_Spine", (x, y - d / 2 + 0.01, z), (w, 0.02, h), cover, bevel=0.004)


def candle(builder, name, location, height=0.34, radius=0.065, light=False):
    x, y, z = location
    builder.cylinder(f"{name}_Wax", (x, y, z + height / 2), radius, height, builder.m["ivory"], vertices=12)
    builder.cylinder(f"{name}_Wick", (x, y, z + height + 0.025), 0.008, 0.05, builder.m["coal"], vertices=6)
    builder.ellipsoid(f"{name}_Flame", (x, y, z + height + 0.085), (0.035, 0.035, 0.075), builder.m["flame"], segments=8, rings=4)
    if light:
        builder.use("60_LIGHTS").light(f"{name}_Glow", "POINT", (x, y, z + height + 0.12), "FFD09A", 12, 30, size=0.18)
        builder.use("30_PROPS")


def bow(builder, name, center, scale=1.0):
    x, y, z = center
    left = [(x, y, z), (x - 0.25 * scale, y, z + 0.16 * scale), (x - 0.32 * scale, y, z), (x - 0.05 * scale, y, z - 0.03 * scale)]
    right = [(x, y, z), (x + 0.25 * scale, y, z + 0.16 * scale), (x + 0.32 * scale, y, z), (x + 0.05 * scale, y, z - 0.03 * scale)]
    builder.tube(f"{name}_Left", left, 0.028 * scale, builder.m["burgundy"], closed=True)
    builder.tube(f"{name}_Right", right, 0.028 * scale, builder.m["burgundy"], closed=True)
    builder.tube(f"{name}_Tail_L", [(x - 0.03 * scale, y, z), (x - 0.16 * scale, y, z - 0.34 * scale)], 0.025 * scale, builder.m["burgundy"])
    builder.tube(f"{name}_Tail_R", [(x + 0.03 * scale, y, z), (x + 0.18 * scale, y, z - 0.30 * scale)], 0.025 * scale, builder.m["burgundy"])


def ring_pull(builder, name, center, radius=0.045):
    """朝向-Y的古铜小吊环，center为吊环平面中心。"""
    x, y, z = center
    builder.cylinder(f"{name}_Mount", (x, y + 0.03, z + radius * 0.65), 0.020, 0.06, builder.m["brass"], vertices=8, rotation=(math.pi / 2, 0, 0))
    points = [(x + radius * math.cos(i * math.tau / 12), y, z + radius * math.sin(i * math.tau / 12)) for i in range(12)]
    builder.tube(f"{name}_Ring", points, 0.010, builder.m["brass"], closed=True)


def pendant(builder, name, x, y, shade_z=2.65, ceiling_z=3.50):
    """低模小铜吊灯；发光灯泡与供电光源均归入灯光集合。"""
    m = builder.m
    cord_bottom = shade_z + 0.12
    builder.cylinder(f"{name}_Cord", (x, y, (ceiling_z + cord_bottom) / 2), 0.016, ceiling_z - cord_bottom, m["iron"], vertices=8)
    builder.cylinder(f"{name}_Shade", (x, y, shade_z), 0.27, 0.16, m["brass"], vertices=12, radius_top=0.075)
    builder.ellipsoid(f"{name}_Bulb", (x, y, shade_z - 0.11), (0.06, 0.06, 0.075), m["bulb"], segments=10, rings=5)


def wall_lamp(builder, name, mount, shade_location):
    """花房用小铜壁灯，灯罩向下方照亮工作区。"""
    sx, sy, sz = shade_location
    builder.beam(f"{name}_Bracket", mount, (sx, sy, sz + 0.12), 0.035, builder.m["brass"])
    builder.cylinder(f"{name}_Shade", shade_location, 0.19, 0.14, builder.m["brass"], vertices=12, radius_top=0.06)
    builder.ellipsoid(f"{name}_Bulb", (sx, sy, sz - 0.10), (0.05, 0.05, 0.065), builder.m["bulb"], segments=10, rings=5)


def garland(builder, name, points, bulbs=True, closed=False):
    builder.tube(f"{name}_Greenery_Base", points, 0.055, builder.m["leaf_dark"], closed=closed)
    segments = list(zip(points[:-1], points[1:]))
    if closed:
        segments.append((points[-1], points[0]))
    sample_index = 0
    for start, end in segments:
        a, b = Vector(start), Vector(end)
        count = max(1, int((b - a).length / 0.18))
        for i in range(count):
            t = i / count
            p = a.lerp(b, t)
            builder.ellipsoid(f"{name}_Fir_{sample_index}", p, (0.13, 0.07, 0.085), builder.m["leaf_dark"], segments=8, rings=4, rotation=(0, 0, sample_index * 1.7))
            if sample_index % 5 == 0:
                builder.ellipsoid(f"{name}_Berry_{sample_index}", p + Vector((0, -0.06, 0.04)), (0.035,) * 3, builder.m["petal_red"], segments=8, rings=4)
            if bulbs and sample_index % 4 == 0:
                builder.ellipsoid(f"{name}_Bulb_{sample_index}", p + Vector((0, -0.075, -0.035)), (0.035,) * 3, builder.m["bulb"], segments=8, rings=4)
            sample_index += 1


def wreath(builder, name, center, radius=0.43):
    x, y, z = center
    points = [(x + radius * math.cos(i * math.tau / 32), y, z + radius * math.sin(i * math.tau / 32)) for i in range(32)]
    garland(builder, name, points, bulbs=True, closed=True)
    bow(builder, f"{name}_Bow", (x, y - 0.08, z - radius * 0.65), scale=0.8)


def mini_tree(builder, name, location, scale=1.0):
    x, y, z = location
    builder.cylinder(f"{name}_Trunk", (x, y, z + 0.16 * scale), 0.06 * scale, 0.32 * scale, builder.m["walnut"], vertices=8)
    for i, (height, radius) in enumerate(((0.48, 0.38), (0.72, 0.30), (0.93, 0.22))):
        builder.cylinder(f"{name}_Tier_{i}", (x, y, z + height * scale), radius * scale, 0.48 * scale, builder.m["leaf_dark"], vertices=10, radius_top=0.02)
    for i in range(12):
        angle = i * 2.4
        height = (0.38 + (i % 4) * 0.16) * scale
        radius = (0.28 - (i % 4) * 0.045) * scale
        mat = builder.m["brass"] if i % 2 else builder.m["petal_red"]
        builder.ellipsoid(f"{name}_Ornament_{i}", (x + math.cos(angle) * radius, y + math.sin(angle) * radius, z + height), (0.035 * scale,) * 3, mat, segments=8, rings=4)
    builder.ellipsoid(f"{name}_Topper", (x, y, z + 1.22 * scale), (0.07 * scale,) * 3, builder.m["bulb"], segments=8, rings=4)


def gift(builder, name, location, dimensions, mat_key="paper_red"):
    x, y, z = location
    w, d, h = dimensions
    builder.box(f"{name}_Box", (x, y, z + h / 2), dimensions, builder.m[mat_key], bevel=0.015)
    builder.box(f"{name}_Ribbon_X", (x, y, z + h + 0.008), (w * 0.12, d * 1.01, 0.016), builder.m["brass"])
    builder.box(f"{name}_Ribbon_Y", (x, y, z + h + 0.009), (w * 1.01, d * 0.12, 0.018), builder.m["brass"])
    bow(builder, f"{name}_Bow", (x, y, z + h + 0.05), scale=min(w, d) * 0.8)


def framed_card(builder, name, location, size=(0.52, 0.68), art_key="paper_green"):
    x, y, z = location
    w, h = size
    builder.box(f"{name}_Frame", location, (w, 0.07, h), builder.m["oak"], bevel=0.015)
    builder.box(f"{name}_Paper", (x, y - 0.043, z), (w * 0.82, 0.018, h * 0.82), builder.m[art_key])
    builder.ellipsoid(f"{name}_Seal", (x, y - 0.06, z), (w * 0.12, 0.016, w * 0.12), builder.m["brass"], segments=8, rings=4)


def glazed_wall(builder, name, axis, fixed, start, end, openings=(), low_panel=False):
    """正交木框玻璃墙；openings 使用沿墙坐标，保留无门通道与上部玻璃。"""
    m = builder.m

    def piece(suffix, along, z, length, height, mat, thickness=0.10):
        if axis == "X":
            location, dimensions = (along, fixed, z), (length, thickness, height)
        else:
            location, dimensions = (fixed, along, z), (thickness, length, height)
        builder.box(f"{name}_{suffix}", location, dimensions, mat, bevel=0.006 if thickness > 0.05 else 0.0)

    spans = []
    cursor = start
    for opening_start, opening_end in openings:
        if cursor < opening_start:
            spans.append((cursor, opening_start, False))
        spans.append((opening_start, opening_end, True))
        cursor = opening_end
    if cursor < end:
        spans.append((cursor, end, False))

    post_positions = {start, end}
    for span_start, span_end, is_open in spans:
        length = span_end - span_start
        middle = (span_start + span_end) / 2
        post_positions.update((span_start, span_end))
        piece("Top_Rail", middle, 3.20, length, 0.11, m["wood_green"])
        if is_open:
            piece("Passage_Header", middle, 2.53, length, 0.12, m["wood_green"])
            piece("Transom_Glass", middle, 2.86, length - 0.08, 0.54, m["glass"], 0.025)
            continue
        bottom = 0.66 if low_panel else 0.18
        if low_panel:
            piece("Lower_Panel", middle, bottom / 2, length, bottom, m["wood_green"], 0.11)
        else:
            piece("Low_Curb", middle, 0.09, length, 0.18, m["wood_green"], 0.11)
        piece("Glass", middle, (bottom + 3.14) / 2, length - 0.08, 3.14 - bottom, m["glass"], 0.025)
        piece("Bottom_Rail", middle, bottom, length, 0.10, m["wood_green"])
        piece("Middle_Rail", middle, 1.72, length, 0.075, m["wood_green"])
        divisions = max(1, math.ceil(length / 1.35))
        for index in range(1, divisions):
            post_positions.add(span_start + length * index / divisions)
    for along in sorted(post_positions):
        if axis == "X":
            location = (along, fixed, 1.60)
        else:
            location = (fixed, along, 1.60)
        builder.box(f"{name}_Post", location, (0.11, 0.11, 3.20), m["wood_green"], bevel=0.008)
    for span_start, span_end, is_open in spans:
        length = span_end - span_start
        middle = (span_start + span_end) / 2
        z, height = (2.865, 0.67) if is_open else (1.60, 3.20)
        if axis == "X":
            location, dimensions = (middle, fixed, z), (length, 0.14, height)
        else:
            location, dimensions = (fixed, middle, z), (0.14, length, height)
        collision_box(builder, f"{name}_Collider", location, dimensions)


def build_greenhouse(builder):
    builder.use("10_ARCHITECTURE")
    m = builder.m
    # L 形花房：后段 13×3 米，左段 3×8 米；两段在内转角直接连通。
    builder.box("Glasshouse_Back_Foundation", (-1.5, 5.5, -0.06), (13.0, 3.0, 0.16), m["cream"], bevel=0.02)
    builder.box("Glasshouse_Left_Foundation", (-6.5, 0.0, -0.06), (3.0, 8.0, 0.16), m["cream"], bevel=0.02)
    for col in range(13):
        for row in range(4):
            builder.box(
                f"Glasshouse_Back_Stone_{col}_{row}",
                (-7.5 + col, 4.375 + row * 0.75, 0.035),
                (0.97, 0.72, 0.07),
                m["cream"] if (col + row) % 3 else m["ivory"],
                bevel=0.008,
            )
    for col in range(3):
        for row in range(8):
            builder.box(
                f"Glasshouse_Left_Stone_{col}_{row}",
                (-7.5 + col, -3.5 + row, 0.035),
                (0.97, 0.97, 0.07),
                m["cream"] if (col + row) % 3 else m["ivory"],
                bevel=0.008,
            )

    # 外围玻璃墙，以及与主店相邻的两面玻璃隔断。
    glazed_wall(builder, "Glasshouse_Outer_Left", "Y", -8.0, -4.0, 7.0)
    glazed_wall(builder, "Glasshouse_Outer_Back", "X", 7.0, -8.0, 5.0)
    glazed_wall(builder, "Glasshouse_Outer_Right", "Y", 5.0, 4.0, 7.0)
    glazed_wall(builder, "Glasshouse_Outer_Front", "X", -4.0, -8.0, -5.0)
    glazed_wall(builder, "Shop_Left_Glass_Divider", "Y", -5.0, -4.0, 4.0, openings=((1.9, 3.1),), low_panel=True)
    glazed_wall(builder, "Shop_Back_Glass_Divider", "X", 4.0, -5.0, 5.0, openings=((-4.55, -3.35),), low_panel=True)

    # 两段双坡玻璃屋顶在内转角相接；屋顶与檐口可随剖面集合隐藏。
    builder.use("11_CUTAWAY")
    for y in (4.0, 7.0):
        builder.box("Glasshouse_Back_Eave", (-1.5, y, 3.20), (13.0, 0.12, 0.12), m["wood_green"])
    for x in (-8.0, -5.0):
        builder.box("Glasshouse_Left_Eave", (x, 0.0, 3.20), (0.12, 8.0, 0.12), m["wood_green"])
    builder.box("Glasshouse_Back_Ridge", (-1.5, 5.5, 4.05), (13.0, 0.12, 0.12), m["wood_green"])
    builder.box("Glasshouse_Left_Ridge", (-6.5, 0.0, 4.05), (0.12, 8.0, 0.12), m["wood_green"])
    angle = math.atan2(0.85, 1.5)
    slope = math.sqrt(1.5**2 + 0.85**2)
    builder.box("Glasshouse_Back_Roof_Inner", (-1.5, 4.75, 3.625), (13.0, slope, 0.025), m["glass"], rotation=(angle, 0, 0))
    builder.box("Glasshouse_Back_Roof_Outer", (-1.5, 6.25, 3.625), (13.0, slope, 0.025), m["glass"], rotation=(-angle, 0, 0))
    builder.box("Glasshouse_Left_Roof_Outer", (-7.25, 0.0, 3.625), (slope, 8.0, 0.025), m["glass"], rotation=(0, -angle, 0))
    builder.box("Glasshouse_Left_Roof_Inner", (-5.75, 0.0, 3.625), (slope, 8.0, 0.025), m["glass"], rotation=(0, angle, 0))
    for x in (-8.0, -6.5, -5.0, -3.5, -2.0, -0.5, 1.0, 2.5, 4.0, 5.0):
        builder.beam("Glasshouse_Back_Rafter_Inner", (x, 4.0, 3.2), (x, 5.5, 4.05), 0.09, m["wood_green"])
        builder.beam("Glasshouse_Back_Rafter_Outer", (x, 5.5, 4.05), (x, 7.0, 3.2), 0.09, m["wood_green"])
    for y in (-4.0, -2.5, -1.0, 0.5, 2.0, 3.5, 4.0):
        builder.beam("Glasshouse_Left_Rafter_Outer", (-8.0, y, 3.2), (-6.5, y, 4.05), 0.09, m["wood_green"])
        builder.beam("Glasshouse_Left_Rafter_Inner", (-6.5, y, 4.05), (-5.0, y, 3.2), 0.09, m["wood_green"])
    builder.box("Glasshouse_Back_Thin_Snow", (-1.5, 5.5, 4.11), (13.0, 0.18, 0.06), m["snow"], bevel=0.02)
    builder.box("Glasshouse_Left_Thin_Snow", (-6.5, 0.0, 4.11), (0.18, 8.0, 0.06), m["snow"], bevel=0.02)

    builder.use("20_FURNITURE")
    table(builder, "Glasshouse_Back_Propagation_Table", 0.65, 6.35, 7.30, 0.80, 0.90, m["oak"])
    table(builder, "Glasshouse_Corner_Potting_Table", -6.55, 6.10, 1.80, 0.75, 0.90, m["oak"])
    for z in (0.45, 1.15):
        builder.box("Glasshouse_Left_Rack_Shelf", (-7.48, 0.20, z), (0.72, 6.20, 0.12), m["oak"], bevel=0.015)
    for x in (-7.76, -7.20):
        for y in (-2.75, 3.15):
            builder.box("Glasshouse_Left_Rack_Post", (x, y, 0.78), (0.10, 0.10, 1.55), m["walnut"], bevel=0.008)
    stool(builder, "Glasshouse_Low_Stool", -6.10, 5.20, height=0.48, mat=m["oak"])

    builder.use("40_PLANTS")
    for i in range(11):
        potted_plant(
            builder,
            f"Glasshouse_Back_Bench_Plant_{i}",
            (-2.60 + i * 0.65, 6.35, 0.99),
            scale=0.54 + 0.06 * (i % 3),
            species="foliage" if i % 3 else "rose",
        )
    for tier, z in enumerate((0.52, 1.22)):
        for i in range(8):
            potted_plant(
                builder,
                f"Glasshouse_Left_Rack_Plant_{tier}_{i}",
                (-7.48, -2.40 + i * 0.75, z),
                scale=0.48 + 0.04 * (i % 2),
                species="foliage" if (i + tier) % 3 else "poinsettia",
            )
    for i in range(3):
        potted_plant(builder, f"Glasshouse_Corner_Cutting_{i}", (-7.05 + i * 0.50, 6.10, 0.99), scale=0.48, species="foliage")
    potted_plant(builder, "Glasshouse_Left_Floor_Plant", (-7.25, -3.35, 0.08), scale=1.10, species="foliage")

    builder.use("30_PROPS")
    # 左通道入口的浇水壶； apron 由主店道具区放在两条通道之间。
    builder.cylinder("Watering_Can_Body", (-5.65, 2.72, 0.30), 0.22, 0.42, m["sage"], vertices=12, radius_top=0.19)
    builder.beam("Watering_Can_Spout", (-5.48, 2.72, 0.28), (-5.18, 2.72, 0.53), 0.075, m["sage"])
    builder.tube("Watering_Can_Handle", [(-5.82, 2.72, 0.44), (-6.00, 2.72, 0.52), (-6.06, 2.72, 0.27), (-5.84, 2.72, 0.18)], 0.025, m["sage"])

    builder.use("50_CHRISTMAS")
    garland(builder, "Glasshouse_Back_Ridge_Garland", [(-7.8, 5.5, 3.98), (-3.5, 5.5, 3.88), (1.0, 5.5, 3.88), (4.8, 5.5, 3.98)])
    garland(builder, "Glasshouse_Left_Ridge_Garland", [(-6.5, -3.8, 3.98), (-6.5, 0.0, 3.88), (-6.5, 3.8, 3.98)])


def build_flower_shop_sample(lighting="day"):
    builder = SceneBuilder("flower_shop")
    m = builder.m
    # 后墙书架每层留两个位置给盆栽，书与罐子会跳过这些索引。
    shelf_plant_slots = {0: (4, 10), 1: (2, 8), 2: (6, 11)}

    builder.use("10_ARCHITECTURE")
    builder.box("Shop_Floor_Base", (0, 0, -0.13), (10, 8, 0.26), m["walnut"])
    floor_mats = [m["walnut"], m["oak"], m["walnut"], m["oak"], m["wood_green"], m["wood_red"]]
    for row in range(20):
        for col in range(5):
            # 少量褪色漆木板呼应参考图，但主地板仍以深木色为主。
            mat = floor_mats[RNG.randrange(4)] if RNG.random() > 0.08 else floor_mats[RNG.randrange(4, 6)]
            builder.box(f"Floor_Plank_{row:02d}_{col}", (-4 + col * 2, -3.8 + row * 0.4, 0.025), (1.97, 0.38, 0.05), mat, bevel=0.006)
    # 后墙与左墙的墨绿玻璃隔断、双通道由 build_greenhouse 一并生成。
    # 包装区局部拼花抬高 3 厘米，与主店错缝木地板形成清楚分区。
    for row in range(7):
        for col in range(5):
            builder.box(
                f"Wrapping_Parquet_{row}_{col}",
                (-4.15 + col * 0.40, -1.15 + row * 0.40, 0.067),
                (0.385, 0.385, 0.034),
                m["oak"] if (row + col) % 2 else m["walnut"],
                bevel=0.004,
                rotation=(0, 0, math.pi / 2 if row % 2 else 0),
            )
    builder.box("Shop_Door_Mat", (3.45, -3.42, 0.085), (1.35, 0.72, 0.05), m["forest"], bevel=0.025)
    # 临街立面、门及附属装饰归入可独立隐藏的剖面集合。
    builder.use("11_CUTAWAY")
    builder.box("Bay_Window_Base", (-1.55, -4.0, 0.48), (6.9, 0.22, 0.96), m["wood_green"], bevel=0.02)
    builder.box("Bay_Window_Sill", (-1.55, -4.10, 0.99), (7.1, 0.48, 0.13), m["oak"], bevel=0.025)
    builder.box("Bay_Window_Header", (-1.55, -4.0, 3.05), (6.9, 0.20, 0.22), m["wood_green"], bevel=0.015)
    for x in (-5.0, -3.25, -1.55, 0.15, 1.9):
        builder.box("Bay_Window_Mullion", (x, -4.0, 2.0), (0.11, 0.16, 2.05), m["wood_green"], bevel=0.008)
    for x in (-4.12, -2.40, -0.70, 1.02):
        builder.box("Bay_Window_Glass", (x, -3.99, 2.0), (1.58, 0.025, 1.92), m["glass"])
    builder.box("Bay_Window_Crossbar", (-1.55, -4.02, 2.15), (6.9, 0.12, 0.09), m["wood_green"])
    for x in (2.65, 4.25):
        builder.box("Shop_Door_Jamb", (x, -4.0, 1.55), (0.14, 0.20, 3.10), m["wood_green"], bevel=0.015)
    for z in (0.10, 3.02):
        builder.box("Shop_Door_Frame_Rail", (3.45, -4.0, z), (1.65, 0.20, 0.14), m["wood_green"], bevel=0.015)
    builder.box("Shop_Door_Glass", (3.45, -4.12, 1.92), (1.36, 0.035, 1.96), m["glass"])
    builder.box("Shop_Door_Lower_Panel", (3.45, -4.14, 0.49), (1.35, 0.08, 0.86), m["wood_red"], bevel=0.015)
    builder.cylinder("Shop_Door_Knob", (2.95, -4.25, 1.38), 0.06, 0.10, m["brass"], vertices=10, rotation=(math.pi / 2, 0, 0))
    builder.box("Shop_Sign_Board", (-1.55, -4.08, 3.36), (5.8, 0.14, 0.52), m["burgundy"], bevel=0.03)
    builder.text("Shop_Sign_Text", "NOEL & HOLLY  FLORIST", (-1.55, -4.17, 3.36), 0.31, m["ivory"])
    builder.box("Window_Snow", (-1.55, -4.16, 1.075), (6.9, 0.32, 0.055), m["snow"], bevel=0.02)
    build_greenhouse(builder)

    builder.use("20_FURNITURE")
    # 三层临街花架。
    for tier, (y, z, width) in enumerate(((-3.12, 0.40, 4.5), (-2.72, 0.80, 4.1), (-2.32, 1.20, 3.7))):
        builder.box(f"Flower_Stand_Shelf_{tier}", (-1.75, y, z), (width, 0.58, 0.12), m["oak"], bevel=0.018)
        for x in (-1.75 - width / 2 + 0.15, -1.75 + width / 2 - 0.15):
            builder.box(f"Flower_Stand_Leg_{tier}", (x, y, z / 2), (0.12, 0.45, z), m["walnut"], bevel=0.008)
    # 长边平行左墙，操作者与高凳位于包装桌右侧。
    table(builder, "Wrapping_Table", -3.45, 0.05, 1.15, 2.55, 1.0, m["oak"])
    builder.box("Wrapping_Table_Lower_Shelf", (-3.45, 0.05, 0.13), (0.90, 2.15, 0.10), m["walnut"], bevel=0.012)
    stool(builder, "Wrapping_High_Stool", -2.45, 0.10, height=0.72, mat=m["oak"])
    table(builder, "Shop_Counter", 2.9, -1.55, 2.85, 1.05, 1.10, m["walnut"])
    builder.box("Counter_Front_Panel", (2.9, -2.06, 0.64), (2.55, 0.08, 0.82), m["wood_red"], bevel=0.018)
    for x in (2.05, 2.90, 3.75):
        builder.box("Counter_Panel_Stile", (x, -2.12, 0.64), (0.07, 0.06, 0.78), m["brass"], bevel=0.005)
    builder.box("Counter_Button_Drawer", (3.10, -2.18, 0.83), (0.62, 0.30, 0.20), m["oak"], bevel=0.012)
    ring_pull(builder, "Counter_Drawer_Pull", (3.10, -2.405, 0.81), radius=0.045)
    # 后墙下封闭柜、中开放架、上部画框贺卡，构成全场最密的装饰墙。
    builder.box("Back_Cabinet_Body", (2.15, 3.52, 0.55), (4.75, 0.62, 1.05), m["wood_green"], bevel=0.018)
    collision_box(builder, "Back_Cabinet_Collider", (2.15, 3.52, 0.55), (4.75, 0.62, 1.05))
    builder.box("Back_Cabinet_Countertop", (2.15, 3.50, 1.10), (4.85, 0.72, 0.10), m["walnut"], bevel=0.018)
    for x in (0.40, 1.57, 2.74, 3.91):
        builder.box("Back_Cabinet_Door", (x, 3.18, 0.56), (1.05, 0.06, 0.80), m["wood_red"], bevel=0.012)
        ring_pull(builder, "Back_Cabinet_Pull", (x + 0.34, 3.065, 0.62), radius=0.040)
    for z in (1.35, 1.95, 2.55):
        builder.box("Back_Display_Shelf", (2.15, 3.56, z), (4.75, 0.65, 0.12), m["oak"], bevel=0.015)
    for x in (-0.15, 4.45):
        builder.box("Back_Display_Upright", (x, 3.62, 1.88), (0.14, 0.50, 2.55), m["walnut"], bevel=0.012)

    builder.use("40_PLANTS")
    for tier, (y, z, width) in enumerate(((-3.12, 0.47, 4.5), (-2.72, 0.87, 4.1), (-2.32, 1.27, 3.7))):
        count = 6 if tier == 0 else 5
        for i in range(count):
            x = -1.75 - width / 2 + 0.42 + i * (width - 0.84) / max(1, count - 1)
            species = ("poinsettia", "rose")[(i + tier) % 2] if tier < 2 else ("foliage", "foliage", "rose")[i % 3]
            potted_plant(builder, f"Display_{tier}_{i}", (x, y, z), scale=0.65 + 0.08 * ((i + tier) % 3), species=species)
    potted_plant(builder, "Door_Poinsettia", (4.55, -3.65, 0.06), scale=1.15, species="poinsettia")
    # 书架盆栽：嵌在书与玻璃罐之间，尺寸收小以免顶到上层板。
    for shelf, surface_z in enumerate((1.41, 2.01, 2.61)):
        for order, index in enumerate(shelf_plant_slots[shelf]):
            x = 0.10 + index * 0.31
            potted_plant(
                builder,
                f"Shelf_Plant_{shelf}_{order}",
                (x, 3.52, surface_z),
                scale=0.46,
                species=("foliage", "rose", "poinsettia")[(shelf + order) % 3],
            )

    builder.use("30_PROPS")
    # 包装桌后部取料、前左贺卡、中央留白、前右印章／印泥／剪刀。
    for i, key in enumerate(("paper_red", "paper_green")):
        builder.cylinder(f"Wrapping_Paper_Roll_{i}", (-3.45, 0.96 + i * 0.24, 1.22), 0.09, 0.82, m[key], vertices=12, rotation=(0, math.pi / 2, 0))
    for i, key in enumerate(("burgundy", "forest", "brass")):
        builder.cylinder(f"Ribbon_Spool_{i}", (-3.85 + i * 0.27, 0.66, 1.20), 0.105, 0.13, m[key], vertices=12)
        builder.cylinder(f"Ribbon_Spool_Core_{i}", (-3.85 + i * 0.27, 0.66, 1.20), 0.035, 0.15, m["paper"], vertices=10)
    for i, key in enumerate(("paper_red", "paper_green", "ivory")):
        builder.box(f"Card_Cover_Choice_{i}", (-3.77 + (i - 1) * 0.045, -0.72 + (i - 1) * 0.055, 1.095 + i * 0.006), (0.34, 0.40, 0.018), m[key], rotation=(0, 0, -0.24 + i * 0.24))
    builder.cylinder("Santa_Stamp_Base", (-3.10, -0.96, 1.14), 0.12, 0.09, m["brass"], vertices=12)
    builder.cylinder("Santa_Stamp_Handle", (-3.10, -0.96, 1.27), 0.055, 0.22, m["walnut"], vertices=10, radius_top=0.08)
    builder.box("Stamp_Ink_Pad", (-3.10, -0.62, 1.105), (0.25, 0.20, 0.035), m["iron"], bevel=0.015)
    for offset in (-0.055, 0.055):
        points = [(-3.17 + 0.052 * math.cos(i * math.tau / 12), -0.27 + offset + 0.065 * math.sin(i * math.tau / 12), 1.115) for i in range(12)]
        builder.tube("Scissors_Handle", points, 0.012, m["brass"], closed=True)
    for side in (-1, 1):
        builder.box("Scissors_Blade", (-3.02, -0.27 + side * 0.025, 1.115), (0.24, 0.025, 0.018), m["iron"], rotation=(0, 0, side * 0.18))
    # 柜台左收银、中央留白，右侧纽扣盒／小树／蜡烛。
    builder.box("Button_Tin", (3.10, -1.75, 1.24), (0.42, 0.28, 0.10), m["brass"], bevel=0.025)
    for i in range(7):
        builder.cylinder(f"Button_{i}", (2.96 + (i % 4) * 0.08, -1.81 + (i // 4) * 0.10, 1.30), 0.025, 0.014, m["burgundy"] if i % 2 else m["ivory"], vertices=10)
    builder.box("Cash_Register_Base", (1.85, -1.48, 1.32), (0.64, 0.50, 0.26), m["brass"], bevel=0.04)
    builder.box("Cash_Register_Keys", (1.85, -1.64, 1.50), (0.52, 0.30, 0.12), m["iron"], bevel=0.02, rotation=(0.18, 0, 0))
    for row in range(2):
        for col in range(4):
            builder.cylinder("Cash_Register_Key", (1.67 + col * 0.12, -1.73 + row * 0.13, 1.58), 0.025, 0.035, m["ivory"], vertices=8)
    # 八卷竖纸靠桌下后部，左前留废纸篮；麻绳挂左墙。
    for i in range(8):
        builder.cylinder(f"Stored_Paper_{i}", (-3.84 + (i % 4) * 0.25, 0.45 + (i // 4) * 0.34, 0.48), 0.10, 0.58, m["paper_red"] if i % 2 else m["paper_green"], vertices=10)
    builder.cylinder("Wrapping_Waste_Basket", (-3.82, -0.86, 0.34), 0.19, 0.48, m["iron"], vertices=12, radius_top=0.24)
    builder.box("Twine_Wall_Bracket", (-4.88, 0.0, 1.45), (0.16, 0.34, 0.08), m["oak"], bevel=0.008)
    builder.cylinder("Twine_Spool", (-4.76, 0.0, 1.45), 0.13, 0.20, m["paper"], vertices=12, rotation=(0, math.pi / 2, 0))
    # 围裙位于左通道与后通道之间的玻璃隔断木框旁。
    builder.box("Florist_Apron_Skirt", (-4.88, 3.53, 1.43), (0.055, 0.48, 0.68), m["forest"], bevel=0.015)
    builder.box("Florist_Apron_Bib", (-4.88, 3.53, 1.85), (0.055, 0.30, 0.28), m["forest"], bevel=0.012)
    builder.tube("Florist_Apron_Strap", [(-4.87, 3.38, 1.93), (-4.87, 3.53, 2.15), (-4.87, 3.68, 1.93)], 0.018, m["burgundy"])
    # 后墙架子上的书、纸卡、玻璃罐与包装杂物；盆栽位置已在函数开头预留。
    for shelf, z in enumerate((1.44, 2.04, 2.64)):
        for i in range(13):
            x = 0.10 + i * 0.31
            if i in shelf_plant_slots[shelf]:
                continue
            if (i + shelf) % 4 == 0:
                builder.cylinder(f"Display_Jar_{shelf}_{i}", (x, 3.52, z + 0.18), 0.105, 0.36, m["glass"], vertices=12)
                builder.cylinder(f"Display_Jar_Lid_{shelf}_{i}", (x, 3.52, z + 0.38), 0.11, 0.04, m["brass"], vertices=12)
            else:
                book(builder, f"Display_Book_{shelf}_{i}", (x, 3.52, z + 0.22), dimensions=(0.17, 0.34, 0.44 + 0.06 * (i % 3)), color_key=("paper_red", "paper_green", "forest")[i % 3])
    for i, (x, z) in enumerate(((0.2, 3.02), (1.15, 3.10), (2.15, 3.00), (3.25, 3.08), (4.15, 3.00))):
        framed_card(builder, f"Wall_Card_{i}", (x, 3.82, z), size=(0.56, 0.48 + 0.08 * (i % 2)), art_key=("paper_red", "paper_green", "paper")[i % 3])
    # 手写价目板与门铃随正前立面一起剖切隐藏。
    builder.use("11_CUTAWAY")
    builder.box("Price_Board", (4.48, -3.95, 2.45), (0.75, 0.10, 0.90), m["walnut"], bevel=0.02)
    builder.text("Price_Board_Text", "WINTER\nFLOWERS", (4.48, -4.02, 2.45), 0.15, m["ivory"])
    builder.ellipsoid("Door_Bell", (4.05, -4.18, 2.75), (0.09, 0.06, 0.08), m["brass"], segments=10, rings=5)
    builder.use("30_PROPS")
    candle(builder, "Counter_Candle", (4.02, -1.35, 1.20), height=0.32, light=True)

    builder.use("50_CHRISTMAS")
    mini_tree(builder, "Counter_Mini_Tree", (3.62, -1.45, 1.20), scale=0.50)
    builder.use("11_CUTAWAY")
    wreath(builder, "Front_Door_Wreath", (3.45, -4.23, 2.02), radius=0.43)
    garland(builder, "Bay_Window_Garland", [(-4.85, -4.18, 3.02), (-3.20, -4.22, 2.82), (-1.55, -4.24, 2.72), (0.15, -4.22, 2.82), (1.82, -4.18, 3.02)])
    builder.use("50_CHRISTMAS")
    garland(builder, "Wrapping_Table_Garland", [(-4.04, -1.12, 0.92), (-4.08, 0.05, 0.78), (-4.04, 1.20, 0.92)])
    # 左墙卡片线止于通道前，不横跨两个花房出入口。
    line = [(-4.72, -3.50, 3.12), (-4.75, -1.00, 2.85), (-4.72, 1.50, 3.12)]
    builder.tube("Christmas_Card_Line", line, 0.012, m["iron"])
    for i in range(10):
        y = -3.25 + i * 0.50
        z = 2.88 + 0.18 * abs(y + 1.0) / 2.5
        builder.box(f"Hanging_Card_{i}", (-4.68, y, z - 0.18), (0.025, 0.30, 0.36), m[("paper_red", "paper_green", "ivory")[i % 3]], rotation=(0.04 * ((i % 3) - 1), 0, 0))
        builder.cylinder(f"Card_Peg_{i}", (-4.65, y, z + 0.025), 0.018, 0.09, m["oak"], vertices=6, rotation=(0, math.pi / 2, 0))
    gift(builder, "Gift_A", (1.55, -0.25, 0.05), (0.65, 0.52, 0.46), "paper_red")
    gift(builder, "Gift_B", (2.05, 0.05, 0.05), (0.52, 0.48, 0.62), "paper_green")
    gift(builder, "Gift_C", (1.62, 0.18, 0.52), (0.42, 0.38, 0.32), "ivory")
    builder.use("11_CUTAWAY")
    for x in (-4.70, 1.60):
        bow(builder, "Window_Velvet_Bow", (x, -4.28, 2.72), scale=0.90)
    for i in range(7):
        builder.box(f"Window_Lower_Card_{i}", (-4.15 + i * 0.88, -4.25, 1.34), (0.30, 0.025, 0.38), m[("paper_red", "paper_green", "ivory")[i % 3]], bevel=0.006)

    builder.use("60_LIGHTS")
    pendant(builder, "Wrapping_Pendant", -3.35, 0.05, shade_z=2.65)
    pendant(builder, "Counter_Pendant", 2.90, -1.55, shade_z=2.65)
    wall_lamp(builder, "Glasshouse_Back_Wall_Lamp", (0.50, 6.93, 2.58), (0.50, 6.70, 2.46))
    wall_lamp(builder, "Glasshouse_Left_Wall_Lamp", (-7.93, 0.40, 2.58), (-7.70, 0.40, 2.46))
    builder.light("Day_Softbox", "AREA", (-1.0, -3.0, 10.0), "DCE8F0", 1700, 400, size=9.0, target=(-1.0, 1.0, 0))
    builder.light("Window_Warmth", "AREA", (-1.5, -3.4, 3.0), "FFD49A", 180, 520, size=4.0, target=(-1.5, 1.0, 0.8))
    builder.light("Wrapping_Lamp", "POINT", (-3.35, 0.05, 2.47), "FFD09A", 80, 190, size=0.35)
    builder.light("Counter_Lamp", "POINT", (2.90, -1.55, 2.47), "FFD09A", 60, 150, size=0.35)
    builder.light("Glasshouse_Back_Lamp", "POINT", (0.50, 6.55, 2.32), "FFD09A", 70, 180, size=0.40)
    builder.light("Glasshouse_Left_Lamp", "POINT", (-7.55, 0.40, 2.32), "FFD09A", 55, 145, size=0.40)
    builder.light("Christmas_Glow", "POINT", (-1.55, -2.8, 2.75), "FFC276", 35, 120, size=0.50)

    builder.use("70_CAMERAS")
    main_camera = builder.camera("Camera_Storefront_Cutaway", (15.0, -19.0, 15.0), (-1.30, 1.20, 1.10), 20.5)
    builder.camera("Camera_Wrapping_Detail", (2.0, -6.5, 6.5), (-3.40, 0.05, 1.0), 5.5)
    builder.camera("Camera_Glasshouse", (-13.0, 11.0, 10.0), (-4.20, 2.20, 1.20), 14.0)
    builder.scene.camera = main_camera
    set_lighting(builder.scene, lighting)
    builder.scene["implemented_scope"] = "L-shaped glasshouse, two open passages, refined furniture and props, pendant and wall fixtures, cutaway collection, simplified collisions"
    return builder.scene


def build_bakery_sample(lighting="day"):
    builder = SceneBuilder("bakery")
    m = builder.m

    def loaf(name, x, y, z, length=0.36, height=0.13, mat=None):
        """低模长面包：椭球主体＋三道割口。"""
        body_mat = mat or m["bread"]
        builder.ellipsoid(f"{name}_Body", (x, y, z + height / 2), (length / 2, height * 0.72, height / 2), body_mat, segments=12, rings=5)
        for i in range(3):
            builder.box(f"{name}_Slash_{i}", (x - 0.07 + i * 0.07, y, z + height * 0.92), (0.05, length * 0.42, 0.012), m["bread_dark"], rotation=(0, 0, 0.5))

    def baguette(name, x, y, z, length=0.5):
        builder.cylinder(f"{name}_Body", (x, y, z + 0.055), 0.052, length, m["bread"], vertices=10, radius_top=0.045, rotation=(0, math.pi / 2, 0))
        for i in range(4):
            builder.box(f"{name}_Slash_{i}", (x - length / 2 + 0.09 + i * 0.11, y, z + 0.10), (0.035, 0.11, 0.012), m["bread_dark"], rotation=(0.5, 0, 0))

    def pie(name, x, y, z, radius=0.12):
        builder.cylinder(f"{name}_Crust", (x, y, z + 0.03), radius, 0.06, m["bread"], vertices=12)
        for i in (-1, 0, 1):
            builder.box(f"{name}_Lattice_X_{i}", (x, y + i * radius * 0.45, z + 0.065), (radius * 1.7, 0.022, 0.012), m["bread_dark"])
            builder.box(f"{name}_Lattice_Y_{i}", (x + i * radius * 0.45, y, z + 0.068), (0.022, radius * 1.7, 0.012), m["bread_dark"])

    def tart(name, x, y, z, radius=0.09):
        builder.cylinder(f"{name}_Case", (x, y, z + 0.025), radius, 0.05, m["bread"], vertices=10)
        builder.cylinder(f"{name}_Jam", (x, y, z + 0.055), radius * 0.72, 0.02, m["jam"], vertices=10)

    def gingerbread(name, x, y, z):
        builder.box(f"{name}_Body", (x, y, z + 0.11), (0.10, 0.03, 0.20), m["ginger"], bevel=0.02)
        builder.box(f"{name}_Head", (x, y, z + 0.245), (0.085, 0.03, 0.085), m["ginger"], bevel=0.025)
        builder.box(f"{name}_Icing", (x, y - 0.02, z + 0.11), (0.055, 0.012, 0.09), m["filling"])

    def iron_chair(name, x, y, facing=1):
        builder.box(f"{name}_Seat", (x, y, 0.45), (0.42, 0.42, 0.05), m["iron"], bevel=0.02)
        builder.box(f"{name}_Back", (x, y - facing * 0.19, 0.68), (0.40, 0.05, 0.42), m["iron"], bevel=0.02)
        for dx in (-0.15, 0.15):
            for dy in (-0.15, 0.15):
                builder.box(f"{name}_Leg", (x + dx, y + dy, 0.225), (0.04, 0.04, 0.45), m["iron"])

    # ---------- 建筑 ----------
    builder.use("10_ARCHITECTURE")
    builder.box("Bakery_Floor_Base", (0, 0, -0.13), (11, 9, 0.26), m["walnut"])
    floor_mats = (m["oak"], m["walnut"], m["oak"], m["bread_dark"])
    for row in range(18):
        for col in range(6):
            builder.box(
                f"Bakery_Floor_Plank_{row:02d}_{col}",
                (-4.58 + col * 1.83, -4.275 + row * 0.5, 0.025),
                (1.80, 0.48, 0.05),
                floor_mats[(row * 3 + col) % 4],
                bevel=0.006,
            )
    builder.box("Back_Wall", (0, 4.5, 1.9), (11, 0.20, 3.8), m["cream"])
    builder.box("Back_Wainscot", (0, 4.36, 0.55), (11, 0.08, 1.10), m["wood_green"], bevel=0.01)
    builder.box("Back_Rail", (0, 4.32, 1.12), (11, 0.10, 0.10), m["oak"], bevel=0.008)
    builder.box("Left_Wall", (-5.5, 0, 1.9), (0.20, 9, 3.8), m["cream"])
    builder.box("Left_Wainscot", (-5.36, 0, 0.55), (0.08, 9, 1.10), m["wood_green"], bevel=0.01)
    builder.box("Left_Rail", (-5.32, 0, 1.12), (0.10, 9, 0.10), m["oak"], bevel=0.008)
    # 后墙小高窗，位于砖炉右侧。
    builder.box("Back_Window_Frame", (1.40, 4.40, 2.68), (1.10, 0.12, 1.10), m["wood_green"], bevel=0.012)
    builder.box("Back_Window_Glass", (1.40, 4.36, 2.68), (0.94, 0.03, 0.94), m["glass"])
    builder.box("Back_Window_Mullion_V", (1.40, 4.34, 2.68), (0.06, 0.04, 0.94), m["wood_green"])
    builder.box("Back_Window_Mullion_H", (1.40, 4.34, 2.68), (0.94, 0.04, 0.06), m["wood_green"])
    builder.box("Back_Window_Sill", (1.40, 4.28, 2.10), (1.24, 0.24, 0.10), m["oak"], bevel=0.015)

    # 营业区与后厨之间的隔断：宽门洞＋半高传递台。
    # 高隔断收进剖切集合，默认隐藏；半高传递台保留在常规集合里，仍能读出分区。
    builder.use("11_CUTAWAY")
    builder.box("Kitchen_Partition_Left", (-3.25, 1.0, 1.9), (4.50, 0.18, 3.8), m["cream"])
    builder.box("Kitchen_Partition_Left_Wainscot", (-3.25, 0.92, 0.55), (4.50, 0.08, 1.10), m["wood_green"], bevel=0.01)
    builder.box("Kitchen_Partition_Right", (4.25, 1.0, 1.9), (2.50, 0.18, 3.8), m["cream"])
    builder.box("Kitchen_Partition_Right_Wainscot", (4.25, 0.92, 0.55), (2.50, 0.08, 1.10), m["wood_green"], bevel=0.01)
    builder.box("Kitchen_Opening_Header", (-0.20, 1.0, 3.10), (1.60, 0.18, 1.40), m["cream"])
    builder.box("Kitchen_Opening_Trim", (-0.20, 0.90, 2.44), (1.72, 0.10, 0.12), m["oak"], bevel=0.008)
    builder.use("10_ARCHITECTURE")
    builder.box("Pass_Through_Base", (1.80, 1.0, 0.525), (2.40, 0.50, 1.05), m["wood_green"], bevel=0.02)
    builder.box("Pass_Through_Top", (1.80, 1.0, 1.11), (2.52, 0.68, 0.12), m["oak"], bevel=0.018)
    for x in (0.62, 1.80, 2.98):
        builder.box("Pass_Through_Post", (x, 0.72, 0.60), (0.08, 0.06, 0.90), m["wood_red"], bevel=0.006)

    # ---------- 正立面与店门（保持可见，便于读门店外观） ----------
    builder.use("10_ARCHITECTURE")
    builder.box("Bay_Window_Base", (-2.90, -4.5, 0.475), (4.00, 0.24, 0.95), m["wood_green"], bevel=0.02)
    builder.box("Bay_Window_Sill", (-2.90, -4.60, 1.02), (4.20, 0.48, 0.13), m["oak"], bevel=0.025)
    builder.box("Bay_Window_Header", (-2.90, -4.5, 3.06), (4.00, 0.22, 0.22), m["wood_green"], bevel=0.015)
    for x in (-4.90, -3.90, -2.90, -1.90, -0.90):
        builder.box("Bay_Window_Mullion", (x, -4.5, 2.04), (0.10, 0.18, 2.06), m["wood_green"], bevel=0.008)
    builder.box("Bay_Window_Crossbar", (-2.90, -4.52, 2.10), (4.00, 0.12, 0.08), m["wood_green"])
    for x in (-4.40, -3.40, -2.40, -1.40):
        builder.box("Bay_Window_Glass", (x, -4.49, 2.04), (0.96, 0.025, 1.96), m["glass"])
    builder.box("Window_Snow", (-2.90, -4.66, 1.09), (4.00, 0.30, 0.05), m["snow"], bevel=0.02)
    for x in (2.78, 4.42):
        builder.box("Shop_Door_Jamb", (x, -4.5, 1.55), (0.14, 0.20, 3.10), m["wood_green"], bevel=0.015)
    for z in (0.10, 3.02):
        builder.box("Shop_Door_Rail", (3.60, -4.5, z), (1.64, 0.20, 0.14), m["wood_green"], bevel=0.015)
    builder.box("Shop_Door_Glass", (3.60, -4.62, 1.92), (1.34, 0.035, 1.96), m["glass"])
    builder.box("Shop_Door_Lower_Panel", (3.60, -4.64, 0.49), (1.34, 0.08, 0.86), m["wood_red"], bevel=0.015)
    builder.cylinder("Shop_Door_Knob", (3.10, -4.75, 1.32), 0.06, 0.10, m["brass"], vertices=10, rotation=(math.pi / 2, 0, 0))
    builder.box("Shop_Sign_Board", (-2.90, -4.58, 3.42), (4.60, 0.14, 0.50), m["burgundy"], bevel=0.03)
    builder.text("Shop_Sign_Text", "HANK'S BAKERY", (-2.90, -4.68, 3.42), 0.30, m["ivory"])
    # 右侧墙体与后厨木窗随剖面一起隐藏。
    builder.use("11_CUTAWAY")
    builder.box("Right_Wall", (5.5, 0, 1.9), (0.20, 9, 3.8), m["cream"])
    builder.box("Right_Wall_Window_Frame", (5.38, 2.60, 1.95), (0.14, 1.20, 1.20), m["wood_green"], bevel=0.012)
    builder.box("Right_Wall_Window_Glass", (5.34, 2.60, 1.95), (0.03, 1.04, 1.04), m["glass"])
    builder.box("Right_Wall_Window_Mullion", (5.32, 2.60, 1.95), (0.04, 0.06, 1.04), m["wood_green"])

    # ---------- 砖炉与烟囱 ----------
    builder.use("10_ARCHITECTURE")
    builder.box("Oven_Plinth", (-4.00, 3.45, 0.14), (2.50, 1.85, 0.28), m["coal"], bevel=0.02)
    builder.box("Oven_Body", (-4.00, 3.45, 1.255), (2.30, 1.65, 1.95), m["brick"], bevel=0.03)
    for row in range(6):
        for col in range(6):
            x = -4.98 + col * 0.39
            z = 0.44 + row * 0.31
            if abs(x + 4.0) < 0.72 and z < 1.30:
                continue
            builder.box(
                f"Oven_Brick_{row}_{col}",
                (x, 2.60, z),
                (0.36, 0.06, 0.26),
                m["brick"] if (row + col) % 3 else m["bread_dark"],
                bevel=0.008,
            )
    builder.box("Oven_Mouth", (-4.00, 2.56, 0.86), (1.24, 0.10, 0.82), m["coal"])
    for i in range(9):
        angle = math.pi * i / 8
        builder.box(
            "Oven_Arch_Brick",
            (-4.00 + 0.66 * math.cos(angle), 2.55, 1.28 + 0.60 * math.sin(angle)),
            (0.22, 0.08, 0.13),
            m["brick"],
            bevel=0.006,
            rotation=(0, angle, 0),
        )
    builder.ellipsoid("Oven_Fire_A", (-4.00, 2.62, 0.62), (0.30, 0.05, 0.16), m["flame"], segments=10, rings=5)
    builder.ellipsoid("Oven_Fire_B", (-4.10, 2.62, 0.58), (0.16, 0.04, 0.10), m["flame"], segments=8, rings=4)
    builder.box("Oven_Hearth", (-4.00, 2.34, 0.06), (2.60, 0.52, 0.12), m["oak"], bevel=0.015)
    builder.box("Oven_Chimney", (-4.00, 4.02, 3.05), (0.78, 0.78, 1.50), m["brick"], bevel=0.02)
    builder.box("Oven_Chimney_Cap", (-4.00, 4.02, 3.84), (0.92, 0.92, 0.10), m["iron"], bevel=0.015)

    # ---------- 右侧直梯与顶部封口 ----------
    for i in range(8):
        height = (i + 1) * 0.325
        builder.box(f"Stair_Step_{i}", (4.40, 1.45 + i * 0.40, height / 2), (1.35, 0.40, height), m["oak"], bevel=0.01)
    builder.box("Stair_Stringer", (3.74, 2.85, 1.10), (0.10, 3.30, 2.20), m["walnut"], bevel=0.012)
    for i in range(5):
        builder.box("Stair_Baluster", (3.74, 1.55 + i * 0.62, 1.62 + i * 0.30), (0.06, 0.06, 0.62), m["oak"])
    builder.beam("Stair_Handrail", (3.74, 1.45, 1.95), (3.74, 3.95, 3.60), 0.09, m["oak"])
    builder.box("Stair_Opening_Dark", (4.40, 4.10, 3.15), (1.35, 0.70, 0.60), m["coal"])
    collision_box(builder, "Stair_Collider", (4.40, 2.65, 1.10), (1.35, 3.20, 2.20))

    # ---------- 家具 ----------
    builder.use("20_FURNITURE")
    table(builder, "Kneading_Table", -0.45, 1.95, 4.20, 1.25, 0.92, m["oak"])
    builder.box("Kneading_Lower_Shelf", (-0.45, 1.95, 0.30), (3.80, 1.00, 0.10), m["walnut"], bevel=0.012)
    table(builder, "Cooling_Table", -0.65, 3.55, 1.35, 0.70, 0.88, m["oak"])
    for z in (0.55, 1.25, 1.95):
        builder.box("Tray_Rack_Shelf", (-2.15, 3.55, z), (0.85, 0.65, 0.10), m["oak"], bevel=0.012)
    for x in (-2.54, -1.76):
        for y in (3.25, 3.85):
            builder.box("Tray_Rack_Post", (x, y, 0.98), (0.07, 0.07, 1.96), m["walnut"], bevel=0.006)
    collision_box(builder, "Tray_Rack_Collider", (-2.15, 3.55, 0.98), (0.85, 0.65, 1.96))
    table(builder, "Cashier_Counter", 3.75, -2.80, 2.00, 0.90, 1.05, m["walnut"])
    builder.box("Cashier_Front_Panel", (3.75, -3.24, 0.62), (1.80, 0.08, 0.80), m["wood_red"], bevel=0.018)
    for x in (3.00, 3.75, 4.50):
        builder.box("Cashier_Panel_Stile", (x, -3.29, 0.62), (0.06, 0.06, 0.76), m["brass"], bevel=0.005)
    stool(builder, "Baker_Stool", 3.75, -1.85, height=0.68, mat=m["oak"])
    # 玻璃展示柜：木底座＋三面玻璃＋店员侧推拉门。
    builder.box("Case_Plinth", (-3.35, -2.80, 0.225), (3.40, 1.00, 0.45), m["wood_green"], bevel=0.02)
    builder.box("Case_Front_Glass", (-3.35, -3.29, 0.925), (3.30, 0.03, 0.92), m["glass"])
    builder.box("Case_Left_Glass", (-5.03, -2.80, 0.925), (0.03, 0.96, 0.92), m["glass"])
    builder.box("Case_Right_Glass", (-1.67, -2.80, 0.925), (0.03, 0.96, 0.92), m["glass"])
    builder.box("Case_Rear_Door", (-3.35, -2.32, 0.925), (3.24, 0.03, 0.92), m["glass"])
    for z, label in ((0.46, "Bottom"), (0.80, "Middle"), (1.12, "Top")):
        builder.box(f"Case_Shelf_{label}", (-3.35, -2.80, z), (3.26, 0.94, 0.05), m["oak"], bevel=0.008)
    builder.box("Case_Top", (-3.35, -2.80, 1.42), (3.46, 1.08, 0.08), m["oak"], bevel=0.015)
    for x in (-5.03, -1.67):
        for y in (-3.29, -2.31):
            builder.box("Case_Corner_Post", (x, y, 0.925), (0.06, 0.06, 1.00), m["wood_green"], bevel=0.005)
    collision_box(builder, "Display_Case_Collider", (-3.35, -2.80, 0.75), (3.40, 1.00, 1.50))

    # ---------- 柜内食品 ----------
    builder.use("30_PROPS")
    for i in range(6):
        loaf(f"Case_Loaf_{i}", -4.72 + i * 0.55, -2.86, 0.49, length=0.40, height=0.14)
    baguette("Case_Baguette_0", -2.55, -2.92, 0.49)
    baguette("Case_Baguette_1", -2.55, -2.72, 0.49)
    for i in range(4):
        pie(f"Case_Pie_{i}", -4.60 + i * 0.78, -2.86, 0.825)
    for i in range(3):
        tart(f"Case_Tart_{i}", -2.35 + i * 0.34, -2.72, 0.825)
    for i in range(3):
        gingerbread(f"Case_Ginger_{i}", -4.55 + i * 0.34, -2.86, 1.145)
    for i in range(3):
        builder.cylinder(f"Case_Cookie_Stack_{i}_{0}", (-3.40 + i * 0.34, -2.86, 1.165), 0.09, 0.03, m["ginger"], vertices=10)
        builder.cylinder(f"Case_Cookie_Stack_{i}_{1}", (-3.40 + i * 0.34, -2.86, 1.195), 0.085, 0.03, m["ginger"], vertices=10)
    for i in range(2):
        x = -2.30 + i * 0.42
        builder.cylinder(f"Case_Cake_{i}_Base", (x, -2.80, 1.19), 0.15, 0.14, m["chocolate"], vertices=12)
        builder.cylinder(f"Case_Cake_{i}_Cream", (x, -2.80, 1.28), 0.15, 0.05, m["filling"], vertices=12)
        builder.ellipsoid(f"Case_Cake_{i}_Berry", (x, -2.80, 1.33), (0.035, 0.035, 0.03), m["jam"], segments=8, rings=4)

    # 揉面台四区：分面、压扁、烤盘、待入炉。
    builder.ellipsoid("Dough_Ball_A", (-2.10, 1.95, 1.00), (0.16, 0.16, 0.12), m["filling"], segments=12, rings=5)
    builder.ellipsoid("Dough_Ball_B", (-2.32, 2.10, 0.99), (0.12, 0.12, 0.09), m["filling"], segments=10, rings=4)
    builder.box("Dough_Flour_Patch", (-2.20, 1.78, 0.925), (0.55, 0.35, 0.012), m["ivory"], bevel=0.005)
    builder.cylinder("Dough_Flat", (-1.00, 1.95, 0.94), 0.20, 0.035, m["filling"], vertices=14)
    builder.cylinder("Rolling_Pin", (-1.00, 2.12, 0.985), 0.045, 0.52, m["oak"], vertices=10, rotation=(0, math.pi / 2, 0))
    for side in (-1, 1):
        builder.cylinder("Rolling_Pin_Handle", (-1.00 + side * 0.30, 2.12, 0.985), 0.035, 0.12, m["walnut"], vertices=8, rotation=(0, math.pi / 2, 0))
    builder.box("Tray_Zone_Pan", (0.15, 1.95, 0.945), (0.80, 0.52, 0.05), m["iron"], bevel=0.01)
    for i in range(4):
        builder.cylinder(f"Tray_Zone_Dough_{i}", (-0.10 + (i % 2) * 0.28, 1.82 + (i // 2) * 0.26, 0.98), 0.075, 0.035, m["filling"], vertices=10)
    builder.box("Waiting_Pan_Stack_0", (1.20, 1.95, 0.945), (0.80, 0.52, 0.05), m["iron"], bevel=0.01)
    builder.box("Waiting_Pan_Stack_1", (1.20, 1.95, 1.00), (0.80, 0.52, 0.05), m["iron"], bevel=0.01)
    builder.box("Waiting_Tray_Empty", (1.20, 1.60, 0.94), (0.60, 0.40, 0.04), m["bread_dark"], bevel=0.008)

    # 烤盘架与冷却桌。
    for shelf, z in enumerate((0.62, 1.32, 2.02)):
        for i in range(2):
            builder.box(f"Rack_Tray_{shelf}_{i}", (-2.36 + i * 0.42, 3.55, z), (0.38, 0.58, 0.035), m["iron"], bevel=0.006)
    for i in range(4):
        loaf(f"Cooling_Loaf_{i}", -1.15 + i * 0.34, 3.55, 0.90, length=0.30, height=0.11)
    for i in range(4):
        builder.cylinder(f"Cooling_Plate_{i}", (-1.15 + i * 0.34, 3.40, 0.34), 0.16, 0.03, m["ivory"], vertices=12)

    # 面粉袋、果酱罐、楼梯下的纸箱与棉花。
    for i in range(2):
        builder.cylinder(f"Flour_Sack_{i}", (-5.10, 2.55 + i * 0.52, 0.30), 0.26, 0.60, m["paper"], vertices=12, radius_top=0.20)
        builder.box(f"Flour_Sack_Label_{i}", (-5.10, 2.55 + i * 0.52, 0.42), (0.22, 0.22, 0.14), m["paper_red"], rotation=(0, 0, math.pi / 4))
    for z in (1.55, 1.95):
        builder.box("Jam_Shelf", (-0.60, 4.32, z), (1.40, 0.26, 0.08), m["oak"], bevel=0.01)
    for shelf, z in enumerate((1.63, 2.03)):
        for i in range(4):
            builder.cylinder(f"Jam_Jar_{shelf}_{i}", (-1.10 + i * 0.35, 4.32, z + 0.09), 0.075, 0.18, m["jam"], vertices=10)
            builder.cylinder(f"Jam_Jar_Lid_{shelf}_{i}", (-1.10 + i * 0.35, 4.32, z + 0.19), 0.078, 0.03, m["brass"], vertices=10)
    for i in range(3):
        builder.box(f"Under_Stair_Box_{i}", (4.10 - (i % 2) * 0.55, 2.00 + i * 0.42, 0.28 + (i // 2) * 0.42), (0.55, 0.45, 0.42), m["paper"], bevel=0.01)
        builder.box(f"Under_Stair_Box_Tape_{i}", (4.10 - (i % 2) * 0.55, 2.00 + i * 0.42, 0.28 + (i // 2) * 0.42), (0.57, 0.06, 0.06), m["paper_red"])
    builder.ellipsoid("Cotton_Bale_A", (2.10, 4.05, 0.34), (0.42, 0.30, 0.30), m["ivory"], segments=12, rings=5)
    builder.ellipsoid("Cotton_Bale_B", (2.72, 4.12, 0.32), (0.34, 0.26, 0.26), m["snow"], segments=12, rings=5)

    # 收银台物品：天平、收银机、纸袋。
    builder.box("Cashier_Register_Base", (4.45, -2.80, 1.20), (0.46, 0.42, 0.24), m["brass"], bevel=0.035)
    builder.box("Cashier_Register_Keys", (4.45, -2.95, 1.36), (0.38, 0.26, 0.10), m["iron"], bevel=0.015, rotation=(0.18, 0, 0))
    for row in range(2):
        for col in range(3):
            builder.cylinder("Cashier_Key", (4.33 + col * 0.11, -3.02 + row * 0.11, 1.42), 0.022, 0.03, m["ivory"], vertices=8)
    builder.cylinder("Balance_Scale_Base", (3.15, -2.58, 1.11), 0.14, 0.06, m["brass"], vertices=12)
    builder.cylinder("Balance_Scale_Post", (3.15, -2.58, 1.28), 0.022, 0.30, m["brass"], vertices=8)
    builder.beam("Balance_Scale_Beam", (3.00, -2.58, 1.42), (3.30, -2.58, 1.42), 0.03, m["brass"])
    for side in (-1, 1):
        builder.cylinder("Balance_Scale_Pan", (3.15 + side * 0.16, -2.58, 1.34), 0.09, 0.025, m["brass"], vertices=12)
    builder.box("Paper_Bag_Stack", (3.62, -3.02, 1.10), (0.28, 0.16, 0.10), m["paper"], bevel=0.01)
    builder.box("Paper_Bag_Stack_Top", (3.62, -3.02, 1.17), (0.26, 0.15, 0.06), m["paper"], bevel=0.008, rotation=(0, 0, 0.12))

    # ---------- 室外座位 ----------
    builder.use("10_ARCHITECTURE")
    builder.box("Outdoor_Terrace", (0, -5.35, -0.06), (8.0, 2.6, 0.12), m["cream"], bevel=0.02)
    builder.use("20_FURNITURE")
    for table_index, tx in enumerate((-3.50, 0.0)):
        builder.cylinder(f"Outdoor_Table_{table_index}_Top", (tx, -5.80, 0.74), 0.55, 0.07, m["oak"], vertices=16)
        builder.cylinder(f"Outdoor_Table_{table_index}_Post", (tx, -5.80, 0.36), 0.07, 0.72, m["iron"], vertices=10)
        builder.cylinder(f"Outdoor_Table_{table_index}_Foot", (tx, -5.80, 0.04), 0.28, 0.06, m["iron"], vertices=12)
        iron_chair(f"Outdoor_Chair_{table_index}_L", tx - 0.92, -5.80, facing=1)
        iron_chair(f"Outdoor_Chair_{table_index}_R", tx + 0.92, -5.80, facing=-1)

    # ---------- 圣诞装饰 ----------
    builder.use("50_CHRISTMAS")
    wreath(builder, "Front_Door_Wreath", (3.60, -4.73, 2.02), radius=0.42)
    garland(builder, "Bay_Window_Garland", [(-4.85, -4.68, 3.00), (-3.40, -4.72, 2.80), (-2.90, -4.74, 2.70), (-2.40, -4.72, 2.80), (-0.95, -4.68, 3.00)])
    for x in (-4.70, -1.10):
        bow(builder, "Window_Velvet_Bow", (x, -4.78, 2.72), scale=0.85)
    for i in range(5):
        candle(builder, f"Window_Candle_{i}", (-4.20 + i * 0.78, -4.58, 1.10), height=0.26, radius=0.05, light=False)
    builder.use("50_CHRISTMAS")
    mini_tree(builder, "Counter_Mini_Tree", (4.20, -2.55, 1.11), scale=0.42)
    garland(builder, "Case_Top_Garland", [(-4.90, -2.80, 1.47), (-3.35, -2.84, 1.40), (-1.80, -2.80, 1.47)])
    for i in range(6):
        builder.box(f"Case_Label_Card_{i}", (-4.80 + i * 0.62, -3.30, 0.52), (0.24, 0.02, 0.16), m[("paper_red", "paper_green", "ivory")[i % 3]], bevel=0.004)
    # 窗外远处只放一小片雪堆和两棵剪影松，避免空景。
    builder.use("40_PLANTS")
    potted_plant(builder, "Door_Planter", (4.95, -4.10, 0.06), scale=1.00, species="poinsettia")
    potted_plant(builder, "Window_Planter", (-5.05, -4.10, 0.06), scale=0.95, species="foliage")

    # ---------- 灯光 ----------
    builder.use("60_LIGHTS")
    pendant(builder, "Kneading_Pendant", -0.45, 1.95, shade_z=2.70, ceiling_z=3.75)
    pendant(builder, "Counter_Pendant", 3.75, -2.80, shade_z=2.70, ceiling_z=3.75)
    builder.light("Oven_Fire_Glow", "POINT", (-4.00, 2.35, 0.95), "FFB05A", 70, 165, size=0.55)
    builder.light("Day_Softbox", "AREA", (-1.0, -3.0, 10.0), "E6EEF4", 1600, 380, size=9.0, target=(-0.5, 1.2, 0))
    builder.light("Window_Warmth", "AREA", (-2.9, -3.4, 3.0), "FFD8A6", 170, 500, size=4.2, target=(-2.9, 0.6, 0.9))
    builder.light("Kitchen_Fill", "AREA", (0.5, 3.2, 3.4), "FFE3BC", 120, 320, size=3.0, target=(0.0, 2.0, 0.9))

    # ---------- 相机 ----------
    builder.use("70_CAMERAS")
    main_camera = builder.camera("Camera_Bakery_Cutaway", (16.5, -20.0, 14.5), (-0.20, 0.90, 1.10), 21.5)
    builder.camera("Camera_Oven_Detail", (5.0, -5.5, 5.2), (-3.90, 3.10, 1.20), 8.0)
    builder.camera("Camera_Kneading_Detail", (2.2, -2.6, 6.2), (-0.35, 1.95, 1.00), 6.2)
    builder.camera("Camera_Exterior", (11.0, -16.0, 7.0), (0.0, -4.40, 1.10), 15.0)
    builder.scene.camera = main_camera

    # 剖切集合默认隐藏：去掉挡视线的右墙与高隔断，保留可切换的门店外观。
    cutaway = builder.collections["11_CUTAWAY"]
    cutaway.hide_viewport = True
    cutaway.hide_render = True

    set_lighting(builder.scene, lighting)
    builder.scene["implemented_scope"] = "Shop front with display case, cashier, four-zone kneading table, brick oven, tray rack, cooling table, stairs, outdoor seating, Christmas dressing"
    return builder.scene


def set_lighting(scene, mode):
    if mode not in ("day", "night"):
        raise ValueError("lighting must be 'day' or 'night'")
    for obj in scene.objects:
        if obj.type == "LIGHT":
            obj.data.energy = obj[f"{mode}_energy"]
    background = find_node(scene.world, "ShaderNodeBackground")
    if background is not None:
        if mode == "day":
            set_socket(background, ("Color",), srgb("AEBFCC"))
            set_socket(background, ("Strength",), 0.35)
        else:
            set_socket(background, ("Color",), srgb("26354D"))
            set_socket(background, ("Strength",), 0.16)
    scene["lighting_state"] = mode


def parse_args():
    parser = argparse.ArgumentParser(description="英伦圣诞极繁风场景生成器")
    parser.add_argument("--scene", choices=tuple(SCENE_PLAN), default="flower_shop")
    parser.add_argument("--execute", action="store_true", help="显式确认后才创建 Blender 场景")
    parser.add_argument("--lighting", choices=("day", "night"), default="day")
    parser.add_argument("--output", help="可选：另存为新的 .blend 文件；已有文件默认不覆盖")
    parser.add_argument("--overwrite", action="store_true", help="明确允许覆盖 --output 指定文件")
    parser.add_argument("--render", help="可选：渲染 PNG 到指定路径")
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    return parser.parse_args(argv)


def main():
    args = parse_args()
    spec = SCENE_PLAN[args.scene]
    if not args.execute:
        print("规划模式：没有修改 Blender。")
        for key, item in SCENE_PLAN.items():
            print(f"{key}: {item['title']} | {item['status']} | {item['size']}")
        print("确认执行时添加：-- --scene flower_shop --execute")
        return
    builders = {"flower_shop": build_flower_shop_sample, "bakery": build_bakery_sample}
    if args.scene not in builders:
        raise NotImplementedError(f"{spec['title']} 目前只有配置，详细生成代码将在样板确认后添加。")
    scene = builders[args.scene](args.lighting)
    print(f"已创建独立场景：{scene.name}；对象数：{len(scene.objects)}")
    if args.output:
        output = Path(args.output).expanduser().resolve()
        if output.suffix.lower() != ".blend":
            raise ValueError("--output 必须使用 .blend 扩展名")
        if output.exists() and not args.overwrite:
            raise FileExistsError(f"文件已存在，未覆盖：{output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(output))
        print(f"已保存：{output}")
    if args.render:
        render_path = Path(args.render).expanduser().resolve()
        render_path.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(render_path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        print(f"已渲染：{render_path}")


if __name__ == "__main__":
    main()

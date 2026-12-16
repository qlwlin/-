"""用本机即梦 CLI（dreamina-canvas）生成视频。

登录凭据由 CLI 自己保管，脚本不读取也不保存任何密钥。
默认只打印计划；加 --submit 才会上传素材并提交可能计费的任务。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "videos"
DEFAULT_MODEL = "seedance_2.5"
CANVAS_NAME = "苹果镇的圣诞夜 AI 短片"


def cli():
    configured = os.getenv("DREAMINA_CANVAS_BIN")
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("dreamina-canvas")
    if found:
        return found
    fallback = Path.home() / "bin" / "dreamina-canvas.exe"
    if fallback.is_file():
        return str(fallback)
    sys.exit("未找到 dreamina-canvas；请安装即梦 CLI 或用 DREAMINA_CANVAS_BIN 指定路径。")


def call(*args):
    """执行一次即梦命令，返回退出码、解析后的 JSON 和 stderr 文本。"""
    proc = subprocess.run([cli(), *args], capture_output=True)
    out = (proc.stdout or b"").decode("utf-8", "replace").strip()
    err = (proc.stderr or b"").decode("utf-8", "replace").strip()
    try:
        payload = json.loads(out)
    except ValueError:
        payload = None
    return proc.returncode, payload, err


def find(node, key):
    """在回执中按字段名取值，避免写死服务端层级。"""
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key and isinstance(value, str):
                return value
            hit = find(value, key)
            if hit:
                return hit
    elif isinstance(node, list):
        for item in node:
            hit = find(item, key)
            if hit:
                return hit
    return None


def data_of(code, payload, action):
    if isinstance(payload, dict) and payload.get("ok") and isinstance(payload.get("data"), dict):
        return payload["data"]
    reason = ""
    if isinstance(payload, dict):
        reason = (payload.get("error") or {}).get("message") or ""
    sys.exit(f"{action}未完成（退出码 {code}）：{reason or '服务端未返回可读结果'}")


def project_id(explicit):
    if explicit:
        return explicit
    code, payload, _ = call("canvas", "current", "--format", "json")
    data = data_of(code, payload, "读取当前画布")
    canvas = (data.get("currentCanvas") or {}).get("canvas") or {}
    existing = canvas.get("projectId") or canvas.get("id")
    if existing:
        return existing
    code, payload, _ = call("canvas", "create", CANVAS_NAME, "--use",
                            "--non-interactive", "--format", "json")
    return data_of(code, payload, "新建画布")["project"]["projectId"]


def finish(pid, submit_id):
    print(f"任务 {submit_id} 已受理，开始等待生成。", flush=True)
    code, payload, _ = call("operation", "wait", submit_id, "--project-id", pid,
                            "--timeout", "15m", "--format", "json")
    data = data_of(code, payload, "等待生成")
    resource = find(data, "resourceId")
    if not resource:
        sys.exit("生成已结束但未返回资源编号；请到即梦画布查看，或稍后用 --resume 重试。")
    target = OUTPUT / f"{time.strftime('%Y%m%d-%H%M%S')}-{submit_id[:8]}.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    code, payload, _ = call("resource", "download", resource, "--project-id", pid,
                            "--output", str(target), "--format", "json")
    data_of(code, payload, "下载成片")
    print(target)


def submit(args):
    pid = project_id(args.canvas)
    refs = []
    if args.image:
        if not args.image.is_file():
            sys.exit(f"找不到首帧图片：{args.image}")
        code, payload, _ = call("resource", "upload", "--file", str(args.image),
                                "--project-id", pid, "--type", "image",
                                "--format", "json")
        refs = ["--ref", "res:" + data_of(code, payload, "上传首帧")["resourceId"]]
    command = ["node", "create", "video", "--project-id", pid,
               "--mode", "first_last_frame" if refs else "t2v",
               "--model", args.model, "--ratio", args.ratio,
               "--resolution", args.resolution, "--duration", str(args.duration),
               "--prompt", args.prompt, "--title", args.title or args.prompt[:12],
               "--run", "--emit-accepted", "--non-interactive", "--format", "json"]
    command += refs
    if args.credit_ceiling is not None:
        command += ["--credit-ceiling", str(args.credit_ceiling)]
    code, payload, _ = call(*command)
    if code == 10:
        ceiling = find(payload, "maxCredits")
        sys.exit(f"服务端要求先批准积分：本次最多消耗 {ceiling or '未知'}。"
                 f"核对后加 --credit-ceiling {ceiling} 重跑即可，不会重复提交。")
    submit_id = find(data_of(code, payload, "提交视频任务"), "submitId")
    if not submit_id:
        sys.exit("提交回执缺少任务编号；请到即梦画布确认，不要直接重跑。")
    finish(pid, submit_id)


def preview(args):
    print(f"模型 {args.model}，{args.ratio}，{args.resolution}，{args.duration} 秒")
    print(f"模式：{'首帧驱动' if args.image else '文生视频'}；首帧：{args.image or '无'}")
    print("未发起任何请求；加 --submit 才会上传素材并提交计费任务。")


def main():
    parser = argparse.ArgumentParser(description="用本机即梦 CLI 生成视频")
    parser.add_argument("--prompt", help="视频提示词")
    parser.add_argument("--resume", metavar="SUBMIT_ID",
                        help="继续等待并下载已提交的任务，不重新提交")
    parser.add_argument("--image", type=Path, help="选作首帧的本地图片")
    parser.add_argument("--canvas", metavar="PROJECT_ID",
                        help="目标画布编号；省略时用当前画布，未绑定时新建")
    parser.add_argument("--title", help="画布上的节点标题")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ratio", default="16:9")
    parser.add_argument("--resolution", default="720p")
    parser.add_argument("--duration", type=int, default=5)
    parser.add_argument("--credit-ceiling", type=int, dest="credit_ceiling",
                        help="批准的积分上限；省略时由服务端决定是否需要批准")
    parser.add_argument("--submit", action="store_true", help="实际提交计费任务")
    args = parser.parse_args()
    if args.resume:
        if args.submit or args.prompt or args.image:
            parser.error("--resume 不能与 --submit、--prompt 或 --image 同用")
        finish(project_id(args.canvas), args.resume)
    elif not args.prompt:
        parser.error("请提供 --prompt，或用 --resume 继续已有任务")
    elif args.submit:
        submit(args)
    else:
        preview(args)


if __name__ == "__main__":
    try:
        main()
    except OSError as err:
        sys.exit(f"未完成：{err}")

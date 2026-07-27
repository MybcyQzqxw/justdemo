# -*- coding: utf-8 -*-
"""
学唱歌曲批处理脚本。

前提条件：
    1. 声音转换服务（端口 1145，E:\\MiaoMiao\\so-vits-svc\\flask_api_full_song.py）已启动
    2. 翻唱学习服务（端口 1160，E:\\MiaoMiao\\singsong\\singsong_api.py）已启动

使用方法：
    1. 将需要学习的原始歌曲放入 origin 文件夹（支持 mp3、wav、flac、ogg、mp4）
    2. 运行: python main.py
    3. 非 mp3 格式会先被转换为 mp3 并存放到 convert 文件夹（mp3 则直接复制过去，文件名不加后缀）；
       convert 目录下的文件每次运行都会被重新生成并覆盖，不作为跳过依据
    4. 学习完成的翻唱歌曲会输出到 output 文件夹下，文件名为“原歌曲名 - 缈缈.mp3”
    5. 是否需要学习只取决于 origin 与 output 是否一一对应：output 中已存在对应结果的歌曲会被跳过

可选参数：
    python main.py --force        # 即使 output 下已存在同名结果，也重新学习并覆盖
    python main.py --name xxx     # 只学习 origin 目录下指定名称（不含扩展名）的歌曲
"""

import argparse
import os
import shutil
import subprocess
import sys
import time

import requests


def _ensure_ffmpeg_on_path():
    """确保当前进程能找到 ffmpeg，用于非 mp3 格式的音频转码（依赖 pydub + ffmpeg）。

    优先使用系统 PATH 中的 ffmpeg；如果找不到，尝试复用 so-vits-svc 项目自带的 ffmpeg。
    """
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        return
    except (FileNotFoundError, subprocess.CalledProcessError, OSError):
        pass

    fallback_bin_dir = r"E:\MiaoMiao\so-vits-svc\ffmpeg\bin"
    if os.path.isfile(os.path.join(fallback_bin_dir, "ffmpeg.exe")):
        os.environ["PATH"] = fallback_bin_dir + os.pathsep + os.environ.get("PATH", "")
        print(f"[ffmpeg] 未在 PATH 中找到 ffmpeg，已临时复用：{fallback_bin_dir}")
        return

    print("[ffmpeg] 警告：未找到 ffmpeg，非 mp3 格式（wav/flac/ogg/mp4）的转换可能会失败，请安装 ffmpeg 并加入 PATH。")


_ensure_ffmpeg_on_path()

from pydub import AudioSegment  # noqa: E402  (需先设置好 ffmpeg 的 PATH 再导入)

# ========== 配置区 ==========
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ORIGIN_DIR = os.path.join(BASE_DIR, "origin")
CONVERT_DIR = os.path.join(BASE_DIR, "convert")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

VOICE_SERVICE_HOST = "127.0.0.1"
VOICE_SERVICE_PORT = 1145  # so-vits-svc 声音转换服务

SINGSONG_SERVICE_HOST = "127.0.0.1"
SINGSONG_SERVICE_PORT = 1160  # 翻唱学习服务（内部会调用 1145 服务）

VOICE_SERVICE_HEALTH_URL = f"http://{VOICE_SERVICE_HOST}:{VOICE_SERVICE_PORT}/health"
SINGSONG_SERVICE_HEARTBEAT_URL = f"http://{SINGSONG_SERVICE_HOST}:{SINGSONG_SERVICE_PORT}/heatBeat"
SINGSONG_LEARN_SONG_URL = f"http://{SINGSONG_SERVICE_HOST}:{SINGSONG_SERVICE_PORT}/learnSong"

# 学习一首歌可能耗时较长（人声分离 + 声音转换 + 混音），超时时间设置得宽松一些
LEARN_SONG_TIMEOUT_SECONDS = 1800
HEALTH_CHECK_TIMEOUT_SECONDS = 5

# 输出文件名后缀（注意前面的空格）
OUTPUT_NAME_SUFFIX = " - 缈缈"

# 支持的原始音频格式；mp4 视为提取其中的音轨
SUPPORTED_EXTENSIONS = (".mp3", ".wav", ".flac", ".ogg", ".mp4")
# pydub/ffmpeg 识别格式时使用的名称（mp4 音轨按 mp4 容器解析即可）
FORMAT_BY_EXTENSION = {
    ".wav": "wav",
    ".flac": "flac",
    ".ogg": "ogg",
    ".mp4": "mp4",
}


def check_services_available():
    """检查 1145、1160 两个服务是否都已启动，未启动则给出明确提示。"""
    ok = True

    try:
        resp = requests.get(VOICE_SERVICE_HEALTH_URL, timeout=HEALTH_CHECK_TIMEOUT_SECONDS)
        if resp.status_code != 200:
            print(f"[检查] 声音转换服务（1145）响应异常，状态码：{resp.status_code}")
            ok = False
        else:
            print("[检查] 声音转换服务（1145）运行正常")
    except requests.exceptions.RequestException:
        print(f"[检查] 无法连接声音转换服务（1145），请确认 {VOICE_SERVICE_HOST}:{VOICE_SERVICE_PORT} 已启动")
        print("        对应脚本：E:\\MiaoMiao\\so-vits-svc\\flask_api_full_song.py")
        ok = False

    try:
        resp = requests.post(SINGSONG_SERVICE_HEARTBEAT_URL, timeout=HEALTH_CHECK_TIMEOUT_SECONDS)
        if resp.status_code != 200:
            print(f"[检查] 翻唱学习服务（1160）响应异常，状态码：{resp.status_code}")
            ok = False
        else:
            print("[检查] 翻唱学习服务（1160）运行正常")
    except requests.exceptions.RequestException:
        print(f"[检查] 无法连接翻唱学习服务（1160），请确认 {SINGSONG_SERVICE_HOST}:{SINGSONG_SERVICE_PORT} 已启动")
        print("        对应脚本：E:\\MiaoMiao\\singsong\\singsong_api.py")
        ok = False

    return ok


def collect_songs(name_filter=None):
    """收集 origin 目录下待学习的歌曲，返回 (name, file_path, ext) 列表。"""
    songs = []
    for filename in sorted(os.listdir(ORIGIN_DIR)):
        file_path = os.path.join(ORIGIN_DIR, filename)
        if not os.path.isfile(file_path):
            continue
        name, ext = os.path.splitext(filename)
        ext = ext.lower()
        if ext not in SUPPORTED_EXTENSIONS:
            continue
        if name_filter and name != name_filter:
            continue
        songs.append((name, file_path, ext))
    return songs


def convert_to_mp3(name, src_path, ext):
    """将原始音频统一转换（或复制）为 mp3，存放到 convert 目录，返回转换后的文件路径。

    是否学习只由 origin/output 是否一一对应决定，与 convert 目录内容无关；
    因此这里每次都重新生成并覆盖 convert 目录下的同名文件，不做缓存复用。

    - 如果原始文件本身就是 mp3，直接复制过去；
    - 否则使用 pydub（依赖 ffmpeg）转码为 mp3。
    """
    convert_path = os.path.join(CONVERT_DIR, f"{name}.mp3")

    if ext == ".mp3":
        shutil.copy(src_path, convert_path)
        print(f"[转换] {name} -> 本身就是 mp3，已复制到：{convert_path}")
        return convert_path

    print(f"[转换] {name} -> 检测到 {ext} 格式，开始转换为 mp3...")
    try:
        audio = AudioSegment.from_file(src_path, format=FORMAT_BY_EXTENSION.get(ext))
        audio.export(convert_path, format="mp3")
    except Exception as e:
        raise RuntimeError(f"音频格式转换失败（{ext} -> mp3）：{e}") from e
    print(f"[转换] {name} -> 转换完成：{convert_path}")
    return convert_path


def learn_song(name, mp3_path):
    """调用 1160 服务学习一首歌，并将结果保存到 output 目录。"""
    output_path = os.path.join(OUTPUT_DIR, f"{name}{OUTPUT_NAME_SUFFIX}.mp3")

    with open(mp3_path, "rb") as f:
        audio_data = f.read()

    print(f"[学习] {name} -> 开始上传并学习（可能需要几分钟，请耐心等待）...")
    start_time = time.time()

    try:
        response = requests.post(
            SINGSONG_LEARN_SONG_URL,
            params={"name": name},
            data=audio_data,
            headers={"Content-Type": "application/octet-stream"},
            timeout=LEARN_SONG_TIMEOUT_SECONDS,
        )
    except requests.exceptions.Timeout:
        print(f"[失败] {name} -> 请求超时（超过 {LEARN_SONG_TIMEOUT_SECONDS} 秒），请检查服务是否卡住")
        return False
    except requests.exceptions.ConnectionError:
        print(f"[失败] {name} -> 无法连接翻唱学习服务（1160），请确认服务是否仍在运行")
        return False

    elapsed = time.time() - start_time

    if response.status_code != 200:
        try:
            error_info = response.json()
        except ValueError:
            error_info = response.text
        print(f"[失败] {name} -> 学习失败，状态码：{response.status_code}，详情：{error_info}")
        return False

    with open(output_path, "wb") as f:
        f.write(response.content)

    print(f"[完成] {name} -> 已保存到 {output_path}（耗时 {elapsed:.1f} 秒）")
    return True


def main():
    parser = argparse.ArgumentParser(description="批量调用 1160 翻唱学习服务，学习 origin 目录下的歌曲")
    parser.add_argument("--force", action="store_true", help="即使 output 目录下已存在同名文件，也重新学习并覆盖")
    parser.add_argument("--name", default=None, help="只学习指定名称（不含扩展名）的歌曲")
    args = parser.parse_args()

    os.makedirs(ORIGIN_DIR, exist_ok=True)
    os.makedirs(CONVERT_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    if not check_services_available():
        print("\n请先启动上述未就绪的服务后再运行本脚本。")
        sys.exit(1)

    songs = collect_songs(name_filter=args.name)
    if not songs:
        print(f"\n未在 {ORIGIN_DIR} 中找到待学习的音频文件（支持：{', '.join(SUPPORTED_EXTENSIONS)}），请先放入原始歌曲。")
        sys.exit(0)

    print(f"\n共发现 {len(songs)} 首待处理歌曲：{', '.join(name for name, _, _ in songs)}\n")

    success_count = 0
    skip_count = 0
    fail_count = 0

    for name, file_path, ext in songs:
        output_path = os.path.join(OUTPUT_DIR, f"{name}{OUTPUT_NAME_SUFFIX}.mp3")
        if not args.force and os.path.exists(output_path):
            print(f"[跳过] {name} -> 输出文件已存在（如需重新学习请使用 --force）")
            skip_count += 1
            continue

        try:
            mp3_path = convert_to_mp3(name, file_path, ext)
        except RuntimeError as e:
            print(f"[失败] {name} -> {e}")
            fail_count += 1
            continue

        if learn_song(name, mp3_path):
            success_count += 1
        else:
            fail_count += 1

    print(f"\n处理完成：成功 {success_count}，跳过 {skip_count}，失败 {fail_count}")


if __name__ == "__main__":
    main()

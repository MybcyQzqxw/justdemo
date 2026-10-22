# 🎤 JustDemo · 翻唱歌曲批量学习工具

> [JustDemoPro](https://github.com/MybcyQzqxw/JustDemoPro) 的不成熟前身。

调用本地已部署的「翻唱学习服务（1160）」与「声音转换服务（1145）」，批量将 `origin` 文件夹中的原始歌曲学习为翻唱版本，输出到 `output` 文件夹。

⚠️ **运行前请先启动这两个本地服务（远程使用不需要）**：

| 端口 | 服务 | 脚本 |
| --- | --- | --- |
| 🔊 1145 | 声音转换服务 | `E:\MiaoMiao\so-vits-svc\flask_api_full_song.py` |
| 🎶 1160 | 翻唱学习服务 | `E:\MiaoMiao\singsong\singsong_api.py` |

## 🚀【推荐】桌面应用：创建环境 → 安装依赖 → 打包 exe

```powershell
# 1️⃣ 创建并激活 conda 环境（python 3.9+）
conda create -n JustDemo python=3.10 -y
conda activate JustDemo

# 2️⃣ 安装运行依赖（requests / pydub / PySide6）
pip install -r requirements.txt

# 3️⃣ 打包为单个 exe（仅打包时需要 PyInstaller，不写进 requirements.txt）
pip install pyinstaller
.\build.ps1

# ✅ 打包产物：E:\MiaoMiao\JustDemo\dist\JustDemo.exe
# 双击运行即可，exe 首次运行会在自身所在目录自动创建 origin/convert/output 三个文件夹。
# build.ps1 会在打包完成后询问是否打开 dist 文件夹（英文提示 Open the dist folder? (Y/N)），输入 Y 即可直接打开。
```

## 💻【一般】命令行运行：创建环境 → 安装依赖 → 运行

```powershell
# 1️⃣ 创建并激活 conda 环境（python 3.9+）
conda create -n JustDemo python=3.10 -y
conda activate JustDemo

# 2️⃣ 安装运行依赖（requests / pydub / PySide6）
pip install -r requirements.txt

# 3️⃣ 运行（命令行版本，把待学习歌曲放入 origin 文件夹后执行）
python main.py
# 或运行图形界面版本
python gui.py
```

## 📖 使用说明

- 📁 把待学习的原始歌曲（支持 `.mp3` `.wav` `.flac` `.ogg` `.mp4`）放入 `origin` 文件夹；非 mp3 会先转码，中间产物存于 `convert`（每次运行自动覆盖生成，可随时清空）；学习完成的翻唱歌曲输出到 `output`，文件名为 `原歌曲名 - 缈缈.mp3`。
- ✅ 是否学习只取决于 `origin` 与 `output` 是否已一一对应：`output` 中已存在对应结果的歌曲会被跳过。
- ⚙️ 可选参数：`python main.py --force`（强制重新学习并覆盖）、`python main.py --name xxx`（只学习指定名称的歌曲）、`python main.py --host <IP>`（改用指定地址的 1145/1160 服务，见下文“远程使用”）。
- ⏳ 学习涉及人声分离、去和声/混响、声音转换、混音等步骤，耗时较长，请求超时设置为 1800 秒；某首歌失败不影响其余歌曲继续处理。
- 🖱️ `gui.py` 提供图形界面：支持粘贴路径 / 浏览 / 拖拽多选文件；「上传」复制到 `origin`，「学习」在后台执行核心逻辑，「保存」在当前批次全部生成后可点击并选择目标文件夹导出；底部按钮可直接打开 `origin`/`convert`/`output` 目录。GUI 与命令行共用同一套逻辑和目录，可混用。

## 🌐 远程使用：连接远程主机上的 1145/1160 服务

默认情况下 GUI/命令行都连接 `127.0.0.1`（本机），连接远程主机可通过 ZeroTier 局域网实现。

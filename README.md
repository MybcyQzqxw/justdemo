# justdemo · 翻唱歌曲批量学习工具

调用本地已部署的「翻唱学习服务（1160）」与「声音转换服务（1145）」，批量将 `origin` 文件夹中的原始歌曲学习为翻唱版本，输出到 `output` 文件夹。

## 依赖的两个本地服务

| 端口 | 服务 | 对应脚本 | 作用 |
| --- | --- | --- | --- |
| 1145 | 声音转换服务 | `E:\MiaoMiao\so-vits-svc\flask_api_full_song.py` | 基于 so-vits-svc 的人声音色转换（`/voiceTransform`） |
| 1160 | 翻唱学习服务 | `E:\MiaoMiao\singsong\singsong_api.py` | 拆分人声/伴奏、去和声去混响，调用 1145 转换人声后再混音（`/learnSong`），内部依赖 1145 服务 |

**运行本项目前，请先分别启动上述两个服务。**

## 项目结构

```
justdemo/
├── origin/         # 存放待学习的原始歌曲（支持 mp3 / wav / flac / ogg / mp4）
├── convert/        # 中间产物：统一转换后的 mp3（自动生成，可随时清空）
├── output/         # 学习完成的翻唱歌曲输出目录
├── main.py         # 核心学习逻辑 + 命令行入口
├── gui.py          # 图形界面（GUI）入口，复用 main.py 的核心逻辑
├── favicon.ico     # 程序/exe 图标
└── requirements.txt
```

`origin`、`convert`、`output` 三个文件夹的实际内容不纳入版本控制（见 `.gitignore`），仓库中仅保留空目录结构（通过 `.gitkeep` 占位）。

## 图形界面（GUI）版本

除了命令行方式，项目还提供了一个图形界面 `gui.py`，把 `main.py` 的核心逻辑包装成了可视化操作窗口：

- **顶部文件选择区域**：支持三种方式选择待处理的歌曲，且都支持多选：
  - 在输入框中直接粘贴/输入文件完整路径（多个路径用 `;` 分隔），回车或点击「添加路径」；
  - 点击「浏览...」打开系统文件资源管理器多选文件；
  - 直接把文件从资源管理器拖拽到列表区域中；
  - 列表下方提供「移除选中」「清空列表」用于调整待上传文件。
- **上传 / 学习 / 保存 三个按钮**：
  - **上传**：把当前列表中的文件复制到 `origin` 文件夹，并记录这一批文件作为“当前批次”；
  - **学习**：在后台线程中运行与 `main.py` 相同的核心学习逻辑，处理 `origin` 目录下所有待学习歌曲，输出到 `output` 文件夹；
  - **保存**：仅当“当前批次”对应的翻唱结果在 `output` 中全部生成后才会被点亮（否则为灰色不可点击）；点击后选择目标文件夹，把该批次对应的翻唱歌曲（而非 `output` 中全部历史文件）平铺复制过去。
- **终端输出区域**：实时显示学习过程日志（等同于命令行运行时的输出），并且每隔 1.5 秒自动检查一次 `output` 目录中是否已包含当前批次待学习歌曲对应的结果；全部完成时会在日志中给出醒目的高亮提示（黄底加粗），同时自动点亮「保存」按钮。
- **底部 origin / convert / output 三个按钮**：分别在系统文件资源管理器中打开对应目录，方便直接查看文件。

运行 GUI（需先安装依赖，见下文）：

```powershell
conda activate justdemo
python gui.py
```

## 创建 conda 环境并安装依赖

```powershell
# 1. 创建独立的 conda 环境（以 justdemo 为例，python 版本可按需调整，建议 3.9 及以上）
conda create -n justdemo python=3.10 -y

# 2. 激活环境
conda activate justdemo

# 3. 安装依赖（requests / pydub / PySide6，PySide6 用于图形界面）
pip install -r requirements.txt
```

> **注意**：请确保 `PySide6` 是通过上面的 `pip install` 安装的（而不是被 `conda install` 覆盖/混装）。
> 如果环境中已经通过 conda 安装过 PySide6（`pip show PySide6` 看到 `Requires:` 为空、
> 或卸载时提示 `no RECORD file found`），后续打包 exe 时会因为缺少 Qt 动态库而报
> `DLL load failed while importing Shiboken` 错误。遇到这种情况可执行以下命令强制
> 改用 PyPI 官方 wheel 重装（自带完整 Qt 运行库，能被 PyInstaller 正确收集）：
>
> ```powershell
> python -m pip install --ignore-installed --force-reinstall PySide6
> ```

音频格式转换依赖 **ffmpeg**：脚本会优先使用系统 `PATH` 中的 ffmpeg，找不到时会自动尝试回退使用 `E:\MiaoMiao\so-vits-svc\ffmpeg\bin` 下自带的 ffmpeg。如果两者都不可用，也可以直接在该 conda 环境中安装 ffmpeg：

```powershell
conda install -c conda-forge ffmpeg -y
```

后续每次运行前，只需重新激活环境即可：

```powershell
conda activate justdemo
python main.py
```

不再需要该环境时，可以删除：

```powershell
conda deactivate
conda remove -n justdemo --all -y
```

## 使用方法

1. 确认 1145、1160 两个服务均已启动。
2. 将需要学习的原始歌曲放入 `origin` 文件夹（支持 `.mp3` `.wav` `.flac` `.ogg` `.mp4`）。
3. 运行：

   ```powershell
   python main.py
   ```

4. 处理流程：
   - 检查 1145 / 1160 服务是否可用，不可用则报错退出；
   - 遍历 `origin` 目录下的音频文件；
   - 非 mp3 格式会先转码为 mp3，连同 mp3 源文件一起统一存放（覆盖生成）到 `convert` 文件夹，文件名与原歌曲同名（不加后缀）；
   - 调用 1160 服务的 `/learnSong` 接口学习歌曲；
   - 学习完成的翻唱歌曲保存到 `output` 文件夹，文件名为 `原歌曲名 - 缈缈.mp3`（注意后缀前有空格）。

## 跳过重复学习

是否需要学习**只取决于 `origin` 与 `output` 是否一一对应**：`output` 中已存在对应结果（`原歌曲名 - 缈缈.mp3`）的歌曲会被跳过，不会重复学习。`convert` 目录中的内容与该判断无关，每次运行都会被重新生成并覆盖。

## 可选参数

```powershell
python main.py --force        # 即使 output 下已存在同名结果，也重新学习并覆盖
python main.py --name xxx     # 只学习 origin 目录下指定名称（不含扩展名）的歌曲
```

## 打包为 exe 可执行文件

项目使用 [PyInstaller](https://pyinstaller.org/) 把 `gui.py` 打包成单个 exe 文件，图标使用项目根目录下的 `favicon.ico`。以下是从零创建 conda 环境到打包出 exe 的完整命令：

```powershell
# 1. 创建并激活 conda 环境
conda create -n justdemo python=3.10 -y
conda activate justdemo

# 2. 安装运行依赖（requests / pydub / PySide6）
pip install -r requirements.txt

# 2.1 若上一步的 PySide6 实际是被 conda 装的（pip show PySide6 的 Requires 为空），
#     务必强制改用 PyPI wheel 重装一次，否则打包出的 exe 运行时会因缺少 Qt 动态库崩溃：
python -m pip install --ignore-installed --force-reinstall PySide6

# 3. 安装打包工具 PyInstaller（仅打包时需要，不属于运行依赖，因此不写进 requirements.txt）
pip install pyinstaller

# 4. 在项目根目录下执行打包（--onefile 打成单个 exe，--windowed 不弹出控制台窗口，
#    --icon 指定图标，--add-data 把图标一并打进包里，供程序在运行时读取窗口图标）
cd E:\MiaoMiao\justdemo
pyinstaller --noconfirm --onefile --windowed --icon favicon.ico --name JustDemo --add-data "favicon.ico;." gui.py

# 5. 打包完成后，可执行文件位于：
#    E:\MiaoMiao\justdemo\dist\JustDemo.exe
# 双击运行即可；exe 首次运行会在自身所在目录下自动创建 origin/convert/output 三个文件夹。
```

打包时会在项目根目录下生成 `build/`、`dist/` 目录和 `JustDemo.spec` 文件：`build/`、`dist/` 已在 `.gitignore` 中忽略，无需手动清理即可保持仓库整洁；如需重新打包，可先删除这三者再重新执行第 4 步命令。

> exe 是与当前系统架构 / Python 版本绑定的本地构建产物，不建议提交到版本库，请自行分发生成的 `dist\JustDemo.exe`。

## 注意事项

- 学习一首歌涉及人声分离、去和声/混响、声音转换、混音等多个步骤，耗时可能较长，脚本请求超时设置为 1800 秒。
- 若某首歌学习失败，会打印具体错误原因（服务未启动、连接失败、格式转换失败等），不影响后续歌曲继续处理。
- GUI 版本（`gui.py`）与命令行版本（`main.py`）共用同一套学习逻辑和 `origin`/`convert`/`output` 目录，两者可以混用：例如先用 GUI 上传几首歌并学习，之后也可以直接在命令行运行 `python main.py --force` 重新处理。

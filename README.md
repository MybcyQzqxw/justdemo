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
├── main.py         # 主运行脚本
└── requirements.txt
```

`origin`、`convert`、`output` 三个文件夹的实际内容不纳入版本控制（见 `.gitignore`），仓库中仅保留空目录结构（通过 `.gitkeep` 占位）。

## 创建 conda 环境并安装依赖

```powershell
# 1. 创建独立的 conda 环境（以 justdemo 为例，python 版本可按需调整，建议 3.9 及以上）
conda create -n justdemo python=3.10 -y

# 2. 激活环境
conda activate justdemo

# 3. 进入项目目录
cd E:\MiaoMiao\justdemo

# 4. 安装依赖
pip install -r requirements.txt
```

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

## 注意事项

- 学习一首歌涉及人声分离、去和声/混响、声音转换、混音等多个步骤，耗时可能较长，脚本请求超时设置为 1800 秒。
- 若某首歌学习失败，会打印具体错误原因（服务未启动、连接失败、格式转换失败等），不影响后续歌曲继续处理。

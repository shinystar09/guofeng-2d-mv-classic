# 国风 2D 动画 MV · 原画剪辑版

把四格原画剪成有节奏的国风短片。用曝光表决定何时睁眼、何时换姿势，再给前景、相机和音乐各自安排时间。适合多图混剪、人物小传与动态漫。

**[下载 Skill ZIP](https://github.com/shinystar09/guofeng-2d-mv-classic/releases/download/v1.0.0/guofeng-2d-mv-classic.zip)**　·　[60 fps 横屏样片](https://github.com/shinystar09/guofeng-2d-mv-classic/releases/download/v1.0.0/yanhui-wide.mp4)　·　[直立长屏](https://github.com/shinystar09/guofeng-2d-mv-classic/releases/download/v1.0.0/yanhui-long.mp4)　·　[旋转横看](https://github.com/shinystar09/guofeng-2d-mv-classic/releases/download/v1.0.0/yanhui-clockwise.mp4)　·　[另一套 · 人物表演版](https://github.com/shinystar09/guofeng-2d-mv)

![燕回 · 原画剪辑版动态预览](docs/preview.webp)

《燕回》是为这套工具绘制的原创演示。上方动图以 16 fps 预览，下载版为 4.5 秒、270 帧、无声。第 49 帧在同一个镜头里由闭眼换为睁眼，第 180 帧换成透明人物和独立的江面底图。 [查看原画与 ImageGen 提示词](docs/prompts.md)

## 选哪一套

| 想做的画面 | 推荐 | 关键素材 |
| --- | --- | --- |
| 多个姿势、回忆切镜、对话停格、踩点出招 | [原画剪辑版](#快速试用) | 画格或单张原画、镜头表，可选音轨 |
| 在一个镜头里连续抬臂、回身、发尾跟随 | [人物表演版](https://github.com/shinystar09/guofeng-2d-mv) | 透明人物、场景底图、骨骼和动作参数 |

两套可以并存，互不依赖。本版用 CPU 合成，保留手绘姿势有意识的停顿。需要新手型或大转面时要补画。

## 快速试用

准备 Python 3.10 或以上，建议先启用独立虚拟环境。无需独立显卡。优先使用 PATH 中有 libx264 与 AAC 的 FFmpeg，未找到时使用 imageio-ffmpeg。示例包含所需的原画和参数，无需模型密钥。在 Windows 上完成了 H.264、音频、帧序与顺时针旋转测试。

```shell
git clone --depth 1 --branch v1.0.0 https://github.com/shinystar09/guofeng-2d-mv-classic.git
cd guofeng-2d-mv-classic/skills/guofeng-2d-mv-classic
python -m pip install -r scripts/requirements.txt
python -X utf8 -B scripts/selftest.py
python -X utf8 -B scripts/demo.py my-take --view wide
```

打开 `my-take/demo.mp4`。`exposures.csv` 可按帧回查用图，`captions.srt` 是外置字幕，`check.json` 是解码记录。 每次运行示例请换一个输出目录，防止覆盖改好的镜头。只想复制模板可运行 `python scripts/demo.py my-project --prepare`。

| `--view` | 文件尺寸 | 用法 |
| --- | --- | --- |
| draft | 640 × 360 | 快速试样 |
| wide | 1280 × 720 | 横屏示例 |
| full | 1920 × 1080 | 全高清输出 |
| long | 720 × 1560 | 9∶19.5 直立长屏 |
| turn | 1080 × 2340 | 横画面顺时针转 90°，适合手机横看 |

## 安装到 Codex

从 [Release](https://github.com/shinystar09/guofeng-2d-mv-classic/releases/tag/v1.0.0) 下载 `guofeng-2d-mv-classic.zip`，解压后把名为 `guofeng-2d-mv-classic` 的整层文件夹放入 `$CODEX_HOME/skills/`。未设置 CODEX_HOME 时使用 `~/.codex/skills/`。已有同名技能时先保留自己的修改。安装后重新启动 Codex，在新对话中试试下面的请求。

> 使用 $guofeng-2d-mv-classic 把四格动作图剪成一段 60 帧国风短片。第一个镜头保留闭眼的停顿，出手后切远景。输出横屏、直立长屏和逐帧曝光表。

仓库里的技能入口为 [skills/guofeng-2d-mv-classic/SKILL.md](skills/guofeng-2d-mv-classic/SKILL.md)。ZIP 只含这一套技能及演示资源。可直接修改 [edit.json](skills/guofeng-2d-mv-classic/assets/demo/edit.json)，把 cels 的帧号换成自己的节拍。

## 工作方式与限制

- [分镜与补画](skills/guofeng-2d-mv-classic/references/direction.md) 说明怎样安排落地、回眸、出招以及画格过渡。
- [镜头表与命令](skills/guofeng-2d-mv-classic/references/workflow.md) 说明图片分格、节奏、透明前景、48 kHz 混音、字幕和审片。
- 本版从早期多支短片的工程提炼成通用脚本。使用离散的姿势画，连续计算镜头与前景。没有模型插帧或自动推断骨架的步骤。
- 脚本仅读取本地素材。人物生成、音乐创作与配音可以事先准备，示例运行不会代为下载素材、调外部视频服务或发布作品。
- 新的原画要重新核对构图和切格边界。更换输出分辨率不会增加原画本身的细节。

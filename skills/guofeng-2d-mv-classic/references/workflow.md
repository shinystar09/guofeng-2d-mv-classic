# 镜头表与运行命令

Python 3.10 及以上，依赖见 [requirements.txt](../scripts/requirements.txt)。优先使用 PATH 中包含 libx264 与 AAC 的 FFmpeg，否则取 imageio-ffmpeg 附带的版本。建议在虚拟环境安装。以下路径从 Skill 根目录开始，工作目录必须是新目录。使用绝对路径时可从任意工作区调用。

```shell
python -m pip install -r scripts/requirements.txt
python -X utf8 -B scripts/selftest.py
python -X utf8 -B scripts/demo.py my-cut --view draft
python -X utf8 -B scripts/classic.py my-cut/edit.json frames --stills 0 48 49 81 82 127 128 179 180 269
python -X utf8 -B scripts/classic.py my-cut/edit.json film.mp4 --view wide --csv exposures.csv --srt lines.srt
python -X utf8 -B scripts/qa.py my-cut/edit.json film.mp4 --view wide --report qa.json
```

示例无声，SRT 是单独的两句原创字幕。对话、配乐和音效在本地登记。没有语音生成或在线下载步骤。先检查参考音频的身份与来源，不能把合成旁白标成动画原声。出片的画面、音频和字幕仍需实看实听。

## 最小镜头表

将下列文件保存为 edit.json，旁边放一张同尺寸二乘二的四格原画 poses.png。画面素材与字体相对 edit.json 定位，使用本项目内的文件。素材名可用中文、字母、数字、短横线、下划线。文件本身可以保留空格。

```json
{
  "version":1, "fps":60,
  "views":{"wide":{"size":[1280,720]},"phone":{"size":[1080,2340],"clockwise":true}},
  "art":{"turn":{"path":"poses.png","source":"原创回首姿势","grid":[2,2],"inset":2}},
  "shots":[
    {"id":"gaze","action":"回头，目光停住","frames":96,
     "cels":[[0,"turn#0"],[25,"turn#1"],[34,"turn#2"],[41,"turn#3"]],
     "camera":[[0,0.50,0.50,1.04,0],[95,0.56,0.43,1.19,0.4]],"motes":24}
  ],
  "hits":[[41,0.12,0.25]]
}
```

### 计时与构图

- fps 为整数。shots 依次拼接，frames 是本镜总帧数。镜头内 cels、camera、pose 都从 0 开始，最后可用帧为 frames 减 1。hits、tracks、captions 使用全片绝对帧号。起始帧包含，结束帧不含。
- grid 是列、行，从左到右再到下一行，首格编号为 0。单张图直接写素材名。gap 是相邻格间的间隔像素，inset 是每格内缩边距。非规则图可改用 `"rects":[[0,0,700,420],[703,3,1402,421]]`，右下不含。主画需要不透明。
- camera 每一行依次为本镜帧号、横纵取景中心、放大倍数、顺时针角度。坐标归一化，原点在左上角，倍数至少为 1。程序会为旋转留边并限制画面中心，防止露出素材外沿。curve 可选 ease、linear、land 或 launch。人物姿势保持到下一个指定帧。
- 各个 view 用最终文件的偶数宽高。clockwise 为 true 时先交换画布宽高，再将完成的画面顺时针旋转。直立版省略它。在单个 shot 的 views 中按视图名覆盖 camera、layers、cels、motes、curve，整项替换。姿势时间可单独安排，镜头长度保持相同。
- layers 按从后往前排列，每项包含 cels 与 pose。pose 每行依次为帧、屏幕横纵位置、相对画面高度、角度、透明度。anchor 为素材内归一化支点，默认中心。透明图层可单独设置 curve。fx 为 true 时启用 --clean 会隐藏它。可参考[示例](../assets/demo/edit.json)最后一个镜头。
- hits 的三项为帧号、暖色闪光强度、震动强度，后两项在 0 到 1 之间。作用在当前镜内。motes 为粒子数。--clean 隐藏粒子、冲击与 fx 层，仍保留构图和人物。需要定机位时另设单个 camera 关键点。

### 声音与字幕

```json
{
  "tracks":[{"path":"mix.wav","source":"项目原声","start":0,"stop":96,"in":0.2,"gain":0.88,"fade":0.03}],
  "captions":[[16,84,"风过山门"]],
  "font":"my-font.ttf"
}
```

将需要的字段加入主 JSON。使用 48 kHz 单声道或立体声 WAV、FLAC。in 是在源内跳过的秒数，fade 是首尾淡化秒数。可以叠放声音轨，过短素材会报错。--mute 跳过混音，检查净音版本时也传给 qa.py。字幕之间不能重叠。输出 SRT 只需 captions，烧录需本地可用的中文字体和 --burn。旋转横看要在旋转前烧录，外置字幕的方向由播放器决定。

### 检查

导出前用 `python scripts/classic.py edit.json --csv edit.csv` 检查每帧主画和前景。qa.py 报告中 errors 应为空，repeated_luma 与 near_black 需对照曝光表。改动后用新的输出名。

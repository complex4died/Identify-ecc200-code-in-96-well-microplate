# MatrixMap · 96 孔板 ECC200 识别与复核

MatrixMap 从整板照片中读取管盖上的 **Data Matrix ECC200**，将编号放回 A1～H12 对应的孔位。样本可以间隔摆放，也可以留出整行或整列。复核后可下载逐孔明细和 8 行 × 12 列的矩阵。普通 QR Code 不在解码范围内。

## 网页版快速开始

首次使用时，在 Mac 的项目根目录安装 Python 3.12 依赖。仓库已包含构建好的网页，日常使用无需安装 Node.js。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r web_demo/requirements.txt
python3 run_web.py
```

以后双击 [启动 MatrixMap.command](web_demo/启动%20MatrixMap.command) 或运行 `python3 run_web.py` 即可。Mac 打开 [本机页面](http://127.0.0.1:8765/)，同一网络的手机打开启动器打印的局域网地址。启动后可关闭终端，Mac 重启后需要重新启动服务。

默认提供本机和局域网访问，使用 HTTP 且没有登录验证，请仅在可信内网使用。只需本机访问时，运行 `python3 run_web.py restart --host 127.0.0.1`。用 `python3 run_web.py status` 查看地址，`python3 run_web.py stop` 停止服务。

### 从照片到 CSV

首页从「新建识别任务」开始。可以只上传照片，也可以在首页、照片预览或复核时导入 `sample_info.csv`。想先了解操作，点击「体验 Demo」即可用[内置照片](datas/simulation_real_1.jpg)和[示例表](web_demo/public/assets/sample_info.csv)练习。Demo 使用虚构的样本编号，退出后回到首页。

1. **上传整板照片**。支持 iPhone JPEG、HEIC/HEIF 等格式。预览时可左右旋转 90°，让 A1 位于左上角、12 列横向排列。点「开始识别」。
2. **核对网格**。样本较少、集中在几行或中间有间隔时，自动定位可能缺少参考点。网页会保留读到的管码，打开「辅助定位」。网格已对齐时直接核对确认，也可以拖动 A1、A12、H12、H1 四个角孔中心，平移或缩放网格，再点「确认网格并识别」。
3. **复核孔位**。在「集中复核」查看局部图，只将确定为空的孔标为空孔。手写标签、管码模糊或位置异常的孔要单独检查。可补录编号、导入样本表后联合复核，或用同一块板的补拍照片核对。
4. **下载结果**。全部孔位处理完毕后点「确认结果」，核对方向和编号，再点「确认并生成 CSV」。按需下载下表中的文件。

| 网页输入 | `plate.csv` 逐孔明细 | `plate_matrix.csv` 孔位矩阵 |
| --- | --- | --- |
| 仅照片 | `well,row,column,ecc200_id` | ECC200 ID |
| 照片和可选的 `sample_info.csv` | 在上述字段后增加 `sample_id` | 默认 Sample ID，可切换至 ECC200 ID |

明细保留 96 个孔位。矩阵按实际位置留空，例如 B2 和 B4 有管、B3 确认为空，第二个编号仍在 B4。两种矩阵共用同一个文件名，如需两份，请切换后分别下载并区分文件名。样本表只在浏览器中匹配，格式与复核步骤见[网页版使用说明](web_demo/README.md)。

### 实拍验证与使用范围

| 场景 | 本次观察 |
| --- | --- |
| 90 个管码，10 张照片 | 每张都自动读到 90 个编号，更新前后 96 个孔位的结果一致 |
| 21 个管码，2 个照片文件 | 确认建议网格后，每个文件都映射了 21 个编号。其余 75 孔保留待复核，其中 9 孔提示疑似有标签 |
| 54 个管码，1 张照片 | 确认建议网格后映射了 54 个编号，保留其余 42 孔 |
| 手机拍摄，带码样本间隔摆放 | 操作者实测触发四角辅助定位，确认网格后可正常识别 |

以上记录反映这批照片的读码和定位情况。没有逐孔实物对照时，读码数量不能证明全部孔号正确。尤其要检查 A1 方向、第一排样本所在行和间隔两侧的孔号。固定机位可手动保存和套用网格模板，具体高拍仪型号尚未实机验证。

## 命令行使用

以下命令用于单图、批量处理和设备取图。命令行明细中的 `sample_id` 存放读到的管码。通过 `sample_info.csv` 匹配样本编号和交互切换矩阵是网页版功能。

### 安装与单图识别

仅使用命令行时，可在项目目录创建独立的 Conda 环境。

```bash
conda create -n ecc200 python=3.12
conda activate ecc200
python -m pip install -r requirements.txt
```

`requirements.txt` 固定了本次通过测试的 NumPy、OpenCV 和 ZXing-C++ 版本。
Pillow 和 pillow-heif 用于读取 HEIC 照片并校正 EXIF 方向。Windows 和高拍仪尚未实机验证。

在 `ecc200` 环境中运行示例。

```bash
conda activate ecc200
python code/main.py -i datas/simulation_real_1.jpg -o dir_work/example/plate.png
```

默认 8 行、12 列，以图片左上为 A1，从左到右、从上到下输出 A1～H12。
图片窗口按 `s` 保存原分辨率标注图、同名孔位明细 CSV、`_matrix.csv` 孔位矩阵和 `_unassigned.csv` 未分配结果表。
窗口只缩放预览，解码和保存都使用原图分辨率。

加上 `--no-show` 可以直接保存并跳过窗口。

```bash
python code/main.py -i datas/simulation_real_1.jpg -o dir_work/example/plate.png --no-show
```

### 漏读时如何处理

默认只重试未读孔，整图已解码的编号保持不变。使用 `--no-retry` 可关闭网格救援与逐孔补读。
原图无法建网格时，程序会增加 Otsu 二值图的定位点并尝试小角度校正，标记为 `auto_rescue`。辅助定位点的编号不会直接进入结果。
逐孔重试先测试原始裁剪、二值化、多角度旋转及形态学处理。证据不足且有候选或疑似有标签时再细分角度。
编号需通过孔位中心校验，在至少两种处理方式下读到相同内容，且没有冲突、跨孔重复或网格外重名。多个处理版本来自同一照片，无法替代独立复核。

- 在原命令后加 `--save-crops`，可将全部孔的 PNG 原图保存到 `*_crops/`。
- 打开 `*_review.html`，检查未确认孔位。先核对标注图的方向和网格，网格错误请重新定位。
- `presence_hint` 用中央区域边缘密度提示疑似空孔、疑似有标签或无法判断。只有人工确认才能标记为空孔。
- 填写复核人，选择确认空孔或人工录入，无法确认时保留待复核。点击下载复核记录，在下方命令中将 JSON 路径替换成实际下载的文件路径。

```bash
python code/review.py -i dir_work/example/plate.csv -r review.json -o dir_work/reviewed_01
```

复核记录与原始明细的 SHA-256 绑定，原表包含解码后像素的摘要。请勿先用 Excel 修改原表。
结果写入新目录下的 `reviewed.csv` 和 `reviewed_matrix.csv`。复核明细保留原值、原状态、操作人、处理时间和来源摘要。
不允许覆盖已有编号、重复录入编号或复用输出目录。需要补录时在原页面一次性提交所有决定，已下载的记录不会自动合并。
编号有前导零时，请在表格软件中按文本导入。

### 批量识别与同板多帧

```bash
python code/batch.py -i photos -o dir_work/batch_01
python code/batch.py -i same_plate_photos -o dir_work/frames_01 --same-plate
```

批处理按默认 8×12 读取目录第一层照片，每张保留独立的标注图、明细、矩阵和复核页。输出目录必须是新目录。
`summary.csv` 记录每张图的读数、未确认数、网格外结果和错误。耗时包含照片读取和识别，不含结果文件写入。
有单图失败时继续处理其余照片，结束时返回非零退出码，不合并。失败图可单独使用 `--select-grid`。

只有操作者确认照片来自同一块板、位置和方向未变时才用 `--same-plate`。换板必须分目录。
像素完全相同的帧、与首帧共同已读孔不足 20 个或一致率低于 95% 时拒绝合并。相似度检查无法保证同一板架。
`consensus.csv` 和 `consensus_matrix.csv` 仅接受至少两帧分别确认且无冲突的编号，少数异议也会拦截。未读孔仍留空。
多帧结果独立保存，不覆盖单张结果，不从历史编号补全。

### 拍照、视频与可选解码器

```bash
python code/capture.py --video plate.mp4 --count 5 --stride 8 -o dir_work/video_frames
python code/capture.py --camera 0 --size 3840 2160 --count 5 --stride 8 -o dir_work/camera_frames
python code/batch.py -i dir_work/camera_frames -o dir_work/camera_result --same-plate
```

只有显式运行摄像头命令才会打开指定设备。摄像头编号和请求分辨率需按实际设备选择，终端显示实际保存尺寸。
此处用 OpenCV 读取系统视频源。未验证特定高拍仪、厂商 SDK 或 Windows 取图。

以下选项默认关闭，单图与批量均可使用，额外依赖未纳入核心安装清单。

- `--dmtx` 使用 libdmtx 对证据不足的孔尝试灰度和 Otsu 两种解码。需可被系统找到的 libdmtx 原生库和 `pylibdmtx`。测试用版本为 0.7.8 和 0.1.10。
- `--obb-model /path/to/trusted.pt` 使用已安装的 Ultralytics 对剩余疑难孔做旋转框定位、透视校正和 ZXing 重读。仅加载自己信任的本地模型。权重未放入仓库。
- `--reconstruct` 配合 `--obb-model` 使用，针对 10～26 模块的偶数边长小型方码尝试重新采样。重建只能贡献一种方法，单独命中不会自动接受。

### 输出目录和格式

`-o` 可以直接指定目录（现有目录或无扩展名路径）。保存时会自动创建缺少的目录。

```bash
python code/main.py -i datas/simulation_real_1.jpg -o dir_work --no-show
```

该命令生成 `dir_work/simulation_real_1_mapped.png`、同名 `.csv`、`_matrix.csv` 和 `_unassigned.csv`。
无扩展名路径统一视为目录，例如 `-o results` 会创建 `results/`。
若想指定文件名，写完整扩展名，例如 `-o dir_work/result.png` 或 `-o dir_work/result.jpg`。
省略 `-o` 时默认输出当前目录下的 `saved_image.png` 和配套 CSV。
不支持的扩展名在启动时提示，不再等按下保存键才报错。

## 模块职责

- `web_demo/app.py` 提供照片预览、整图识别和辅助定位接口，`web_demo/src/` 包含 Vue 复核和导出界面。
- `code/main.py` 连接命令行输入、解码、孔位映射、显示和保存流程。
- `code/function/def_input.py` 负责参数解析、图片读取和手动选取角孔中心。
- `code/function/def_decode.py` 调用 ZXing-C++ 解码 Data Matrix ECC200。
- `code/function/def_grid.py` 计算码中心、拟合透视网格、保留完整孔位和异常状态。
- `code/function/def_alignment.py` 为网页估算四角位置，利用圆孔排列和已读管码校正网格，并校验手动调整的坐标。
- `code/function/def_output.py` 负责终端输出、孔位标注和命令行 CSV 导出。
- `def_crop.py`、`def_enhance.py`、`def_retry.py` 负责裁剪、增强、重试和去重。
- `def_obb.py` 提供可选定位与重建，`def_review.py`、`review.html` 生成本机复核页。
- `code/batch.py`、`code/review.py`、`code/capture.py` 分别执行批量与多帧、复核回填、设备或视频取帧。

## 自动映射的条件

自动模式先对中心坐标分行、分列，再拟合二维透视变换。它适用于完整入镜、
行列大致水平、每行每列至少有两个成功解码结果的规则孔板。
网格只提供孔位坐标，补读必须有当前图像的解码证据。

裁掉整行、强烈旋转、严重透视或整行整列漏读时，自动定位可能失败。网页会转入辅助定位，命令行可使用下方的 `--select-grid` 或 `--corners`。没有方向标记时无法自动判断孔板是否旋转了 180°，请核对叠加图。

### 命令行手动指定四角孔中心

自动拟合失败、方向不同或行列倾斜明显时，用 `--select-grid` 打开选点窗口。

```bash
python code/main.py -i datas/simulation_real_1.jpg -o dir_work/manual.png --select-grid
```

依次点击 **A1、A12、H12、H1 的孔中心**。请避开板架外边角和管码边角。
角孔没有标签时点击该孔的理论中心。右键撤销，Enter 确认，Esc 取消。
手动模式可以明确指定真实 A1 方向。保持四个角孔中心大致共面。

也可以直接提供原图像素坐标，跳过选点窗口。请将示例坐标换成照片中对应的四个孔中心。

```bash
python code/main.py -i your_photo.jpg -o dir_work/manual.png --corners 100 100 1200 100 1200 800 100 800 --no-show
```

小示例图 `ecc200_demo.png` 使用 2×2 网格。

```bash
python code/main.py -i datas/ecc200_demo.png -o dir_work/demo.png --rows 2 --cols 2
```

`simulation_1.png` 使用普通 QR Code，无法作为 ECC200 读码示例。

## 命令行孔位矩阵 CSV

保存时自动额外生成 `输出文件名_matrix.csv`，无需新增参数。
默认数据区为 **12 列、8 行**，列名 1～12、行名 A～H。包含标题后文件为 9 行、13 列。
单元格内容为对应孔位读到的管码。未读出、位置歧义、冲突或重复编号均留空，详情查阅逐孔明细表。
不会把后面的编号前移。矩阵尺寸跟随 `--rows` 和 `--cols`，也支持 2×2 示例图。

### 命令行状态和输出

CSV 始终保留全部孔位，默认共 96 行，不会因漏读而把后面的编号前移。
自动识别时只有 `decoded` 和 `recovered` 状态写入正式 `sample_id`。其他状态保持该列空白，已读取内容放在 `candidates` 列供核对。

| 状态 | 含义 | 图上显示 |
|---|---|---|
| decoded | 单一且位置符合网格的解码结果 | 绿色框、孔位名 |
| recovered | 逐孔补读通过，方法可查看 retry_methods | 蓝色 + |
| single_hit | 只有一种处理方式读出，需复核 | 红色 ! |
| unread | 没有成功解码结果，无法区分空孔和漏读 | 橙色十字、孔位名 ? |
| ambiguous | 标签中心偏离理论孔位超过间距的 35% | 红色框、孔位名 ! |
| conflict | 同一孔位有多个候选码 | 红色框、孔位名 ! |
| duplicate | 不同孔位读出相同编号，需复核 | 红色框、孔位名 ! |

网格外的读取结果单独保存到 `_unassigned.csv`，不混入孔位表。
重复运行相同 `-o` 会替换对应输出文件。输出图片不能与输入照片同路径。

## 检查

在项目根目录运行识别和启动器测试。若使用上面的虚拟环境，请先运行 `source .venv/bin/activate`。

```bash
python -B -m unittest discover -s tests -v
```

测试包含结果乱序、局部漏读、整行/整列漏读、轻微透视、手动透视定位、
同孔冲突、边界歧义、重复编号、越界结果和完整 CSV 导出。
合成测试证明映射逻辑，不代表真实样本编号已获人工确认。

网页开发与测试需要安装 `web_demo/requirements.txt` 中的依赖，并准备 Node.js 和 npm。

```bash
cd web_demo
python -B -m unittest test_demo
npm ci
node --test plate.test.js
npm run build
```

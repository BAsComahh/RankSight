# 桌面视频界面

Qt 是唯一的桌面视频客户端。它提供首帧注册、Live 几何查询、恢复候选审核和手动矫正、B08、单位资料与地形编辑，以及 Replay。安装、启动和交互见 [Qt 客户端](qt/README.md)。

```powershell
conda run --no-capture-output -n RankSight python -m frontend.qt inputs/Ja5-2RIOBXU_02-30-00_02-35-00.mp4 --seconds 30
```

`python -m frontend` 和 `python -m tools.sam3_registration` 使用同一个 Qt 入口。2026-12-09 退役独立图片、桌角及边界诊断工具，桌面检测和托盘拟合继续在视频流程使用。无窗口调用使用 [MatchApplication](../application/README.md)。

已完成注册可通过 `--registration DIRECTORY` 或 `--registration DIRECTORY/prompts.json` 载入，也可在注册页选择 `Load registration`。程序以存档帧开始，恢复原 ID、mask、绑定、标定和属性，并锁定注册。每次启动均创建本次 reference 和 history。

## 启动参数默认值

启动参数在 `frontend/arguments.py` 和 `frontend/qt/__main__.py` 定义，默认值如下。

| 参数 | 默认值／行为 |
| --- | --- |
| `video` | 必填，无默认视频 |
| `--audience` | 默认关闭。启动时打开独立观众窗口，可与 `--offline` 同用 |
| `--start` | 0 秒，选作注册首帧 |
| `--seconds` | 不限时，播放到视频末帧 |
| `--units` | `inputs/units.video_estimate.json`，ABC 测试目录；可由 A／B 导入替换 |
| `--inference-fps` | 1.0 Hz；源视频保持自身时钟／帧率 |
| `--preview-width` | 960 像素的初始画面宽度，提示仍用完整拉正帧坐标 |
| `--device` | 自动选显存最多的可用 GPU，无可用 GPU 时 CPU |
| `--segmentor` | `facebook/sam3`，初始分割模型 checkpoint |
| `--tracker` | `edgetam`，兼容参数，可省略 |
| `--tracker-model` | EdgeTAM 默认 `yonigozlan/EdgeTAM-hf` |
| `--tracker-cache` | `outputs/model_cache` |
| `--profile` | 关闭额外 GPU 同步计时 |
| `--output-dir` | `outputs/sam3_registration` |

界面确认桌角和物理尺寸，预填 72×48 英寸。托盘搜索固定 adaptive。稳定时复用矩形，重拟合时质心位移超过托盘短边 50% 则直接完整搜索。其余先用旧框拟合，失败时完整回退。追踪调度默认间隔 1 秒，worker 在可提交时处理最新未消费源帧。`--inference-fps` 可调整上限，`--tracker-model` 覆盖 EdgeTAM 权重。

试运行设置见 `application/config.py`。持续缺失门槛为 10 秒，EdgeTAM 单次自动恢复采用相似度 0.70／分差 0.10。正面由注册时手动标记，播放时清除活动正面。托盘稳定复用要求质心移动不超过短边的 5%，且原图 mask IoU 至少为 0.90。动作记录的启动阈值为 30 mm／30°，停稳阈值为 4 mm／4°，停稳时间为 5 秒。

## UI 重构设计与 Qt 接入（D33／D34）

Qt 的竖排信息卡和右半环沿用[设计截图](../docs/ui-archive/unit-info-reference.png)，边缘通过整体限位／缩放保持格式。Distance 数值直接标在测量连线上。Distance、LOS 和 Move 使用底部单行控制栏，悬停预览结果，点 `Details` 滚动查看并复制完整明细，按 Esc 先关闭明细。LOS 和 Move 期间隐藏信息卡和引线，保留四个正面箭头。Move 的命令菜单向上展开，悬停占地区域查看落点和转向路径。

Live Move 在派发前读取 [MOVE_PARAMETERS](../application/config.py)，将参数快照传给工作线程，按参数名、类型和值检查请求是否仍有效。默认按 12.7 mm 站距、7.5° 基础角、突变处 3.75° 采样，Advance 按位置和角度分格轮询一轮。配置改变会使旧结果失效。工作线程打包只读 `SpanBatch`，发布和前端读取复用同一批数组，悬停只展开选中路径。详见[规则接口与采样限制](../components/game_rules/README.md#movement-preview)。

Qt 的 `MatchClock` 在窗口线程驱动一次比赛更新，`MatchBridge` 负责注册输入和分层发布，`Workflows` 负责辅助流程命令和编辑草稿。视频、静态叠加、交互绘图与时间提示可独立刷新，播放时保持控件、单位列表与未提交字段稳定。回放使用冻结场景，比赛源仍由应用推进。离线查看器有独立的只读时间轴。调用接口与模块职责见 [Qt 窗口与发布边界](qt/README.md#窗口与发布边界)。

应用核心按 D35／I14 迁出主体，以 `292dc30` 保存阶段 checkpoint。Qt 通过 application 命令及快照工作，验收状态见 [TODO I14](../TODO.md#7-叠加层与解说交互)。

2026-11-10 确认先设计、再实施。操作者控制台保持视频为主。点顶栏 Audience 或启动时加 `--audience` 打开 `AudienceWindow.qml`，自动跟随 Live／Replay／What-if 或离线 Timeline／History。共享的 `UnitBriefCard.qml` 在观众端只读。按 `F11` 或双击切换全屏，`Esc` 退出全屏。展示范围见[观众窗口](qt/README.md#观众窗口)。

D34 最初选择底部抽屉，当前查询使用 40 px 单行底栏。日常默认 Select，直接点单位展开环形 Move／Distance／LOS 及详情，不保留 Selected unit 下拉和重复尺寸／朝向字段；不确定项只按需显示 Estimated: mask／facing／mask + facing。手绘稿后的单位选中交互已认可为设计基线：左侧只读 Damage／Speed、右侧半环动作，菜单固定而选中框继续跟踪。Damage 编辑待后续；该版 Live 主交互现已接入 Qt，并完成受控主路径检查，后续辅助流程见 Qt 操作说明。

[单位半环／底部抽屉原型](../docs/ui-archive/unit-radial-console.html)保留样例交互及观众窗口、What-if 草图。正式操作见 [Qt 客户端](qt/README.md)。

## 操作流程

1. 自动检测首帧桌角，需要时手动修正。确认桌角和物理长宽后，程序拉正棋盘。
2. 在 Registration 里添加正／负点（或使用手绘 Rectangle／Four corners），导入 A／B 军表并绑定类型，并可按需使用 Terrain 标注地形。托盘尺寸来自 PDF 推导或目录，绑定确认当前 mask 后才拟合目标托盘。
3. 用 `Front`／`F` 登记可用托盘的初始正面。`Save`／`S` 保存一次并锁定注册，`Start video`／`Space` 初始化所选追踪器后开始播放。Reset 开启新注册。

直播的 Mask 和 Geom 各有观测时间。传播先发布 mask，托盘由独立 CPU worker 用同帧图像和 mask 拟合。Live 中跟踪有效、当前 mask 非空且拟合失败时，同标定接纳位置能通过有效标定反投影的单位进入遮挡态，以带实例 ID 的虚线托盘框表示。Live Distance、LOS 和 Move 可以使用该位置，结果标明遮挡态来源。`Masks`／`Trays` 控制显示，后台持续更新托盘。历史记录使用当前接纳几何。

## 结构

```text
frontend/__main__.py                 Qt 兼容启动入口
frontend/qt/                         Qt Quick 控件、窗口、画面和工作流适配
frontend/qt/what_if_view.py           推演画布、虚拟单位选择与手势
frontend/arguments.py                视频命令行参数
frontend/presentation.py             单位不确定项的展示判断
frontend/shared/layers.py            查询几何叠加
application/app.py                   无窗口比赛入口、tick、快照、reset／close
application/session.py               源时钟、调度、注册归档接纳及历史生命周期
application/diagnostics.py           运行日志、故障栈与进程／GPU 内存探针
application/task_worker.py           模型加载与串行任务
application/registration.py          点草稿、绑定、目录和一次 reference 发布
application/calibration.py           自动桌角分析、初始标定与独立 B08 事务
application/recovery.py              手动候选和目标确认
application/automatic_recovery.py    单次搜索、预算和审核阶段
application/geometry.py              同帧查询捕获、合并调度和结果版本
application/scene_editing.py          资料／地形／初始正面修改及失效
application/replay.py                历史索引／场景读取及游标
application/what_if.py               独立布局、刚体编辑、撤回和规则查询
application/config.py                运行参数、模型门槛和项目根路径
application/contracts.py             FrameRef、命令回执与冻结快照
components/video_io/source.py        视频解码、帧号和源时间
components/game_data.py              本局共享数据、观测快照及矩形状态历史
components/history.py                独立后台历史写盘与按单位／源时间索引读取
components/motion_history.py         起终点停稳动作识别及缺口记录
components/replay.py                 固定读取边界下的动作索引与历史场景重建
components/sam3/video/predictor.py   已有 SAM 模型与官方会话接口
components/registration/             单位表、mask 切图及最终快照保存
components/boundary_detection/table.py  可复用桌角检测接口
components/boundary_detection/tray/  已有托盘拟合及批量适配
```

每个 Qt 窗口使用一个 `MatchApplication`。应用持有比赛状态、源时钟、几何和历史，Qt 通过命令与快照接入。恢复、B08、Replay 和 What-if 期间，核心继续推进源时钟。接口说明见 [application](../application/README.md)，Qt 文件导航见 [Qt 客户端](qt/README.md)。

本次核对了 Meta 官方跟踪源码、HF 文档和实际安装的 Transformers `5.18.0` 会话接口，继续使用现有提示更新和传播方法。参考：[Meta 跟踪源码](https://github.com/facebookresearch/sam3/blob/main/sam3/model/sam3_tracking_predictor.py)、[HF 视频接口](https://huggingface.co/docs/transformers/model_doc/sam3_tracker_video)。目录拆分、图层开关及托盘结果衔接属于项目集成。

首帧准备调用公开的 `get_image_features` 和会话缓存方法；缓存键按本机后端源码对接，未添加虚拟对象或点提示。注册界面中的 `R` 仍回到同一首帧、保留已确认桌角，重新准备 SAM 会话；不会重新加载已就绪权重。

## 本局共享数据

[GameData](../components/game_data.py) 定义在一个文件中，每个工作流独立创建实例，不使用模块全局单例。新增公共业务数据在该类中增加明确字段，现有结构为：

```text
MatchApplication 内部的 GameData（不作为 UI 接口公开）
  board              原图大小、桌面毫米尺寸、桌角和 Homography
  units              UnitRoster：类型、单位实例、属性及 object_id 绑定
  rules              RuleState：人工／外观估计正面及地形
  current            最新显示帧、匹配的推理帧／结果／源帧时间、显示版本
  history            近 5～5.5 分钟矩形／状态缓存（另保留未写盘条目）
  history_store      当前注册的后台 SQLite 写入器，不属于分析快照
  global_history     进行中与近期的平移／旋转事件缓存
  motion_recorder    由有效几何源帧推进的事件识别器，不属于分析快照
  calibrations       各版本标定、源帧及 reference 来源
  tracking           按稳定 unit ID 保存可见性、缺失计时与失败锁定
  reference_folder   已完成注册的保存目录，也是注册锁定依据
```

`data.accept_observation(prediction, frame, metadata)` 接纳同一源帧的结果；运行层核对任务 generation 后接纳后台结果；注册控制器在成功保存后启用失败判定和该次历史写入器。后续接纳传播结果或人工修改状态时记录历史。每条历史含独立 `sequence`、`kind`、接纳／操作时的 `frame_index`／`timestamp_seconds` 和几何自身的 `observation_frame_index`／`observation_timestamp_seconds`。两者可能不同，迟到几何不会把当前人工状态写到过去，也不能当作新的几何采样。按本局 `unit_id` 索引的 `units` 保存 type、有效属性、源坐标 `corners_source`／`center_source`、派生 `corners_mm`、`position_status`、追踪状态／可见性和 `state`（含 engaged／wavering／facing）。未知值保留 null，无有效托盘为 null／unavailable，available 不是准确率判断。相同源帧和内容不重复追加，同帧不同编辑按 sequence 保序。

`app.snapshot()` 发布冻结展示数据，图像／mask 共享只读引用；查询在应用内捕获同帧场景与来源信息，历史回放使用自身固定读取边界。Space／Q 清除工具并回到最新实况。R 清空当前观测、绑定及短缓存，保留类型目录、桌面标定、原有地形及旧数据库；旧待写批次继续重试。矩形历史包含 `calibration_version`，对应最终坐标变换和尺寸保存在数据库与 `data.calibrations` 中，旧历史不随重新标定改写。

## 短长历史存储

完成注册后，该次 reference 输出目录新增 `history.sqlite3`。现有 reference 文件不重写，数据库不存逐帧 mask／图像或选桌角中间记录。独立后台任务持续事务写入观测、人工状态／规则输入及最终标定版本；不占用模型队列。按接纳／操作源时间保留至少 5 分钟内存缓存，以 30 秒块淘汰已确认写盘的旧条目，正常约 5～5.5 分钟。

磁盘不可写／被锁时，各页面底部显示英文 `History not saved`，终端记录路径和原因；直播继续，每 5 秒重试。未写盘数据保留，内存可暂时超窗，恢复后再裁剪。关闭时等待在途批次并作最终写入尝试；若故障持续，会在终端报告尚未保存数量，退出后无法保证这些内存数据保留。

独立读取基础接口无需模型、UI 或 GPU：

```python
from components.history import read_unit_history, read_history_context

records = read_unit_history("outputs/sam3_registration/frame_.../history.sqlite3",
                            "A1.1", start=30, end=90)
context = read_history_context("outputs/sam3_registration/frame_.../history.sqlite3")
```

时间区间为包含两端的**接纳／人工操作源秒数**，每条返回记录只含指定单位，几何观测源时间另见 `observation_timestamp_seconds`。这些磁盘读接口只见已提交记录。回放组件另外合并打开时捕获的内存更新，见下方回放说明。全局事件与局部片段读取见下节，整场续赛恢复仍待实现。

## 全局移动与旋转事件

H03 用同一实例的两次停稳位姿确认动作。位移过门槛时生成含净转角的 Move，其余动作仅在转角过门槛时生成 Rotate。配置见 [config.py](../application/config.py)。

```python
MOTION_POSITION_TOLERANCE_MM = 30.0
MOTION_ROTATION_TOLERANCE_DEG = 30.0
MOTION_SETTLE_SECONDS = 5.0
MOTION_POSITION_SETTLE_MM = 4.0
MOTION_ROTATION_SETTLE_DEG = 4.0
MOTION_MAX_SETTLE_GAP_SECONDS = 3.0
MOTION_MIN_SETTLE_SAMPLES = 3
```

平移看托盘中心，旋转看无向托盘轴。离锚前的最后一次稳态观测为起点，停稳窗口至少有 3 个不同源帧、跨度至少 5 源秒、相邻间隔至多 3 秒。任意两帧在 4 mm 和 4° 内才继续累积证据。最接近窗口中位数的实测位姿为终点，窗口起点是步骤时刻。净变化未过门槛时保留原锚点。同帧刷新、人工改状态和推理等候不增加观测。

前后姿态投影到同一毫米平面比较。旋转在固定基准逐帧解绕并保留转过的对称周期；缺口或标定换轴时只估计 180°／90° 周期内的最短转角。兼容重标定保留动作锚点，起终点及选图各存原版本。

遮挡、几何失败和同 ID 恢复只清空停稳窗口，保留锚点。被移除、几何基准不兼容、模型错误、R 或关闭时，尚未确认的离锚动作记为 `interrupted`。完成和中断事件随局部观测同事务写盘，仍支持失败重试。新库为 v2，v1 局部历史及旧档的 `ongoing` 状态仍可读。

```python
from components.history import read_motion_events, read_event_history

events = read_motion_events(history_path, "A1.1", start=30, end=90)
segment = read_event_history(history_path, events[0]["event_id"]) if events else None
# segment["event"] 是事件，segment["records"] 是对应的原始单位局部记录。
```

事件区间筛选使用**几何观测源时间**，返回与闭区间相交的事件。上一节局部记录的时间筛选使用接纳／操作时间。片段通过序号关联，包含停稳确认及中断证据；源坐标事件允许跨标定，每条局部记录保留原版本，旧事件仍按原单一版本边界读取。不同单位的事件可以引用同一批记录。这些磁盘接口只见已提交结果。

## 离线结果查看

以 `python -m frontend.qt VIDEO --offline RESULT_DIRECTORY` 打开已处理结果。**Timeline** 连续播放源视频，叠加最近一份 1 Hz 观测，同时标出视频帧和观测帧。**Space** 播放／暂停，速度可选 **0.5×–4×**，**←/→** 向前后跳 5 秒，也可拖动进度条。未处理的尾段仍可定位并有提示。打开 **History** 会暂停 Timeline，随后按离散动作步骤切换。可切换 Masks／Trays／Labels，隐藏 Trays 时 Distance 仍使用当前观测的有效托盘。入口只读且不加载模型。批处理方法见[应用说明](../application/README.md#offline-results)。

## 历史棋盘回放

播放页点击 `Replay` 打开本次注册的历史，默认定位最后一个已完成动作；没有已完成动作时为初始 Step 0。关闭重开会重新定位到当时的末步。回放占主画面，以毫米平面中的矩形和实例 ID 表示单位。后台的视频源、追踪和历史记录继续运行。点击 `Back to Live` 或按 `Esc` 返回最新实况。

每个新动作只在其停稳窗口内比较同帧 mask 和托盘，挑选框内覆盖好、框外溢出少的拉正截图。暂存停稳窗口中的可用候选帧，选中帧在动作完成后后台写入本次注册的 `replay_frames/v版本_s序号.jpg`。截图按对应源观测绘制整盘矩形和 ID，动作箭头和旋转提示以事件确认位姿为准。读不到截图时尝试独立解码其源帧，无合格画面则回到终点，仍无图就显示基础棋盘和 `Step image unavailable`。Step 0 与已保存的旧动作继续按原终点图读取；2026-12-09 退役标定中断后的旧事件重建；回放直接读取已保存的完成事件，可独立解码当时源帧。

- 初始注册为 Step 0。每个已完成 Move 或 Rotate 各占一步，按动作结束的几何源时间排序。同一结束时间先列 Move，再列 Rotate，并保留各事件的独立身份。
- `Previous`／`Next` 按钮、`←`／`→` 或 `A`／`D` 切换步骤。回放中的 D 用于下一步，实况中的 D 仍用于测距。首尾会停在有效步骤范围内。
- Move 的摘要包含显著净转角。当前动作的实例会高亮，步骤列表只包含完成事件。
- `Refresh` 重新捕获最新历史边界，并按事件 ID 保留当前选择。打开后步骤列表固定，后台新增动作会在刷新后出现。
- 有选中截图时显示该帧的完整观测与标定版本，回退时显示动作终点。页面分别标示步骤时刻、实际截图的观测时间和状态记录时间。不可用或已移除单位列出 ID，有效单位使用当时的矩形。

读取由独立后台任务执行。`capture_replay_inputs(data)` 在运行层线程捕获源路径、序号边界、近期记录与事件更新，`read_replay_index(inputs)` 合并磁盘与内存并形成步骤列表，`read_replay_scene(index, step_index)` 按终点及可用的截图序号读取整盘记录。超过内存窗口的场景从 SQLite 按需读取。初始注册名单固定，因此旧场景可按实例 ID 与序号使用既有索引定位。

首次写入尚未完成或磁盘不可用时，完整内存记录可直接构建回放。如果较早记录已经淘汰且磁盘无法读取，页面显示读取失败，保留刷新和返回入口。R 开始新注册并清理回放，过期读取结果通过会话与请求版本过滤。

当前提供本次注册的离散切步。外部比赛选择、时间滑块、自动播放速度与运动插值保留在 TODO 中。v1 历史没有动作事件，可通过读取接口查看初始棋盘。

容差是尚未视频调参的初值。净位移／估计净转角不是实际路径长度，往返也可能形成净变化为零的事件。矩形轴有 180° 歧义，近方形另有 90° 歧义，无法保证识别所有真实转身。容差须为正有限数，旋转容差须小于 45°；采样稀疏或变化小于容差时，事件可能延迟触发或提前判断停稳。

## What-if 假设推演

在 Live 或 Replay 显示步骤时切到 What-if。主画布改用进入时的局面，右侧为虚拟单位名单。拖动托盘、旋转角点或临时移除单位，再测距离、查 LOS 或按 Move 候选落子。所有改动只在当前沙盒生效，切回 Live 显示最新帧，切到 Replay 重新读取正式历史。离线查看器保持只读。操作见 [Qt 控制台](qt/README.md#what-if-操作)。

## 追踪失败判定与只读名单

完成注册后启用持续无 mask 判定。修改 [config.py](../application/config.py) 的 `TRACKING_DISAPPEARANCE_SECONDS` 可调整缺失阈值，默认 10 秒，须为正的有限数；程序启动时读取，不新增设置控件。首次无有效 mask 的源视频时间保存为 `disappeared_time`，不同源帧的后续缺失观测才推进计时。阈值前恢复非空 mask 自动清零；单纯卡顿、同帧刷新和显示冻结不累计新的失败证据。

`app.snapshot().tracking[unit_id]` 保存 `visibility`（最近一次是否有非空 mask）、`status`（tracking／pending／failed）、`disappeared_time`、最近观测帧／时间／标定版本及 `last_accepted_position`。最后位置有自己的源帧与版本；它表示按当前业务假设曾被接纳，不是测得的身份置信度。显式 `routed=True`／`removed=True` 的属性令记录不在场并排除失败名单；Live Units 已提供两步 Remove／Restore 入口（H05）。

Qt 的 A／B 关注栏显示 Estimated mask 和待审核候选。失败后原追踪器须连续三次推进源帧与源时间并通过 CL06 面积门控的可用主观测才解除失败（试用期扣留掩膜与几何）；若恢复写回已在后端消费后出错，该 ID 仍保持失败锁定，须经显式恢复成功才解除。有 mask 但拟合失败时，位置几何单独标记不可用。

EdgeTAM 失败实例先进入内部 Missing；`recovery_phase=queued/searching` 时不列入人工名单。串行 worker 进行一次 SAM 文本搜索与 DINO 匹配，全部当前 Missing 参考用于防止实例竞争，但只有本轮 queued 实例收到尝试；不按帧重复搜索。每个正常邻体的 `max(交集/候选面积, 交集/邻体面积)` 和正常掩膜并集占候选的比例都须严格 `< 0.20`。原始未裁剪候选用于外观评分和 Missing 竞争，写回与审核提示扣除占用像素。`--auto-recovery-overlap 0.0` 可在消融时恢复单像素重叠即拒绝。其他实例争同一／重叠候选也不自动分配。可靠结果按原 ID 在同一观测帧接回；其余转 `review/manual` 并显示 A／B 人工名单。R 清空阶段，B08 作废旧候选并保留原 ID／失败锁。恢复不解锁首帧注册。

通过 `Recover units` 进入候选审核；有候选时显示黄色 mask，`Correct` 确认、`No / Search again` 发起一轮新的单次搜索。`Clear / Retry` 丢弃候选并进入正负点手动补标；取消保留失败状态。候选尚未被接纳时持续传播但不写有效历史，一旦消失就作废；不能用旧确认接纳新候选。No 尚未实现跨帧排除被拒目标，因此可能再次提出同一区域，规则见 [CL08](../待澄清列表.md#cl08-单次自动尝试与-no-后的候选排除)。

配置位于 `application/config.py`：`AUTO_RECOVERY_ENABLED`（默认 True，仅 EdgeTAM）、`AUTO_RECOVERY_SIMILARITY=0.70`、`AUTO_RECOVERY_MARGIN=0.10`、`AUTO_RECOVERY_PROMPT="miniature"`、`AUTO_RECOVERY_DETECTION_THRESHOLD=0.30`。相似度与分差是用户选定的试运行门槛，不是概率或准确率；单个候选缺少第二名时交人工。SAM 文本模型与 DINO 在启动的串行加载阶段准备，加载失败保留普通追踪与手动路径，之后失败实例直接请求人工。搜索／确认期间源持续播放。原图匹配证据不足时会用同一批合格候选做一次 2D 转正补查。仍按 0.70／0.10 和占用／竞争规则判定，额外推理可能增加观测年龄。

## 不停播的手动恢复（EdgeTAM）

直播中选中原单位，点半环红色 `Correct` 发起主动矫正。`Recover units` 提供失败单位和自动候选审核。右侧可操作卡片对应本局已有实例。

1. 在直播画面左键点目标，SAM 生成初始 mask，独立 Edge 候选继续传播。之后左键正点、右键负点；等待一次补点结果期间不接受更多点，源和显示继续运行。
2. 满意后将原 ID 标签拖到黄色候选上；拖放就是确认，成功后返回实况，一次接回一个。候选丢失时不能提交，拖到其他正常单位占用的位置会被拒绝。
3. `Clear / Retry` 清空候选重来；`Cancel`／Esc／Q／Space 放弃未确认草稿。切工具、回放、B08 和 R 也会使草稿失效，迟到结果不生效。提交中的草稿按钮暂不可用。

**拖放前原关联仍照常记录和参与规则。** 取消主动纠错不新增失败或历史缺口，原本已失败的单位仍失败；这些是 D31 的明确选择。成功只解除目标的失败锁并清缺失计时，保留原 ID／属性／旧历史／初始参考。接回时清除目标的旧正面。运行期人工正面补充仍待 F06，方向未知时相关规则可能不可用。托盘拟合失败仍单独标为几何不可用。

候选显示观测时间；恢复计算可能增加观测延迟，但不停止视频源。手动点按实际已显示帧采样，确认前先让正常追踪与候选对齐，按同一帧正常 mask 检查占用，再接回原 ID；片尾也可使用。历史区分 `manual_recovery`、`reviewed_recovery` 与 `automatic_recovery`，保留操作／观测两种源时间和标定版本，保留目标动作锚点，清空其停稳窗口。接回后须重新停稳才确认动作。图库追加及其他后端的恢复尚未实现。

## 比赛中重新标定

在 Live 的流程工具栏点击 `Recalibrate`。

1. 按固定相机理想假设处理，直接显示持续播放的原始源画面；源时钟和旧标定下追踪继续。不执行相机运动检测，不因纹理不足拒绝进入或自动清空角点。打开时取消其他工具的未保存草稿。
2. 选定四角并提交桌面尺寸后，应用等待最近有效观测和同帧源图，将 mask 映射到新拉正图，以原权重创建独立新会话。保留 object ID 和单位绑定，新托盘按实际尺寸拟合。
3. 新会话成功后切换标定，显示使用最新源帧，源时钟不重启。旧会话在成功前一直保留；准备新会话占用原串行模型队列，可能增加观测延迟，画面仍持续播放。
4. Esc／`Cancel / Return` 随时取消，包括初始化过程中；取消或被新一轮标定替代的结果不接纳。失败保留旧会话／标定，并持续显示失败原因，允许重试。地形和正面从原视频像素锚点投影到新标定；正面重新关联矩形轴并标为估计。

相机稳定是当前假设，运动检测及其专用配置已移除；桌角自动检测与手动选四角仍可使用。片尾主动发起 B08 时可请求迁移所需的同帧观测，不自动重启视频，也不加入通用片尾补算。

原 reference 保留初始图像与坐标来源，不重复导出。每次成功建立新标定递增版本，R 从最近一次标定帧重新注册，避免将新变换套到旧开局画面。原视频区间的结束位置保持。

迁移只使用当前可用 mask；完全丢失或移出旧画面有效范围的单位保留资料及历史，但不会凭旧位置补出新 mask，界面显示 `No tracking masks`。全部单位都无可用 mask 时拒绝应用，可取消后选择较清晰的帧重试。这不是 ID 恢复；仍需检查 mask 是否对应正确单位。源坐标接续沿用相机与桌面内容固定的理想假设；实际移动相机不属于单纯重选四角，不能把不同视角的原像素当作同一物理位置。

## 游戏信息与规则工具（首版）

当前采用 `KoW4 mini` 规则子集，提供托盘最近距离、基础 LOS 和普通移动／At the Double。冲锋、完整射击判断和自动战斗结算未加入；EdgeTAM 单次自动 ID 恢复已接入，见上文。规则来源与限制见 [game_rules](../components/game_rules/README.md)，需求核对见 [审计记录](../docs/Game%20information%20requirements%20audit.md)。

先在桌面设置里确认物理尺寸并在 Registration 完成 mask、类型和初始正面登记。直播中可在单位信息卡点 `Info` 编辑规则资料。Terrain 在未锁定的 Registration 工具栏。依次添加顶点，右键撤点，通过 `Save polygon` 填写资料。Live 和 Replay 只读显示已保存的地形。

单位半环提供 Distance、LOS、Move。Distance 在线上显示读数，LOS 和 Move 在 40 px 底栏显示摘要。Move 先选临时正面，切换命令保留方向，切换单位重选方向。青色表示已采到路径的终点占地，场景不完整时改用琥珀色虚线。具体交互见 [Qt 客户端](qt/README.md)。

按 2026-12-19 用户决定，Live LOS 与 Move 在选正面时、Distance 在选第二个单位时固定规则场景。底栏的 `@时间` 表示托盘观测时间。播放和追踪继续，换正面或移动命令沿用原场景。点 `Refresh` 或重选同一测距目标可更新快照。刷新被拒绝时保留原结果，悬停可读完整原因。Space／Q 清除工具，注册保持锁定。规则计算使用独立后台线程，已清除或换标定的查询不会接纳迟到结果。Move 将每个合法落地区间的托盘占地合并显示。悬停可预览目的托盘、正面和转向路径。未着色区域仍可能存在漏采的路径。

Qt 规则资料和地形表单打开时，源播放、追踪与历史继续。编辑提交通过应用命令校验所属会话及标定版本。

LOS 找到清晰采样线时提供证据；没找到只能返回 `Uncertain`。原型只在目标完全不在前方弧时直接返回 `Blocked`；场景存在未拟合单位时不会将该不完整场景的射线升级为确定清晰。Hill、地形内外及 Height 等仅按已登记区域计算，未登记障碍仍可能改变结果。

当前支持普通单位、War Engine 的部分例外以及 Fly／Pathfinder／Leaper。Individual 移动暂不可用，未支持特殊规则会显示警告。单位定位和规则输入未做实际视频精度评估；视频采用第三版或其他规则包时不可当作第四版完整裁决。

### 注册正面

首帧使用 Set Front（F）标注已接纳托盘的正面。完成注册时与同帧几何一并保存，载入归档时恢复；开始播放后清除活动正面。2026-12-09 退役运行期 DVMNet 正面估计，试验设计与结果见 [项目思路](../项目思路.md#2026-11-10dvmnet-首次接入与证据按需调度前)。

## 追踪优化实验选项

正式客户端固定 adaptive：质心及 mask IoU 满足稳定条件时复用上一接纳矩形。需要重拟合时，超过托盘短边 50% 的质心位移直接触发完整搜索，其余先局部拟合再按需回退。更换类型尺寸／标定或 R 重置不复用不兼容的旧解。底层 full／local 接口保留作无窗口对照，不再提供客户端 `--tray-search` 参数。界面分别显示 SAM 操作与托盘耗时。

`--profile` 开启 SAM3 GPU 分段同步并导出任务计时到终端给出的 `outputs/tracking_comparison/sam_.../`；额外同步可能影响速度，和正常模式分开比较。候选后端记录包含后处理／回传的操作总时延，不伪造细分 GPU 时间。

SAM3 负责首帧提示分割，EdgeTAM 负责后续视频传播。两者在启动时加载，首次播放交接 masks 后才启动视频源时钟。候选初始化和重置由同一工作线程串行执行。设置、权重来源和启动命令见 [tracking](../components/tracking/README.md)。LK 已移除。

2026-11-08 已完成现有播放后入口的持续显示／不停源改造。首帧注册仍按原约定编辑并一次保存；手动恢复、单次自动搜索及候选审核于 2026-11-09 接入。自动门槛的准确率验证、拒绝排除及已确认的 What-if 布局见根目录 [待澄清列表](../待澄清列表.md)。

桌角自动检测失败时可重试或手动选四角。手动输入优先于迟到的自动检测结果。

# 独立观众窗口设计（D33 / I13）

> 2026-12-19 用户修订。观众窗与操作端按各自视口缩放测距实线和圆点，深色描边、亮青色内层，端点重合时画单点。已取消卷尺刻度和端帽。观众窗跟随结果，Refresh 仅在 Live 操作端提供。下文保留当时的设计记录。

日期：2026-12-19  
状态：方案 1 已实现并通过 CPU 离屏检查。原生双屏、OBS 采集与实播性能仍待核对。

## 1. 目标与边界

为实况解说、OBS 窗口采集与副屏投屏提供独立的只读 **Audience Window（观众展示窗口）**，与主操作控制台（Operator Window）共享同一个 `MatchApplication` / `OfflineViewer` 实例和 `QQmlApplicationEngine`，在控制台同一批通知中同步模式。关闭时停止观众图层渲染和取图。

已确认的核心产品决策（2026-11-10 D33 + 2026-12-19 确认）：
1. **自动模式同步**：观众窗口自动跟随控制台的 `Live` / `Replay` / `What-if`（以及离线查看器的 `Timeline` / `History`），不设单独的“手动发布”开关。
2. **后台维护不穿帮**：播放时进入 `Recovery`、`Recalibrate` 或打开 `Unit information`，观众保持已提交的 Live 棋盘。隐藏候选、角点、表单、选中高亮及查询。Debug snapshot 会暂停源时钟与结果接纳，观众看到同一暂停时刻的干净棋盘。Terrain 编辑属于注册期。
3. **赛前纯净帧**：`Table setup` 与 `Registration` 阶段，观众窗口只透传原始视频帧，不叠加任何角点、SAM 掩膜、草稿托盘或角标。
4. **图层联动与严格隔离**：
   - `Trays`、`Labels`、`Terrain` 与总开关 `Overlays`（快捷键 `O`）跟随控制台联动，减少解说操作负担。
   - **`Masks` 锁死为操作端排障专属**：无论控制台是否开启 `Masks`，观众画面永不显示分割掩膜。
   - 操作端控件（顶栏、工具条、右栏列表、半环菜单、`Info` 按钮、四向朝向选择箭头、`LiveConsole` 底栏、错误/调试横幅、What-if 旋转/拖拽控制柄）全部禁止出现在观众窗口。
5. **解说结果同步**：
   - 点选单位时，观众端同步显示**纯只读版属性卡**（无 `Info` 按钮、无半环菜单、保留数值与特规及引线，同步操作者拖动后的卡片位置；仅在 Select 或尚无读数的 Distance 显示卡片）。
   - `Distance`（标定卷尺 + 英寸/毫米读数）、`LOS`（绿/红高亮 + 视线）、`Move`（可移动范围）结果同步展示；等待点击朝向箭头期间不展示可点击箭头按钮。
6. **广播角标（方案 A）**：
   - `Live`、`Registration`、`Table setup` 保持 100% 纯净无角标、无顶边色条。
   - `Replay` / `History`：左上角浮一枚深色半透明玻璃角标（如 `● REPLAY · Step 3 · Move · A10`），顶边配 2 px 紫色细色条。
   - `What-if`：左上角浮一枚深色半透明玻璃角标（`● WHAT-IF · Tactical preview`），顶边配 2 px 品红细色条。
7. **开关、OBS 与双屏体验**：
   - 主控制台常驻顶栏新增 `Audience` 开关按钮（带显示器图标，开启态清晰高亮）；CLI 新增可选 `--audience` 启动参数（Live 与 `--offline` 均支持）。
   - 窗口默认标题 `RankSight - Audience`，默认尺寸 `1280×720`（可自由缩放，分辨率留待后续实播确认），纯黑无干扰底色。
   - 支持 **`F11` 或双击画面** 在当前显示器切换无边框全屏，`Esc` 退出全屏（不关闭窗口）。
   - 关闭观众窗口（点关闭按钮或再点顶栏 `Audience`）不影响主窗口、源播放与追踪；关闭主控制台时连带销毁观众窗口。
   - 观众窗口 100% 只读被动展示（点击/悬停不触发状态修改，也不因鼠标路过展开无关单位名牌；仅选中、目标和回放当前动作单位展开全名）。

---

## 2. 同引擎按需发布

`Main.qml` 托管独立的 `AudienceWindow.qml`（`Qt.Window`，`transientParent: null`，最小 640×360）。顶栏宽度达到 1000 px 时显示图标和 Audience，较窄时使用 30 px 图标按钮，保留提示和无障碍名称。注册副标题只占操作按钮剩余的空间。启动参数只传给 `create_window(..., open_audience=False)`，隐藏启动时两个窗口均不显示。

`MatchBridge._stage_audience()` 在操作端图像和控制台数据就绪后、统一发送信号前运行。两窗共享一个比赛实例和 `MatchClock`。开窗及缩放直接使用已发布的快照，不调用 `present()`、`tick()` 或操作端的 `setViewportSize()`。独立的 `setAudienceViewportSize()` 接受实际绘制区域的正宽高。

| 控制台状态 | 观众视频 | 观众叠加与交互 |
| --- | --- | --- |
| Table setup、Registration、注册期 Terrain、保存锁定 | 明确取原始 `state.source_image` 和其尺寸，即使主窗已拉正 | 无图层、名牌、卡片、读数和角标 |
| Live、离线 Timeline | 共享主窗拉正图 | 独立无掩膜静态层和名牌。同步焦点与查询，测距视口不同时单独绘制卷尺，其他情况共享主窗交互图 |
| Recovery、Debug、单位资料 | 共享主窗拉正图 | 仅已提交的托盘、地形、名牌。清空选中、目标、焦点和 LOS 透明目标集合，撤下交互层 |
| Recalibrate（B08） | 单独发布 `state.current.frame`，主窗使用原图 | 用 `replace(state, stage="playback", mode="live")` 只读投影沿用已提交地形与同标定保留托盘。其余同维护状态 |
| Replay、离线 History | 共享回放已合成的棋盘 | 复用 `replay_view.badges`，清空两张旧叠加图。紫色角标取自 `replayInfo`，支持 Step 0、载入、空历史、错误，隐藏错误原文 |
| What-if | 共享沙盘背景 | 独立绘制托盘、地形、原位虚线、位移箭头、拖动预览、青白选框和查询，省去橙色重叠圈、手柄与悬停光圈。品红角标标明推演 |

### 图像与缓存

- `BoardImages` 的 `audience_video`、`audience_overlay` 和 `audience_interactive` 有独立递增版本。共享的视频和安全交互图使用隐式共享的 `QImage`。未知槽名返回空图。
- 操作端关闭 Masks 时，异步任务完成前仍可能显示旧掩膜。观众 Live 始终用 `_bake_static_overlay(..., masks=False)`，按观测、标定、显示开关、焦点和 LOS 目标缓存。仅源帧推进时不重画静态层。操作端的异步队列、命中数据和名牌不受影响。
- `WhatIfRenderer` 的两组缓存独立，观众渲染不调整操作端卡片位置。LOS 的 clear 目标跳过虚拟托盘底色，保留单层 76/255 的绿色填充。
- 关闭时清空三个槽位和图像 URL，停用注释 Loader。再次打开立即同步当前状态。单独关闭观众窗时取消关闭事件并隐藏。主窗退出前同步隐藏观众窗，允许 Qt 在退出期间关闭已隐藏窗口。

### 只读展示

`Image.PreserveAspectFit` 居中显示，图层、名牌、卡片和读数以 `paintedWidth × paintedHeight` 为基准。Live 与 What-if 各自按观众实际绘制宽度换算距离刻度、端帽和线宽，保留 4 px 最小刻度间距。共用 `DistanceLabel.qml` 及归一化接触点。

`BoardBadges.qml` 只读时禁用两处悬停、拖放及待处理样式。引线最长 40 逻辑像素，避让卡片和查询，无需预留半环和旋转手柄。`UnitBriefCard.qml` 共享属性、数值和特规。观众卡片按操作端归一化中心定位，在画面边界内限位，仅显示琥珀色引线，关闭拖动且不加载 Info。背景、玻璃、阵营色和广播色均固定，不跟随操作端主题。验证范围见 [TODO I13](../../TODO.md#7-叠加层与解说交互)。

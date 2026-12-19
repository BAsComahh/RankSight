# What-if 假设推演沙盒设计（W01–W04 / CL34）

日期：2026-12-18  
状态：用户已批准方向（方案 A）；已完成两轮 Plan Approver 审查并合入全部技术收口，进入 Wave 1 实施

## 1. 目标与边界

在连续直播或历史回放期间，为解说员提供一份与正式比赛状态完全隔离的 **What-if 假设推演沙盒**：

- **W01**：从当前 **Live** 最新有效观测，或从 **Replay** 当前查看的步骤，复制一份独立沙盒局面。
- **W02**：在沙盒内自由平移、绕中心刚体旋转、临时移除虚拟单位，并对当前虚拟局面执行 `Distance`、`LOS`（1 对多 + 四箭头临时正面）与 `Move`（7 命令 + 四箭头 + 合法落点一键落子）。
- **W03**：沙盒内所有编辑操作支持按步 `Ctrl+Z` 撤回，与首帧点提示撤回完全隔离；另提供 `Reset sandbox` 还原进入时的初始快照。
- **W04**：退出即丢弃沙盒并返回最新实况（或切去 Replay）。沙盒运行期间，后台 Live 视频源、EdgeTAM 追踪、托盘拟合与 SQLite 历史写盘照常继续；沙盒对 `session.data`、`history_store`、追踪器状态和恢复参考库**零写入**。
- **CL34 / D33 衔接**：主画布展示进入那一刻的拉正定帧画面，虚拟单位偏离初始位姿时显示原位虚线幽灵框与起止轨迹连线；全部沙盒状态通过只读 `MatchSnapshot.what_if` 发布，后续独立观众窗口（D33）可直接消费同一快照实现三模式同步。

明确不做（YAGNI）：
- 沙盒内不提供“恢复之前正式比赛已阵亡单位”的入口（需要时切到早期 Replay 步骤再进 What-if）；沙盒内误删通过 `Ctrl+Z` 或 `Reset sandbox` 还原。
- 沙盒内不修改单位规则属性（`Engaged` / `Wavering` / 军表字段）或地形。
- 离线查看器（`OfflineViewer`）保持只读，不开放 What-if，不访问 What-if 接口。

---

## 2. 后端无头控制器设计（`application/what_if.py`）

### 2.1 所有权、原子状态转换与隔离

- `MatchSession` 拥有独立控制器 `self.what_if = WhatIf(self, ...)`（与 `self.replay` 对等），并通过 `MatchApplication.what_if` 暴露。
- **`CommandState` 精确权限分离**：
  - `phase == "playback"` 时（严格排除 `pending_play` 对应的 `"starting"` 阶段），`tool` 推导新增 `"what_if"`（与 `"replay"` 平级且互斥）。
  - 区分进入权限与沙盒内操作权限，并允许 What-if 直接切到 Replay：
    - `"what_if_open"`：仅允许 `phase == "playback"`、`not failed` 且 `tool in ("live", "replay")`（严格排除 `debug`、`calibration`、`recovery`、`committing`）。
    - `"what_if_edit"` / `"what_if_close"`：仅要求 `phase == "playback"` 且 `tool == "what_if"`，允许在后台发生 `model_failed=True` 后继续使用或正常退出（与 `replay` 对齐）。
    - `"replay"` 权限白名单显式扩展为 `("live", "replay", "what_if")`。
- **原子切换（先校验捕获、后清理旧流程）**：
  - `what_if.open()` 必须先完整校验并深拷贝/捕获新沙盒快照，全部成功后再清除活跃的 Live 几何查询或 `replay.clear()`，再激活 `what_if`（递增 `session_id`）。若捕获失败（例如 `replay.scene is None` 或标定无效），原 Live/Replay 状态完好无损。
  - `Replay.__init__` 新增可选回调 `on_open=None`（`OfflineViewer` 不传，`MatchSession` 传入 `self.what_if.clear`），在 `Replay.open()` 完成 `_submit_index()` 校验且**设置 `self.active = True` 之前**触发，确保无头直接调用 `app.replay.open()` 时先正常清理 What-if 再激活 Replay，不会同时激活两个控制器，且同步拒绝时不丢失当前沙盒。
- `MatchApplication.tick(now=None)` 轮询 `what_if_changed = self.what_if.poll()`，并把 `what_if` 的关键版本纳入 `_snapshot_key`。
- `MatchApplication.snapshot()`：
  - `mode` 取值升级为 `"what_if"` / `"replay"` / `"live"`（满足 D33 三模式语义）。
  - `MatchSnapshot` 新增默认字段 `what_if: WhatIfSnapshot = WhatIfSnapshot()`，兼容已有构造方。
  - `reset()` 与 `close()` 均立即取消在途查询并清理 `self.what_if`（`close()` 同时关闭其线程池）。

### 2.2 帧来源与坐标映射（杜绝原图与拉正图混用）

`geometry_frame` 与 `prediction_frame` 均为**已拉正图像**（对应 `board.image_to_plane`），而 `source.frame` 是**未拉正原图**（对应 `board.source_to_plane`），绝不能对原始 `source.frame` 直接使用 `image_to_plane`：

- 沙盒快照统一保存一对严格配对的 `(background, background_to_plane, board_size_mm)`：
  - **从 Live 进入**：
    1. 校验 `board.board_size_mm` 有效且 `board.image_to_plane is not None`。
    2. 按优先级配对画面与矩阵：
       - 若 `current.geometry_frame is not None` 且 `geometry_metadata` 存在并与当前 `board.calibration_version` 匹配 → 取 `background = geometry_frame`、`background_to_plane = board.image_to_plane`，标签取 `geometry_metadata["timestamp_seconds"]`；
       - 否则若 `current.prediction_frame is not None` 且 `prediction_metadata` 存在并与当前 `board.calibration_version` 匹配 → 取 `background = prediction_frame`、`background_to_plane = board.image_to_plane`；
       - 否则若 `source.frame is not None` 且 `board.source_to_plane is not None` → 取 `background = source.frame`、`background_to_plane = board.source_to_plane`；
       - 若无任何有效配对，拒绝进入（`rejected`）。
  - **从 Replay 进入**：
    1. 要求 `replay.active` 且 `replay.scene is not None`（兼容 `Refresh` 期间仍保留有效已展示 `scene` 的情形）。
    2. 画面与标定取自 `scene["background"]`（可能为 `None`）、`scene["calibration"]["board"]["image_to_plane"]`、`scene["board_size_mm"]`；显示时刻与规则地形取自 **`scene["display_observation"]`**（因步骤截图帧可能早于事件终点）；单位投影位置取自 `scene["units"]`。
    3. 当 `background is None` 或矩阵无效时，显式保存 `background = None`（前端按 `replay_view.py` 风格绘制纯深色战术网格，不报错）。

### 2.3 Live 与 Replay 到规则场景的明确适配器

引入递归解冻工具 `_thaw(value)`，将 `MappingProxyType` / `tuple` / `frozenset` / `np.ndarray` 彻底还原为普通可序列化 `dict` / `list` / `float` / `int` / `str` / `bool`（绝不对 `MappingProxyType` 做浅 `dict()` 或 `deepcopy`），确保传入 `components.game_rules.scene.validate_scene` 的输入完全合规：

- **Live 适配器**：
  - 直接复用 `session.data.rules.scene(..., allow_retained=True)` 获取已正确投影到毫米平面的单位托盘（`corners_mm`、`tray_source`、`needs_review`）和已投影地形（`polygon_mm`），避免手动读取 `corners_plane` 或未投影地形出错。
  - 按当前 `session.data.units` 补全进入时在场（未 `removed`）但当前无可用托盘的单位（`corners_mm = None`）以及展示所需的 `unit_name`、`classification`、`width_mm`、`depth_mm`，全部经 `_thaw` 彻底脱钩。
- **Replay 适配器**：
  - 历史单位列表来自 `scene["units"]`：跳过非在场（`active is False` 或 `state` 为 `removed`/`routed`）单位。
  - 对每个在场单位，从 `unit["attributes"]` 与 `unit["state"]` 读取规则属性，并按 `type_id` 关联 `scene["metadata"]["units"]["roster"]["unit_types"]`（缺失时回退当前 `session.data.units.types`）补齐 `unit_name`、`classification` 及可选 `dimension`（`width_mm`, `depth_mm`）。
  - 仅当 `unit["position_status"] == "available"` 且 `corners_mm` 有效时记录初始位姿，否则记为 `None`。
  - 地形从 `scene["display_observation"]["rules"]["terrain"]` 读取：优先由 `polygon_source` 经 `calibration.board.source_to_plane` 投影，其次由 `polygon_image` 经 `calibration.board.image_to_plane` 投影，若已含 `polygon_mm` 则直接使用。
- **完整性动态重算**：每次 `remove_unit` / `undo` / `reset_sandbox` 后，按当前未移除的虚拟单位重新计算 `geometry_complete` 与缺失托盘警告（若某无位置单位被移除，不再触发不完整警告；撤回后恢复）。

### 2.4 刚体位姿校验、撤回栈、幽灵框与重叠提示

- **统一错误归一化**：所有 `@command` 入口将参数类型/结构错误显式转换为 `ValueError`（避免 `@command` 未捕获 `TypeError` 向上冒泡）。
- **严格刚体校验（防菱形剪切与绕序反转）**：
  - 每个带初始位姿的单位缓存规范初始几何：中心 `initial_center_mm`、4 个相对偏移 `initial_offsets_mm`（保留原始顶点对应 0..3 与绕序，CW/CCW 均合法）、以及规范基准边方向 `edge0_angle = atan2(c1 - c0)`。
  - `set_unit_pose(unit_id, corners_mm)` 校验输入为有限 `(4, 2)` 浮点坐标，并拟合其相对 `initial_offsets_mm` 的**正交刚体变换** $R(\theta) \in SO(2)$（要求 $\det(R) = +1$，保留绕序和顶点编号，且每顶点残差 ≤ `0.5 mm`，彻底拒绝等边菱形剪切或镜像翻转）；通过校验后用 `(center_mm, theta)` 从 `initial_offsets_mm` 精确重构规范四角，避免反复拖动累积浮点漂移。
  - 另提供直观刚体接口内部复用（或前端/Move 直接提交合法 `corners_mm`）。若新四角与当前四角最大顶点差 ≤ `1e-3 mm`，视为无改动返回 `accepted`（不入栈）。
- **撤回栈（`W03`，上限 200 条）**：
  - `set_unit_pose` / `remove_unit` 压入单单位旧状态 `(kind="unit", unit_id, prev_corners_mm, prev_removed)`；
  - `reset_sandbox` 若当前有改动，压入整盘快照 `(kind="batch", prev_units_map)` 后还原至 `initial_units`（误点 Reset 也可 `Ctrl+Z` 撤回）；
  - `undo()` 弹出栈顶还原；栈空返回 `rejected`。
- **幽灵框派生**：
  - 对每个未移除且有初始位姿的单位，计算中心位移 `center_delta_mm` 与**有向边 `0→1` 夹角变化** `rotation_delta_deg`（范围 `(-180°, 180°]`，精确识别 180° 掉头）；任一超过 `0.5 mm` 或 `0.5°` 即输出幽灵记录 `{unit_id, initial_corners_mm, current_corners_mm, center_delta_mm, rotation_delta_deg}`。
- **柔和重叠提示（纯视觉，不阻挡摆放）**：
  - 使用 `components/game_rules/geometry.py` 现有分离轴（SAT）严格相交判定检查在场虚拟单位之间、以及虚拟单位与 `blocking` 地形之间是否重叠；对凹多边形 `blocking` 地形先调用 `components.game_rules.geometry.triangles()` 拆分为凸片再逐片检查，将重叠 ID 集合写入 `overlapping_unit_ids`。

### 2.5 沙盒规则查询与 Move 落子凭据

- 抽出 `application/geometry.py` 的无状态 `_query`、`_unavailable`、`resolve_facing_edge` 等辅助函数供 `WhatIf` 共享，复用 `MOVE_PARAMETERS` 与 `compact=True`（`SpanBatch`）。
- **毫米平面朝向解析**：
  - `query(mode, unit_ids, *, facing_edge=None, angle_deg=None)` 在毫米平面调用 `resolve_facing_edge(corners_mm, {"angle_deg": angle_deg}, source_to_plane=None)`（或直接接收校验后的 `facing_edge in (0, 1, 2, 3)`），并在查询状态中保留选中的 **`front_edge` 索引**——这样在 LOS 状态下旋转单位时，所选正面边会随托盘一起转，不会意外跳边。
- **Move 一键落子凭据校验**：
  - 扩展 `_MoveIndex.lookup()` 返回精确毫米坐标 `corners_mm`、`span_index`、`distance_mm` 及 `inside` 标记（避免原归一化裁剪坐标与 40 mm 外误命中 Halt 的问题）。
  - `commit_move(unit_id, *, session_id, scene_revision, query_epoch, order, facing_edge, span_index, corners_mm)` 必须同时核验：
    1. 当前 `session_id`、`scene_revision`、`query_epoch`、`unit_id`、`order`、`facing_edge` 与最新已完成的 Move 结果完全一致；
    2. `span_index` 在当前结果的 `spans` 合法范围内，且 `corners_mm` 落在该条 `span`（或 `change_facing` 的目标朝向）所定义的连续合法区间内（允许浮点容差），满足刚体校验；
    3. 核验通过后原子执行 `set_unit_pose(unit_id, corners_mm)` 并清空当前 Move 查询；任何过期/不匹配请求一律 `rejected`。
- **编辑与查询自动联动**：
  - `set_unit_pose` / `remove_unit` / `undo` / `reset_sandbox` 触发 `scene_revision += 1` 与 `query_epoch += 1`（取消旧在途计算）；
  - 若当前为 `distance` 或 `los` 且参与单位仍在场且有位姿，立即按新虚拟局面自动重算；否则清空查询；
  - 若当前为 `move`（非 `commit_move` 引发的编辑），目标仍在场则自动重算，否则清空。

### 2.6 快照冻结与背景复用（零逐帧拷贝）

- `WhatIf` 在 `open()` 成功时将 `background` 一次性冻结为只读 `np.ndarray`（不放进会按 Live 当前帧淘汰的 `PixelCache`），整个沙盒会话期间复用同一数组对象与缓存的 `WhatIfSnapshot` 引用；
- 仅在 `what_if` 的 `active` / `session_id` / `scene_revision` / `query_revision` / `can_undo` / `dirty` 变化时重建 `WhatIfSnapshot`；外层 `MatchSnapshot` 仍照常随后台 Live 遥测刷新（不阻塞 Live 状态与时间戳更新），但不重复拷贝 What-if 背景图像。

---

## 3. 前端画布渲染与交互设计（`frontend/qt/`）

### 3.1 独立选择/交互控制器与路由（不污染 `LiveSelection`）

- 新增 `frontend/qt/what_if_view.py`，包含：
  - 纯画布渲染与坐标映射（`WhatIfRenderer`：底图缓存、中层虚拟棋盘/幽灵/重叠提示/名牌避让、顶层拖拽/旋转/角点柄/查询叠层）；
  - 独立交互控制器 `WhatIfSelection`（与 `LiveSelection` 并列，共用 `_MoveIndex`、`_place_facing_arrow`、`combat_stats`、左卡避让等纯函数，但不读 Live 的 `prediction`/`homography`）。
- **`Workflows.open("what_if")` 路由顺序**：在 `Workflows.open()` 清理 Replay 之前先拦截 `"what_if"`，把调用直接交给 `match.what_if.open()`，确保从 Replay 进入时 `replay.scene` 仍完整可读。
- **`bridge.py` 缓存隔离与统一路由**：
  - 在 What-if 期间暂停 Live 的后台 `BoardRenderer` 叠加任务；视频层按 `(session_id, viewport_size)` 缓存（后台 Live 推进产生 **0 次 `videoChanged` / `uiStateChanged`**，同时 `telemetry` 正常刷新）；中层按 `(session_id, scene_revision, show_trays, show_labels, show_terrain, dragging_unit_id)` 缓存；顶层按 `(query_revision, gesture_revision, hover_revision)` 刷新。
  - 退出 What-if 切回 Live 时，显式失效 `BoardRenderer` 共享图层槽位的缓存键，确保首帧立刻重绘干净的 Live 视频/叠加/交互层。
  - 所有 HUD 操作（`Distance` / `LOS` / `Move` / `Remove`）、`hoverMove`、命令切换、`Done`、`Clear`、`Esc` 按当前活跃模式路由到 `WhatIfSelection` 或 `LiveSelection`；维持 `bridge.state` 原子发布与现有键向后兼容；`OfflineViewer` 完全不接触 What-if。

### 3.2 顶部导航、工具栏、侧栏与主题

- **`Theme.qml`**：新增电光青 `modeWhatIf` 令牌（深色 `#38bdf8` / 浅色 `#0284c7` 及 `Dot`/`Soft`/`Border`）及 `modeStyle("what_if")`。
- **`Main.qml`**：
  - 非离线模式顶部 `SegmentedBar` 升级为 **`Live | Replay | What-if`**；离线模式保持 `Timeline | History`。
  - `modes` 增加 `whatIf`、`whatIfKeys`；清晰区分工具栏 `Reset sandbox` 与顶栏全局 `Reset`（快捷键 `R` 不在 What-if 内触发全局重置以免误操作，仅保留顶部红框按钮确认弹窗）。
  - `Esc` 在 What-if 内逐级退出：`Details` 弹窗 → `Distance/LOS/Move` 查询 → 取消单位选中；**不自动退出 What-if**。
- **`WorkflowControls.qml`**：
  - What-if 上下文工具栏：左侧来源标签（如 `From Live · 3769.7s` / `From Replay · Step 12`）+ `OverlayToggles`（`Overlays | Trays · Labels · Terrain`，无 `Masks`）；右侧 `Undo`（`Ctrl+Z`）、`Reset sandbox`、`Back to Live`。
- **`UnitHud.qml` & `LiveConsole.qml`**：
  - What-if 选中单位时复用左侧只读 `UnitHud`（隐藏 `Info` 按钮）+ 右侧半环（`Distance` / `LOS` / `Move` + 轻量 `Remove`，隐藏 `Correct`）。
  - 复用 `LiveConsole.qml` 的现有 40 px 底栏与 `Details` 弹窗结构（Move 悬停合法区域时提示 `Click to move here`）。
- **右侧紧凑 A/B 虚拟单位列表**：
  - 列出全部在场虚拟单位（动过的标 `Moved`、无位置的标灰不可拖，每条带一键 `Remove`，免二次确认因为随时 `Ctrl+Z` 秒撤回）；下方保留可折叠 `Removed` 分组仅作视觉提醒。

### 3.3 小底座防吞中心命中与手势安全

针对 Plan Approver 复现的 820 px 窄屏反例（72 in 桌面上 20×20 mm 英雄仅 ~6×6 px，旧固定 11 px 角点半径会吞掉整个中心）：

- **中心平移保底区 + 动态角点外扩（数学保证零重叠）**：
  - 始终为托盘中心保留平移保底区 `r_core = max(6.0, 0.35 * min(w_px, h_px))`；
  - 4 个角点旋转柄的命中半径 `r_hit = 8.0` px，视觉圆点沿中心→角点方向外推，使角点柄中心到托盘中心的距离至少为 `max(half_diag_px + 6.0, r_core + r_hit + 3.0)`（最小 17 px，并在小底座上用 1 px 细连线把外扩圆点与真实角点相连，清晰指示归属）；
  - 命中顺序：先检查是否在 `r_core` 内（永远归平移），再检查 4 个外扩旋转柄（距离 ≤ `r_hit` 归旋转），最后检查托盘多边形内部（归选中/平移）。无论窗口缩到 820×640 还是底座小到 20×20 mm，旋转柄与平移中心**绝不重叠**。
- **手势代次与防重复点击**：
  - 按下进入拖动/旋转时绑定 `(session_id, scene_revision, viewport_size)`；若拖动中途发生窗口缩放、撤回、重置或切换模式，自动丢弃该次过时手势并忽略松手提交。
  - 完成一次拖动/旋转松手后，抑制同一次鼠标释放触发的 `onClicked`，避免重复选中或误落子。
  - 旋转支持按住 `Shift` 吸附 15°；自由平移/旋转遇到其他单位或 `blocking` 地形时显示柔和琥珀色虚线重叠提醒，不做硬性拦截。

---

## 4. 两波次实施与验收计划（不新增测试文件）

1. **Wave 1（后端）**：实现 `application/what_if.py`、抽离 `application/geometry.py` 共享查询辅助、扩展 `application/contracts.py` / `application/session.py` / `application/replay.py` / `application/app.py`；运行定向无头 CPU 校验（Live & Replay 进入、刚体/菱形/绕序反例、撤回/Reset、幽灵含 180°、凹地形 SAT 重叠、Move 凭据校验、后台推进零污染与退出清理），并通过 Code Reviewer 审核。
2. **Wave 2（前端 + 文档同步）**：实现 `frontend/qt/what_if_view.py`、更新 `Theme.qml` / `Main.qml` / `WorkflowControls.qml` / `UnitHud.qml` / `bridge.py` / `workflows.py` / `live.py`，同步 `项目思路.md` / `TODO.md` / `待澄清列表.md` / `application/README.md` / `frontend/qt/README.md` / `frontend/README.md`；在 PySide6 离屏双尺寸（`820×640` & `1180×820`）验证 0 QML 警告、小底座 20×20 mm 命中、三段切换、拖拽/旋转/一键落子/移除/撤回/离线兼容，并通过 Code Reviewer 审核。

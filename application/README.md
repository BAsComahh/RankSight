# 无窗口比赛应用

2026-12-09 退役运行期 DVMNet 正面估计。注册 F 可保存及从归档恢复，开始播放后清除活动正面。版本 1 离线结果继续保留 `rules.facing_tracking_enabled` 和每个样本的 `fronts`。

前端 `Trays` 开关仅控制托盘轮廓的显示可见性（与 `Masks` 相同）；后台拟合、视频与历史持续运行。按 2026-12-19 用户决定，Live 仅固定查询所用的规则场景和观测信息。

`MatchApplication` 拥有一份 GameData、一个源时钟与一个串行模型 worker。构造时即加载模型；`tick(now=None)` 接纳结果、推进源并调度，不等待模型 Future。`snapshot()` 返回冻结元数据和共享只读图像／mask，当前源帧与已接纳观测各有 FrameRef。反复读取同一 revision 不复制图像、不写历史。

正常传播的 CPU 托盘拟合由 `tray_worker.py` 独立处理，最多一在算帧批次＋一最新待算批次。模型操作走串行队列，Live 托盘批次完成后由会话直接接纳。`current.prediction_metadata` 是 mask 时间；`current.prediction.geometry_metadata` 和 `current.geometry_frame` 是托盘的原始观测时间及图像。查询与历史使用几何时间，`geometry_revision` 独立于 mask 的显示 revision。迟到结果不倒退 mask，也不跨真实缺失、恢复、标定、尺寸、身份和重置边界接纳。注册与重标定／恢复提交仍作为完整事务处理。

`MatchSession.commands` 在每次命令入口根据现有注册锁、延后保存、追踪初始化、工具及提交状态推导权限。直接调用控制器和 Qt 遵循同一顺序。切换工具前先退出 Debug，或取消 B08、取消恢复草稿。由 Replay 进入推演时先捕获场景。已派发的恢复即使取消仍须等写回结束。到达片尾仍可使用最后观测。Replay 成功提交历史读取后才激活。独立离线查看器自行提供读取和查询上下文。

会话维护唯一的 `tray_versions`。Live 批次在入队时保存对象版本与追踪快照。退场、恢复或可见性变化只淘汰涉及对象的旧结果，未变对象继续按原观测时间写历史。失效对象按当前人工状态记录，只有同帧同标定的更新行可以保留。全部过期的批次丢弃，仍有效但没有可用托盘的观测照常记录。临时失可见不清除固定核心的剩余有效期。T16 独立校验冻结证据。注册正面、地形和规则资料编辑使查询失效，保留托盘任务。

`TaskRequest` 派发时复制帧和恢复预测，候选、标定令牌、自动搜索批次和决策锁保持对象身份。串行线程独立收集输出，`CompletedTask` 携带结果及消费标记，`peek()` 合入等待期间主线程对冻结掩膜版本的修正。恢复先等待同帧 Live 托盘接纳，再逐目标提交。普通 Live 和离线传播可启用供体记忆实验，B08 和恢复追帧沿用各自选项，三条路径都执行 CL06。续跑按原有字段恢复会话、托盘队列代次与尝试缓存。

注册与Live共用`tray_worker.update_trays`，请求的`tray_ids`指定更新范围。注册正负点和撤点只使目标几何失效，`registration.bind()`确认当前mask后才排该ID的拟合；其他单位的结果保留。绑定后再次编辑需重新赋予类型确认。注册拟合携带逐对象`tray_versions`，接纳时按当前版本过滤，继续改点／改绑不会复活旧结果。

默认 `seconds=None` 播放到视频结尾，`inference_fps=config.DEFAULT_INFERENCE_FPS`（`1.0` Hz，即 `1.0` 秒最小传播间隔，兼顾单帧快速完成与 6 帧非条件空间记忆的时间跨度）；显式传入 `None` 表示 worker 空闲时立即处理最新未消费帧，显式正数可调整上限。stride 参数已删除。快照的 `inference_fps` 与注册记录的 `inference_fps_limit` 无上限时对应 None／JSON null，串行、帧对齐和代次保护保持。

```python
from application.app import MatchApplication

app = MatchApplication(video, device=device, seconds=30, output_dir=new_output)
try:
    app.tick()
    state = app.snapshot()
    # 持续 tick，读取 startup_ready／load_progress；不访问内部 Future。
finally:
    app.close()
```

业务入口为 `registration`、`calibration`、`recovery`、`geometry`、`scene_editing` 和 `replay`。公共命令返回 `CommandReceipt(status, reason, request_id, value)`；预期输入／文件错误是 rejected，内部合同违例仍抛出。pending 只说明已排队，后台成功状态由后续快照／对应流程结果提供。文件目录等同步结果在 value 中；历史、模型和可写业务对象不返回。

`registration.load_archive(path)`（构造参数 `registration_archive=path`）载入已完成注册目录或其 `prompts.json`。`registration_archive.py` 独立读取并核对当前视频同帧像素、mask、ID绑定与标定，验证／发布成功后才更换会话；复用原ID和同帧tray。载入的新注册锁定，`startup_ready` 后调用 `start()`，串行后端通过公开 `initialize(..., masks, source_frame=...)` 重建记忆。源起点采用存档帧，显式seconds由该帧计算。新建reference和history，原文件不变；不续播旧历史／内部模型会话，换档先reset。

- 注册：`point(object_id, source_point, FrameRef, positive=True)`、`manual_mask(object_id, source_corners, FrameRef)`、`undo_point()`、`bind(object_id, type_id)`、`unbind(object_id)`、目录导入／尺寸更新、`finish_registration(overlay=None)`。未提供 overlay 时导出源观测的 mask 着色图；S 锁定后只允许 R 开启新注册。
- 启动：`start(overlay=None)` 在一次保存后初始化 EdgeTAM，再启动源；`reset()` 与 `close()` 统一作废旧工作及处理历史，关闭幂等。
- 标定：`detect_corners(FrameRef)` 异步分析原图，`take_detected_corners()` 读取当前流程的完成结果。自动分析不提交标定。初始提交使用 `confirm_table(corners, boundary, board_size_in=...)`。B08 使用 `begin_recalibration()`／`apply_recalibration(...)`／`cancel_recalibration()`，只读 status 不含初始化后端或草稿 GameData。
- 恢复：`open(unit_id=None, *, manual=False)`（`manual=True` 打开指定原 ID 的手动矫正）、`point(source_point, positive, FrameRef)`、`manual_mask(source_corners, FrameRef)`、`clear_candidate()`／`cancel()`、`bind(unit_id, candidate_generation)`、`reject()`。`snapshot().recovery` 提供候选、阶段及代次；最终 mask 由应用同帧推进并验证（低于 `RECOVERY_OVERLAP_REJECT_RATIO` 的轻微贴边接触自动裁去，实质重叠则拒绝并保留候选草稿），调用方不能提交任意旧 mask。
- 查询：`query(mode, unit_ids, reference, revision, *, facing=None, refresh=False)`。Live 新查询与显式刷新校验当前 `observation_ref`、`view_revision` 及所有选中单位的场景托盘，通过后才替换快照。相同单位与查询类型的 Move 或 LOS 可传 `source_ref` 复用快照，Distance 每次调用均重新取样。只读 `pinned_observation` 暴露观测时间、投影等信息，规则场景留在查询内部。`result_current(snapshot)` 校验查询轮次、代次及标定，Offline 另核对观测帧和几何版本，逐观测同步测距。
- 资料：`update_unit_profile(unit_id, values, FrameRef)`、`set_front(unit_id, source_point, observation_ref)`、`add_terrain(source_vertices, values, FrameRef)`、`update_terrain(terrain_id, values, FrameRef)`、`delete_terrain(terrain_id, FrameRef)` 与 `undo_terrain()`（地形编辑与初始正面仅在注册锁定前允许）；表单与屏幕草稿留 frontend。
- 回放：`open()`／`refresh()`／`select(index)`／`navigate(delta)`／`clear()`，通过只读 scene 与 steps 展示。步骤时刻取停稳起点，`scene["observation"]` 保留事件终点，`scene["display_observation"]` 对应实际展示的选图、观测时刻和整盘叠层。它不暂停 Live 源，也不进入模型队列。

`present(source_ref)` 只固定实际显示的交互采样帧，不负责驱动追踪。点输入和手绘四角都采用该帧的原图像素坐标，应用用当前帧引用对应的标定在拉正图上生成掩码。过期代次、标定或已无法取得的帧明确拒绝。模型若已越过被点击帧，也不能回退记忆或把点击改解释到最新帧。采样帧／在途请求之外不缓存整段视频。`start_tracker` 交接独立追踪后端后立即释放首帧注册 SAM3 会话；运行期在输出目录启用 `crash_traceback.log`（`faulthandler`），并在当前会话目录持久记录 `runtime_diagnostics.jsonl`（阶段事件、每 30 步传播及首次异常的进程 RAM、物理 GPU 名称与显存、会话帧／锁页内存统计及完整 traceback）。

UI 只导入此层，application 只调用 components；没有 GUI 框架、事件总线、网络服务器或第二份比赛状态。配置在 config.py；现有 CLI 参数和保存格式保持。I14 的剩余验收见 [前端解耦重构计划](../docs/frontend/前端解耦重构计划.md)。

## What-if 独立推演

播放期从 Live 或正在展示的 Replay 步骤调用 `match.what_if.open()`。成功后 `match.snapshot().mode` 为 `"what_if"`，`what_if` 字段提供只读背景、毫米布局、来源、幽灵框、重叠 ID 与查询版本。捕获失败保留原工具。前端继续调用 `match.tick()`。后台 Live 和推演分别发布状态，沙盒不写入正式比赛、模型、参考库或历史。

`set_unit_pose(unit_id, corners_mm)` 接受保留顶点次序的刚体变换。`remove_unit`、`undo`、`reset_sandbox` 修改独立副本。`query(mode, unit_ids, facing_edge=...)` 接受 distance（两单位、无正面）、los 或移动命令（单单位、临时正面），结果由 tick 接纳。落子调用 `commit_move(unit_id, session_id=..., scene_revision=..., query_epoch=..., order=..., facing_edge=..., span_index=..., corners_mm=...)`，必须使用对应结果的精确毫米四角。`clear()` 返回 Live，成功打开 Replay、重置比赛或关闭同样丢弃副本。详见[设计](../docs/frontend/what-if-design.md)。

## 无模型冒烟检查

在项目根目录及已安装依赖的 Python 环境运行。第一行用透视变换的往返验证手绘方框仍填充同一组像素。后两行验证直接脚本和 Qt 参数入口可导入，无需下载权重或打开窗口。

```powershell
python -B -c "import numpy as np; from components.homography.geometry import transform_points, rasterize_manual_quad; h=np.array([[1.2,.1,3],[.05,.9,2],[.001,.002,1]]); p=transform_points([[3,4],[10,4],[10,8],[3,8]],np.linalg.inv(h)); _,m=rasterize_manual_quad(p,h,(20,20,3),bounds_error='out of frame'); assert m.sum()==40 and m[4:9,3:11].all()"
python -B -m frontend.qt --help
```

动作记录按同 ID 的两个停稳姿态生成。跟踪或几何缺口和同 ID 恢复清空停稳窗口，保留最后确认锚点和离锚前实测起点。窗口至少 3 个样本及 5 源秒，相邻间隔 ≤3 秒，以最新实测样本为尾，保留任意两姿态相差 ≤10 mm／5° 的最长后缀。兼容重标定在新平面复核所有保留样本对，长轴互换则清空停稳证据。净位移超过 30 mm 的 Move 包含净转角，否则净转角超过 30° 才生成 Rotate。缺口或长轴互换时只估计最短等效转角，矩形／正方形周期为 180°／90°。托盘拟合各分支的默认验收要求填充率 >0.80、mask–托盘 IoU ≥0.50。

## Offline results

`python -m application.offline VIDEO --registration ARCHIVE --output-dir NEW_DIRECTORY --seconds 300` uses the existing registration loader, EdgeTAM, automatic recovery, tray worker and motion history. Use the video that matches the archived registration frame. The new directory must not already exist and cannot sit inside the input registration.

The application resolves one immutable [RunSpec](run_spec.py) per session. Live defaults to tray core protection and T16 reuse enabled. Offline defaults to both disabled. Use `--[no-]tray-core-guard` and `--[no-]static-unit-reuse` independently for offline overrides. Both modes default to nominal memory gating, 0.20 automatic overlap, heartbeat 0, neighbor mode `off`, no retries, no candidate expiry and no dormant stop. Arm C requires its [explicit recovery options](../docs/short-sample.md#continue-from-an-original-session-checkpoint).

The donor memory experiment defaults to off in both modes. For offline comparison, use `--tray-core-guard --memory-gate nominal --tray-core-donor-memory-skip` and repeat with `--no-tray-core-donor-memory-skip`. The switch also supports `seed`. Enabling it requires the guard and excludes `off` and `cond_only`. Only ordinary main propagation receives the switch. The ledger owns reference lifetime, and [tracking](../components/tracking/README.md#供体近期记忆实验) evaluates each donor and owner pair. The recovery factory lives in `recovery_policy.py`.

RunSpec v2 records the switch and policy thresholds. The runtime guard checks the same settings on resume. Version 1 archives remain readable for comparison without synthesizing new fields. With `--profile`, see `run.json` for the policy and `observations.jsonl` for `tray_core_guard.removal_pairs` and each decoded object's `memory_gate`. Use `index` for dense memory keys and `source_frame` for video alignment. `kept_before_donor`, `gate_reason`, `frozen_conflict` and `gate_evicted` describe the existing checks. `qualifying_pairs`, `exclusion_reason`, `evicted` and final `kept` distinguish an actual donor eviction from a potential trigger.

The same versioned `run_spec` object appears in `offline.json`, optional telemetry `run.json` and `checkpoint.json`. It records effective thresholds, motion settings and policy inputs. Profiling, output directories and checkpoint locations remain separate. Local model paths stay with the worker. The checkpoint runtime guard compares local model contents across cache locations. Readers check duplicated legacy fields against the spec. Older archives retain their recorded settings without guessing omitted ones. New sessions store `motion.settle_policy=longest_valid_suffix` and the 10 mm / 5° limits in RunSpec, SQLite motion parameters and the checkpoint runtime guard. Version 1 specs predating the policy field round-trip with that field absent and rebuild with the former whole-window reset. Rebuilds also honor the seven recorded motion thresholds in pre-RunSpec SQLite histories. Resume requires a matching spec and guard.

Registration restore and portable samples preserve `tray_source` and nullable `needs_review`. Static reuse carries the last observed review flag and keeps the underlying source for the next genuine fit. Geometry cache keys include both fields.

Registration normally requires pixel equality. For a verified cross-platform decode discrepancy, pass both `--registration-frame FRAME` and `--registration-video-sha256 SHA256` to the offline runner. Obtain the expected digest independently from the original video that passed strict registration validation. The supplied video must match that digest and the saved frame index. Direct positioning and a separate decoder advanced from an earlier frame must agree on the raw frame. The rectified comparison allows a maximum channel difference of 32/255, at most 1% of channels above 2/255, and at most 0.5% above 3/255. The result manifest records the measured values.

Sample 0 captures registered masks, trays and front marks before tracker initialization. A checkpoint at +0 stores this sample for display and the initialized tracker for continuation. Later checkpoints start their local timeline at the restored observation. For FPS `f`, propagation reads `seed_frame + floor(k * f)` for `k = 1…N` inclusive when the source has that frame. It waits for the current model and geometry queues before moving to the next frame. The sample records the decoder's actual frame and timestamp. A source that ends before the requested endpoint leaves a visible unprocessed tail. Unresolved automatic searches remain in tracking state and recovery logs for human follow-up. No operator input is expected while running.

The result consists of `offline.json`, `samples/`, and the generated registration subdirectory with SQLite history and Replay images. Keep all of it together. Samples hold packed compressed masks in rectified pixels, matching tray corners in source and metric coordinates, and per-unit states. The manifest stores the roster, calibration and a source video digest. Transport the result together with the same video bytes. The video can be renamed. Completed results or partial results with saved samples can be inspected after the batch stops.

To derive history from an existing version 1 offline result, run `python -m application.offline_rebuild SOURCE_ARCHIVE VIDEO NEW_DIRECTORY` or call `rebuild_offline_history` from `application.offline_rebuild`. The helper verifies the video digest, filters archived fitter outputs by rectified mask–tray IoU (default 0.50), removes the affected fronts, repairs rejected last-accepted positions, and runs the production recorder. It preserves the archived work-plane fill decision. For older runs whose first sample came from the initialized tracker, the registration history uses the original mask when its identity, frame and calibration match. Derived results omit the original checkpoints and their index. Resume from the original run. The rebuilt database updates events and observation references, records any active departures at session close, and extracts step JPEGs from the video. It publishes a new archive after verification and opens no source SQLite files for writing.

For branches after +0, pass `--prefix-archive ORIGINAL_FORWARD_DIRECTORY` (Python keyword `prefix_archive=`) if the recorded origin or a matching sibling is unavailable. The helper verifies the original grid, registration, checkpoint and committed prefix. It verifies prefix mask rows against the registration prediction order, the recorded visibility and the frame-aligned SQLite geometry. It scores the parent masks strictly before the checkpoint, then the branch starting at local sample 0. A single recorder consumes the full history in registration binding order, including movements whose selected screenshot predates the branch. Only local samples appear on the derived timeline. Missing or inconsistent prefix evidence stops the rebuild. Ordinary results and +0 branches need no parent.

Open with `python -m frontend.qt VIDEO --offline RESULT_DIRECTORY`. Timeline plays the source video continuously and overlays the last recorded 1 Hz observation at or before the current position. Use **Space** to play or pause, the **0.5×–4×** speed selector, and **←/→** to skip back or forward 5 seconds. The Timeline displays the video and observation frames separately and marks an unprocessed tail. Opening History pauses the Timeline and opens the saved event steps. Distance uses the observation's accepted trays even with Trays hidden. The viewer is read-only and model-free.

Replay reads saved completed events. The legacy motion reconstruction path retired on 2026-12-09. Checkpoints resume with a matching application build and runtime; portable offline results have a separate versioned format.

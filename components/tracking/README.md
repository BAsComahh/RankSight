# 注册后的 EdgeTAM 视频追踪

EdgeTAM现显式开启HF后处理`apply_non_overlapping_constraints=True`：同一像素仅归属于mask分数最高的对象，之后二值化，原object ID顺序保持。它不会自动纠正错误身份或保证恢复被吞并对象；真实视频效果仍待实测。

SAM3 在首帧完成点击分割、撤回与 type 绑定，并一次保存 reference。EdgeTAM 接收已注册实例的完整 mask 与 ID，负责 Live 和离线视频传播。

## 模块边界

`dependencies.py` 只处理本地依赖路径，包入口保留 `enable_tracking_dependencies` 和 `create_tracker`。导入所有追踪模块和创建未加载的后端均无需导入应用层、Torch 或 Transformers。`defaults.py` 给出独立调用时的默认值。应用在解析 `RunSpec` 时取得配置覆盖值，向传播、可用性判定和恢复流程传入实际阈值。

加载时核对实际导入的 Transformers 5.18.0 和处理器创建的会话布局。`hf_session.py` 与 SAM3 共用存储、裁剪和诊断。`edgetam_session.py` 负责 EdgeTAM 的稠密行、休眠及恢复事务，`edgetam_checkpoint.py` 读写原有字段。`edgetam_compat.py` 集中离线配置、mask 分数形状、设备和注意力加速。Layer 0 缓存只在一次前向内有效，异常时同样清除。

## EdgeTAM 单实例手动恢复

视频前端已提供 `Recover units`，交互见 [前端说明](../../frontend/README.md#不停播的手动恢复edgetam)。初始候选由独立 SAM 会话分割，随后共享权重但独立状态的 Edge 会话传播和补点；原实例标签确认后，`update_mask` 用官方 `add_inputs_to_inference_session` 对指定已有 object ID 输入 mask，不重置其他对象。`correct_points` 只处理单对象候选，支持同帧累积及跨帧修正；同帧编辑必须使用同一图像，禁止回退源帧。提交失败仍保留已消费索引，业务层单独隔离目标。

本机 HF 5.18.0 的 mask 输出分数缺少普通解码分支的 object 轴，混合更新会在分数拼接处报错。分数适配子类仅规范该分支的分数形状；不修改安装目录或复制完整 forward。依据为 [HF EdgeTAM 官方用法](https://huggingface.co/docs/transformers/model_doc/edgetam_video)、实际安装源码及 RX 7900 XT 对照短测。

## 准备与启动

本机已准备好权重和独立依赖；新机器或缺失文件时先运行：

```powershell
conda run --no-capture-output -n RankSight python -m tools.setup_tracking --backend edgetam
```

脚本将固定版本的 EdgeTAM 模型放入 `outputs/model_cache`，可选包放入 `outputs/tracking_dependencies`。不会升级或替换当前 torch、torchvision、Transformers、NumPy；结果和哈希记在 `outputs/model_cache/setup_edgetam.json`。这些资产不提交到仓库。

```powershell
# SAM3 首帧注册 → EdgeTAM 视频传播
conda run --no-capture-output -n RankSight python -m frontend inputs/Ja5-2RIOBXU_02-30-00_02-35-00.mp4 --seconds 30 --tracker edgetam --inference-fps 10
```

每次仍先确认桌角／尺寸，再注册和绑定。EdgeTAM 在启动准备期间加载；首次播放先把最终注册 masks 交给 EdgeTAM 初始化，完成后才启动视频时钟，避免冷启动消耗整个短片区间。S 只完成保存，首次播放再初始化传播后端。R 清空本局会话，保留已加载权重；不自动编辑播放中的历史提示。

`--segmentor` 指定注册用 SAM3 checkpoint；`--tracker edgetam` 为可省略的兼容参数，`--tracker-model` 覆盖 EdgeTAM checkpoint，`--tracker-cache` 指定模型缓存根目录。默认每秒最多提交一次传播，worker 空闲后处理最新未消费源帧；可用 `--inference-fps` 调整，`--stride` 已移除。实际速度依设备、对象数和输入尺寸而变；串行任务与重复／已消费帧保护保留，没有积累无界视频帧或使用未来帧。暂停显示／查询不暂停输入和追踪，Clear query／Return live 回到最新画面。

## 官方接口及实现选择

| 后端 | 接口／固定来源 | 当前配置 |
| --- | --- | --- |
| EdgeTAM | [Meta 实现](https://github.com/facebookresearch/EdgeTAM)、[HF 视频接口](https://huggingface.co/docs/transformers/model_doc/edgetam_video) | Transformers 5.18.0；[HF 转换权重](https://huggingface.co/yonigozlan/EdgeTAM-hf) `c266ce53b3fc00f0f495b583f6a116c4e57f53bb`，FP32、1024 输入 |

EdgeTAM 使用已安装 `Sam2VideoProcessor` 的 `input_masks` API 和持久流式 session。原 Meta `.pt` 不能直接当 HF checkpoint 使用。本机 5.18.0 的配置格式化会临时构造默认 vision config，触发额外 Hub 查询；适配器读取完整 checkpoint 配置，并对本次配置实例设置公开的 `has_no_defaults_at_init` 标记避免该查询。这是本项目的离线兼容处理，不是 Meta 要求；未修改已安装库或模型结构。传入 session 的 ID 列表使用副本，因为实际 forward 会消费提示 ID 列表。

针对本机 HF 5.18.0 `Sam2VideoInferenceSession` 默认无限保留历史帧且对 CPU 状态卸载使用 `non_blocking=True`（在 PyTorch/HIP 下触发 `hipHostMalloc` 锁页内存累积）的问题，适配器在推理线程显式绑定所选 CUDA 设备，将容量为 1 的当前帧视觉特征缓存留在推理设备，并将 `store_output` 向 CPU 的卸载改为可分页内存（`non_blocking=False`）。每步推理后按 HF 5.18.0 实际读取窗口（`num_maskmem - 1 = 6` 帧空间记忆、`max_object_pointers_in_encoder - 1 = 15` 帧对象指针）裁剪过期的 `processed_frames`、`non_cond_frame_outputs`、已消费 `mask_inputs_per_obj` 及历史帧 `pred_masks`，保留全部条件帧记忆与当前帧点提示；同帧 `update_mask` 先清理该对象同帧旧非条件记录，确保恢复帧统一写入 `cond_frame_outputs`。

EdgeTAM 保留原实例 ID、输出原分辨率 bool mask，内部处理帧号连续，原视频帧号另记；拒绝向后传播，reset 丢弃记忆而保留模型。存在 logits 只作为质量信号，不解释为身份正确概率。

## 验证边界

退役前的 Cutie 与 EdgeTAM 曾用真实权重，在 CPU 上对 `test5.png` 的同一个已有 SAM mask 做过初始化和同画面一次传播，尺寸与 ID 检查通过；EdgeTAM 另外检查了加载期间无在线模型请求。这组 CPU 检查未测 GPU 视频吞吐、多对象扩展成本、长遮挡恢复或逐帧准确率。Cutie 的 480 与 EdgeTAM 的 1024 内部输入不同，单帧 CPU 时间不能直接当公平胜负结论。当前 EdgeTAM 实拍证据与适用范围见 [项目思路](../../项目思路.md)。

## Live 近期记忆

Live 与离线默认的 EdgeTAM `nominal` 用拉正图中当前 mask 面积除以军表底座的投影面积。离线 `seed` 用注册掩膜面积作分母。两种模式共用 0.85–1.40 的含端点范围，在 [application/config.py](../../application/config.py) 用 `EDGETAM_MEMORY_GATE_MIN_AREA_RATIO` 和 `EDGETAM_MEMORY_GATE_MAX_AREA_RATIO` 调整。超出时从该对象的当帧非条件记录移除空间记忆和对象指针。缺少有效面积基准时照常写入。门控在模型前向和 mask 后处理结束后执行，当帧输出和条件种子沿用原流程。 [上限配对实验](../../experiments/2026-12-05_nominal-memory-ceiling/REPORT.md)

## Live 固定底座防串占

常规 Live EdgeTAM 主传播默认启用 `EDGETAM_TRAY_CORE_GUARD_ENABLED`。守卫用同帧稳定托盘和当前画面验证旧位置，限制独占底座核心内的掩膜争抢。旧位置发生变化时当帧释放，已接受的参考最多保留 40 源秒。掩膜归属修正作用在原生记忆门控之后、CL06 之前。将配置值设为 `False` 可关闭。 [开关和试验阈值](../../application/config.py) · [验证结果](../../experiments/2026-12-05_arm-c-guard-issue-matrix/REPORT.md#live-default-guard)

### 供体近期记忆实验

`tray_core_guard.py` 根据改动前的原生掩膜逐对记录供体、原主、归还与置空像素数、供体原面积、原主核心面积和独立支撑。应用层 `TrayCoreLedger` 管理有效期和标定范围，`TrayCoreReference` 的序列化路径不变。

`tray_core_donor_memory_skip` 在 Live 与离线默认关闭。策略 v1 要求双方外观匹配、两核心不重叠，供体覆盖自身独占部分达到自身核心面积的 60%。同一对归还量必须同时达到 64 像素、供体原面积的 1% 和原主核心的 2%。不合并不同原主的归还量。纯置空只记日志。

仅在主传播的 `nominal` 或 `seed` 门控及冻结冲突处理后，对仍保留的供体至多删除一次当前稠密帧的完整非条件输出。条件帧、冻结行、候选传播、恢复编辑和守卫出错回退均不触发此实验。当前帧发布掩膜沿用原裁决，后续帧的影响待实测。

## 单次自动恢复

恢复 mask 只清除目标旧正面。运行期 DVMNet 正面估计已于 2026-12-09 退役，注册仍保留手动 Front 标记。

`automatic_recovery.py` 复用 SAM3 文本模型与 DINOv2-small，参考只从当前注册的 Missing 实例读取／缓存，不写 NPZ 或追加图库。启动时准备模型；每个新失败实例只触发一次搜索。全部当前 Missing 参考用于竞争检查，只有本轮排队 ID 可接回；同一／重叠候选的实例竞争交人工。每个正常邻体的 `max(交集/候选面积, 交集/邻体面积)` 和正常掩膜并集占候选的比例都须严格 `< 0.20`。原始未裁剪候选用于外观评分和 Missing 竞争，写回与审核提示扣除占用像素。`--auto-recovery-overlap 0.0` 可在消融时恢复单像素重叠即拒绝。试运行相似度 0.70、分差 0.10 由用户选定，未校准为概率；单候选分差未知也交人工。

先比较原图 CLS。仅当本轮排队单位的相似度或分差不足时，用同一 DINOv2 对全部合格候选和 Missing 参考做 2D 主轴对齐。轮廓的 180° 歧义及近方形的 90° 歧义按原实验比较，无法对齐时保留原判定。两种比较均参加 Missing 竞争检查，已通过的原图结果先写回，同帧写回只使用原位置掩码。[自然样本配对结果](../../experiments/2026-11-28_reid-s43-live-alignment/REPORT.md)。

满足门槛的 mask 在搜索输入的同一已观测帧通过官方 `input_masks` 接回原 object ID；不回放整段视频或重建正常对象。其余候选仅建立独立 Edge 会话并共享权重，连续传播到人工审核，消失后作废。运行阶段／Correct／No／手动回退由 [前端恢复流程](../../frontend/README.md#追踪失败判定与只读名单) 管理；No 跨帧排除仍未定义。加载／搜索／目标更新异常独立隔离；B08／R／关闭取消任务，已消费的后端帧号保留。真实 GPU 同帧接回未改写其他对象既有记忆，随后两帧二值 mask 与对照一致；后续浮点记忆有微小差异，实测边界见根目录《项目思路》。

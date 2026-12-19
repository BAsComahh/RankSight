# RankSight Qt 注册与 Live 控制台

2026-12-09 退役运行期 DVMNet 正面估计。注册 F 仍可保存和恢复。直播右侧 A／B 列表保留 Estimated 和待审核候选。缺失单位须在源帧和时间都向前推进的主传播中连续取得 3 次可用观测，才按原 ID 恢复追踪并清掉提示。写入错误锁仍需显式恢复成功。查询在取得有效托盘后恢复。

Live 工具栏右侧 `···` 更多菜单中的 **Debug snapshot** 会暂停视频并保留当刻已接纳状态，画布同步显示当前 mask、托盘、地形与名牌，且可通过工具栏的 叠加层工具条即时切换。点 **Save snapshot** 默认保存到 `outputs/debug/instance_*/frame_*/`，按本局注册实例分组；自定义 `--output-dir` 时保存在该目录下的 `debug/instance_*/frame_*/`。界面显示完整路径。`frame.png` 与 `source.png` 是当前拉正图和原图，`mask_frame.png`、`geometry_frame.png` 分别对应 mask 和托盘的观测帧。每个对象一张二值 mask，`snapshot.json` 提供对应的源帧号／时刻、托盘坐标、拟合诊断、单位绑定、追踪状态和标定。**Back to Live** 或 Esc 返回 Live，视频从暂停位置继续。

Registration 可用 **Rectangle**（左键按住拖拽，半透明选区预览不遮挡单位）或 **Four corners**（点选四个凸四边形顶点）画 mask。画完后点击类型或将类型拖到目标上，绑定成功会自动进入下一对象，并保留当前绘图工具；若先切入 **Assign**／点 `Unassigned` 芯片或完成 **Front** 后再切回 **Rectangle**／**Four corners**／**Points**，也会自动推进到下一新对象，不再误覆写上一个已标记单位。先点 **New mask** 可显式新建对象；在 **Assign** 中主动点选已有 mask 且未重新绑定时切到作图工具，则替换该对象并在工具栏标黄提示。绘制时右键可撤未完成顶点或当前未确认的手绘草稿，**Undo**／`Ctrl+Z` 按操作顺序撤回已提交的形状。人工形状覆盖交叠的 SAM 像素；mask 变化的已绑定对象保留 ID，需重新确认类型才能拟合托盘。

Registration 工具栏现提供 **Terrain** 与 **Undo terrain**（桌角确认后即可使用，无需等待 SAM3 就绪）：进入 Terrain 后左键依次点多边形顶点、右键或顶部 **Undo** 撤回草稿点，满 3 点后点 **Save polygon** 填写名称、类别与可选 Height（Obstacle 自动固定为 1），保存后停留在 Terrain 模式以便连续标注，点 **Done** 或 `Esc` 返回单位注册；右侧同步切换为 `TerrainPanel`，列出全部已保存地形供随时点选修改属性或二步确认任意删除。在注册 **Assign** 模式下点选画布上未被单位遮挡的已有地形（或其地形名牌），也会像 Live 单位卡一样在旁弹出可拖动的 `TerrainHud` 数据卡，点卡上的 **Info** 即在右侧展开 `TerrainPanel` 进行配置或删除。**Undo terrain** 继续保留作为快速撤销最后一块地形的快捷入口。`Save`／`Start video` 锁定注册后，Live 与 Replay 只读显示已保存地形并用于规则查询。

Terrain 默认选择 **Polygon**。两种标注方式新建地形都默认 **Difficult**，普通 Advance 可穿越和落地，无 Pathfinder 的普通单位执行 Double 时受阻。已保存的 Blocking 等类别保持不变。SAM3 就绪后可切换到 **Click prompt**，左键加入正点，右键加入负点。**Undo** 撤掉最后一点，**Clear** 清空当前草稿。检查候选 mask 和实际要保存的多边形后，点 **Finish** 或按 Enter 打开同一个地形表单。SAM3 加载或出错时仍可使用 **Polygon**。若 **Save**／**Start video** 正在等待地形推理结束，注册编辑暂时锁定，点 **Cancel** 或按 Esc 可继续编辑。

各工具栏统一使用 `OverlayToggles.qml` 提供 `Overlays` 总开关（快捷键 `O`，记忆并恢复上次开关组合）与 `Masks`、`Trays`、`Labels`（胶囊名牌及引线，默认显示实例 ID，悬停或选中时展开为 `A6.1 · Palace Guard`，缺名时保留 ID）、`Terrain` 四项独立图层开关（Replay 显示 `Overlays`／`Trays`／`Labels`）。所有开关仅控制显示可见性：关闭 `Masks` 与 `Trays` 时仍可单独开启 `Labels` 查看单位名牌；关闭 `Trays` 时后台矩形拟合、连续 `Distance`／`LOS` 和 `Move` 快照查询照常运行。Live 中，跟踪有效且当前 mask 非空的单位拟合失败时，可沿用同标定最后接纳且可反投影的框，以虚线显示。点选时当前 mask 和当前接纳框优先于保留框。新拟合通过后显示新的实线框。Live Distance、LOS 和 Move 可使用遮挡态托盘，历史使用当前接纳几何。

Qt 是桌面视频客户端。它通过 MatchApplication 提供注册及存档载入、Live、恢复、B08、表单和 Replay。真实模型、原生交互仍待完整验收。

```powershell
# 在项目根目录运行（先按根目录 README 安装适合目标 GPU 的 PyTorch，再安装项目依赖）：
python -m pip install -r requirements.txt
python -m frontend.qt 'inputs\Ja5-2RIOBXU_full.mp4' --start 3600
```

完整视频为 9:35:57、1080p／60fps，已下载到 inputs，来源见 [记录](../../inputs/Ja5-2RIOBXU_full.source.json)，大视频不进入 Git。前半小时是待机画面，示例从 01:00:00 的该场第一回合开始，单位比原 02:30:00 片段分散；`--start` 为完整视频中的秒数，原片段仍可使用。

复用标注：注册页顶部点 `Load registration`，选择原存档内的 `prompts.json`；等待模型就绪后点 `Start video`。也可直接启动：

```powershell
conda run --no-capture-output -n RankSight python -m frontend.qt inputs/Ja5-2RIOBXU_full.mp4 --registration outputs/sam3_registration/frame_5b58dfca4481
```

该存档包含24个对象，自动定位到45:00；存档帧覆盖 `--start`，`--seconds` 从该帧计时，省略则播到结尾。载入恢复初始mask、原单位ID／类型／属性、桌面标定、地形及已有矩形，注册保持锁定。每次载入新建reference／history目录，原存档不改写；不恢复上次播放进度、追踪器内部记忆或中途失败状态。视频帧不匹配、文件不全会显示拒绝原因；要换存档先Reset。

`python -m frontend` 和 `python -m tools.sam3_registration` 均进入 Qt，参数见 [启动参数](../README.md#启动参数默认值)。`--preview-width` 设置初始画面宽度，视频保持比例。

追踪默认上限为 1.0 Hz。Worker 可提交时处理最新未消费帧，`--inference-fps` 可调整上限。实际更新频率还受模型耗时、视频帧率与界面 tick 影响。

A／B 类型列表使用最小 48 px 高的紧凑条目，上方优先显示兵种名称（`unit_name`／`name`），下方以小一号字附注托盘／分类类型（`classification`／`formation`，例如 `Champion Hero (Inf)`）。主副标题最多各换行两行，超出再省略，拖放预览同样处理。不再显示 Type 编号、详情或 Next；点击／拖放继续绑定原 type，同分类的不同配置不会合并。

1. 检查自动提出的 TL／TR／BR／BL；不准确时 Manual correction，任意顺序点四角，右键或 Undo 撤回，Clear 重选，Auto detect 重试。四点无效时不能继续。确认角点后填 Length／Width（英寸）；72×48 是默认测试值，需手工核对。
2. 模型从启动开始加载，桌面确认后准备拉正首帧特征；未就绪时点输入明确拒绝。可在加载期间分别 Import A／B 选择单方 PDF 或 JSON，取消不改变名单。
3. 注册 Assign 点击和类型卡片悬停、拖放优先按 mask、托盘命中，再按绘制层逆序检查可见胶囊的文字宽度、最小高度、贴边位置和圆角。坐标相对实际绘图区，黑边不参与。地形名牌仅供选择，Live 选中逻辑不变。Points 模式左正右负；点击类型或拖类型到 mask／托盘／单位标签绑定成功后，自动切换到下一对象号，下一次点击开始新目标分割。若此时切回 Assign 且当前目标尚无 mask，会自动选中最近刚赋予类型的 mask，也可直接点图上的 mask 或单位标签重选。N／New mask 仍可手动切换，Undo／Ctrl+Z 撤回上一点。Assign 模式先点 mask 再点类型，或拖类型到 mask，成功后仍保留当前目标以便重新分配。失败／落空／过期拖放不自动推进。未分配或修改待确认的 mask 会在画布胶囊外框与右侧 `Unassigned`／`Re-confirm` 列表中标黄提醒，点击即可定位选中，全部确认后才可 Save／Start。注册不绘制选中外接框，mask／提示点与可切换的托盘叠加保留；直播选框不受影响。两栏独立滚动。军表卡片与拖动预览首行左侧显示单位 ID（A1、B13 等），右侧显示 PDF 行总积分，名称与编制另起行。已绑定卡片显示 `Assigned · M28`，修改后显示 `Re-confirm · M28`。同一卡可原位确认，将已绑定的卡直接指派给新 mask 时自动迁入并把原 mask 置回 `Unassigned`，保存只检查实际注册的 mask。普通类型卡可复用。旧归档按已知来源显示历史 ID，多张卡共用类型且缺少来源时不推断归属。
4. 托盘尺寸只从 PDF 推导或导入目录读取，Qt 不再提供 Tray sizes 手动入口。PDF 中明确底座备注优先于标准表；信息不足保持未知并提示核对资料。旧 JSON 不会自动重算，需重新导入原 PDF 或提供含明确尺寸的目录。已绑定且托盘可用时，Front／F 后点托盘正面边。尺寸和正面进入正式保存。
5. Save／S 保存最终 references 一次并锁定点／类型编辑，仍留注册页；Start video／Space 会先完成注册，再初始化所选 tracker 并开始源播放。底部状态栏统一显示模型就绪进度、状态提示与 Source／Mask／Geom 时间（以及历史写盘警告），mask／托盘开关改为统一样式的图层胶囊；目录列表使用独立的 `catalogA`/`catalogB` 信号，避免状态刷新打断拖拽绑定。
6. Reset 显示确认框，开始新注册，保留已导入目录、桌面设置及原有导出。关闭统一释放应用资源、使在途任务失效，最终历史写入沿用 application 语义。

7. 直播顶部提供模式徽标（区分 LIVE／REPLAY／RECOVERY／RECALIBRATE／DEBUG）、太阳／月亮主题图标按钮（默认深色、不持久化）、`Live | Replay | What-if` 分段切换，以及以分隔线和红框样式区分的 `Reset`；主画面按活动流程着色边框（回放时为紫色外框），主按钮使用高反差中性色，琥珀仅表示选中／焦点，蓝／红区分 A／B 阵营。Live 工具栏左侧为 `Select` 与紧凑图层条（`Overlays | Masks · Trays · Labels · Terrain`，快捷键 `O`），右侧为 `Unit information`、`Recover units`、`Recalibrate` 及收纳 `Debug snapshot` 的 `···` 菜单。默认 Select，点已绑定单位的 mask 或托盘选中。单位菜单保留右侧椭圆弧线排列的 Distance／LOS／Move 及玫红描边的 Correct；左侧独立数值卡（带 A 蓝／B 红侧边色条与快捷 `Info` 按钮）展示兵种名称、分类、`Engaged`/`Wavering` 状态、Kings of War 横排属性条（`Sp`/`Me`/`Sh`/`De`/`US`/`Att`/`Ne`/`Ht`，未知为 —）及特殊规则摘要。选中瞬间左卡结合 `Main.qml` 同步的实际画布视口尺寸，在紧贴半环四向候选＋局域多圈＋全屏超稀疏采样上硬排除半环菜单占位、避让其他单位与邻近名牌（`BoardBadges`），并以引线净距主导就近摆放，之后不随帧微动重跳，且可单独拖拽微调位置，琥珀色引线与边缘锚点自动吸附到左卡最近边缘。空闲或普通选中态隐藏多余的底部提示栏（选中 ID 与 `Clear` 收入定高底栏），仅在 Distance／LOS／Move 或查询受阻时显示 `LiveConsole`。再次点单位重新定位，点空白清除。不显示重复尺寸／朝向数值。右侧 Live Units 按 List A／List B 并排显示单位名称、异常状态及恢复入口，单阵营占满宽度，折叠的 Removed 位于两列下方。
8. 点 Distance／D 再点第二个单位，最近点之间显示青色实线与圆点。得出距离后收起左卡，连线中点旁分两行显示英寸和毫米；等待或失败原因及 Done 留在控制栏。Live 的 LOS／L 在观察者托盘四周显示方向箭头，点其中一个作为本次查询的正面，即可同时查看所有敌方托盘。可随时换箭头，暂停时也会重新计算；在画布或 Live Units 点另一个单位会切换观察者并要求重选正面，点同一单位保留查询。按住箭头跨越多次观测，松开时仍使用按下那一刻的方向。绿色托盘与证据线表示可见，红色托盘表示遮挡，灰色托盘表示缺有效 Height，琥珀色表示不确定。场景缺少有效托盘时，候选可见敌军显示为琥珀色并隐藏证据线；已判定遮挡的敌军仍显示红色。LOS 期间隐藏信息卡和引线，四个方向箭头保留。底部 40 px 单行栏显示摘要和 Done，悬停预览结果和观测时间。Distance 的两个端点以及 LOS、Move 的全场托盘若明确待审，会按 ID 汇总警告。Move 也会提示其他 Yielding 单位。LOS、Distance 和 Move 有明细或警告时，点 Details 可滚动查看、选择和复制全文。按 Esc 先关闭明细，再按一次退出工具。使用遮挡态的 LOS 目标保留结果颜色和填充，边框改为虚线；Distance 在底栏标示遮挡态并提供警告。Move／V 默认 Advance，用四箭头临时指定正面，隐藏信息卡和引线。底栏向上展开七种命令，切换命令保留正面，换单位保留命令并重选正面。Details 按单位、命令和查询轮次区分结果。悬停青色区域可看浅色目的托盘、亮色正面、路径和转向点。Change Facing 按指针方向选择，中心 10 mm 内吸附初始方向。遮挡态标示 occluded，场景缺少托盘时显示 incomplete 及琥珀色虚线轮廓。每段直线的可落地区间连续，转向站和角度采用有限采样。默认按 12.7 mm 设站，7.5° 扫描并在突变处细分至 3.75°。Advance 默认每个位置与朝向格只扩展一个二转站，未着色区域可能有漏采路径。工作线程打包的只读 `SpanBatch` 直接用于批量投影，每个凸多边形独立填入并集。悬停优先选择包含指针的托盘，再比较中心距离、路径长度和转向次数，只还原胜出区间的路径。空区间时不显示悬停托盘。预览不移动正式单位，不写历史。Charge 延后，Offline 仅提供 Distance。
9. Done／Esc 退出当前工具，保留单位选择；Select 模式下 Esc、Clear selection、Q／Space 或点空白清除选择。mask／托盘开关独立于选择状态。菜单、查询和信息展示期间源播放、追踪和历史继续。按 2026-12-19 用户决定，Live Move 与 LOS 选正面、Distance 选第二个单位时固定场景。栏内 `@时间` 表示托盘观测时间。换命令、换正面、短暂遮挡或跟踪失败均沿用原场景。点 Refresh 或重选同一测距目标更新快照。拒绝刷新时仍显示原结果，栏内提示原因，悬停可读全文。换测距目标失败时撤下旧线。退出、换单位、编辑规则、移除所选单位、进入 B08 或 Reset 释放快照。取消 B08 不恢复快照。Offline 随时间轴重新测距。What-if、Offline 和观众窗均无此刷新按钮。

Live 和 What-if 的 `LiveConsole` 与画布浮卡在两种主题下均使用深色半透明底。查询栏悬浮在舞台底部，避开右侧面板，显隐不改变棋盘位置或尺寸。命令和 Details 向上展开。D33 观众窗口不显示此操作栏。

图层开关实底表示开启，空底表示关闭。Live Units、单位资料、Virtual units 和注册面板宽度统一为 300 px，窗口宽度小于 1000 px 时为 276 px。注册完成后显示 `Saved` 状态。在线 Replay、Recovery 和 What-if 用 `Back to Live` 返回，离线 History 用 `Back to Timeline` 返回。Replay／History 顶栏以英寸显示位移，悬停可查完整摘要（含毫米及已记录在摘要中的转角）。`Reset sandbox` 仅重置沙盘，`Reset` 重置整场比赛。

Live 控制台沿用 [半环原型](../../docs/ui-archive/unit-radial-console.html)和[用户设计截图](../../docs/ui-archive/unit-info-reference.png)的布局。点 `Info` 或 `Unit information` 时，在舞台右侧停靠展开 `UnitInfoPanel`（优先覆盖右侧黑边、空间不足时再左移或压缩棋盘；内含共享横排属性条、完整军表只读详情、A／B 分段阵营选择、多行自动换行特殊规则与自定义下拉／复选控件，并随当前选中单位自动切换，关闭或 `Esc` 后恢复原有右侧提示栏）；2026-11-13 接入的其余辅助流程包括：Correct 或 Recover units 进入隔离恢复，操作对齐注册页，支持 `Points`（正／负点）、`Rectangle`（半透明拖拽）与 `Four corners`（四点凸四边形，右键／`Ctrl+Z` 撤未完成顶点）生成黄色候选，并使用统一的图层开关；右侧 `RecoveryPanel` 使用独立列表信号保持拖拽稳定，支持直接点击原 ID 卡片、拖到候选上（悬停绿框高亮）或点击工具栏 `Confirm <ID>` 确认，自动候选仍支持 `Correct`／`No`，`Clear / Retry`／`Back to Live` 保留原追踪。候选时间显示在工具栏，确认等待核心完成对齐后生效；自动搜索要求每个邻体的双向重叠比例及占用并集占候选的比例均严格 `< 0.20`，消融参数 `--auto-recovery-overlap 0.0` 恢复单像素拒绝。写回前裁去轻微贴边重叠，实质重叠则提示具体冲突单位并保留当前候选草稿。B08 的 Recalibrate 在连续原视频上选择四角并提交尺寸，Back to Live 保留原标定；注册期保存的地形会在舞台中按类别半透明绘制；`···` 菜单中的 Debug snapshot 在播放期暂停源时钟与结果接纳、显示当前叠加层以导出对齐帧、mask 与托盘诊断包。Replay 替换主画面为深色毫米棋盘，顶部与工具栏清晰显示 `REPLAY` 徽标、当前步数、时间轴滑块（支持直接点击／拖拽跳步、按阵营着色的步骤刻度及悬停／拖拽预览）、`Overlays`／`Trays`／`Labels` 开关、时间戳、标定版本及无位置单位提示；Previous／Next 或 A／D 切步，Refresh 保持事件，Back to Live／Esc 返回最新实况。除 Debug 主动暂停外，播放期辅助流程保持视频源、追踪和历史运行。

右侧 A／B 列表显示在场单位的跟踪状态，并在待审核时标明候选。选择列表单位只是查看信息，不确认恢复，也不重新绑定；侧栏底部另提供进入恢复视图的快捷按钮。信息卡和视频单位名不重复显示这些标签，后端来源及规则警告保留。

正式客户端固定 adaptive，不再提供 `--tray-search`：质心相对上次实际拟合移动 ≤5% 且原图像坐标二值 mask IoU ≥0.90 时复用矩形（旧面积／32×32 轮廓／长轴条件已于 2026-11-13 P0 移除）；需要重拟合时，质心位移超过托盘短边的 50% 则直接完整搜索，其余先用旧框局部拟合。拟合失败时，以尝试帧压缩 mask 为基准等待变化。底层 full／local 接口用于无窗口对照。稳定门槛见 application/config.py，重拟合见托盘组件文档；空 mask、恢复目标、标定／尺寸变化及新注册不复用旧解。状态栏默认显示源时钟，悬停查看 Src／Mask／Geom 时间。

### What-if 操作

从 Live 或 Replay 选择顶栏 `What-if`。工具栏注明来源与时间，`O` 切换托盘、名牌和地形，沙盒不显示分割蒙版。点选虚拟托盘或右侧 A／B 名单，在选择模式拖动托盘平移，拖动外侧角点绕中心旋转，按住 Shift 吸附 15°。在棋盘外松手取消操作。原位虚线和连线标示改动，琥珀色虚线提醒重叠。无位置单位显示为灰色。半环或名单的 `Remove` 以及 Delete／Backspace 只临时移除虚拟单位。展开 Removed 查看名单，`Ctrl+Z` 撤回，`Reset sandbox` 恢复进入时的布局。

`D` 再点第二个单位测距，`L` 选正面查看单对多 LOS，`V` 选正面与移动命令。选好 Move 正面后箭头收起，可点底栏 `Facing` 重新选择。悬停候选查看路径，出现 `Click to move here` 时点击，以松手位置的合法预览落子。`Esc` 依次收起详情、查询和选择，`R` 在沙盒内禁用。切换到 Replay 或 `Back to Live` 会丢弃推演，正式比赛持续运行。

`what_if_view.py` 按会话与视口缓存定帧，按场景与开关更新虚拟布局，按查询、手势与悬停更新交互层。Move 与 Live 共用路径和目的地绘制，只有沙盒向应用提交精确毫米候选。退出时同步刷新共享图层。离线模式保留 Timeline／History。

### 布局与提示（2026-12-19）

常驻顶栏中的两个布局按钮分别收放次工具栏和右侧栏，仅在当前模式提供对应区域时出现。窗口宽度小于 1000 px 默认收起。手动选择在本窗口中跨模式和尺寸保留，打开 Unit information 或 Terrain 配置时自动展开侧栏。收起不会丢弃资料、地形和重标定尺寸草稿。收起次工具栏时关闭菜单并结束时间轴拖动。注册和恢复的矩形框选过程中，收放任一栏或改变绘图区尺寸、原点会取消本次框选，松手不会提交。沙盘收起侧栏后使用完整可用视口。

底栏用 `noteSummary` 省去本地路径和重复说明，保留缺尺寸、重分配数及错误。悬停查看完整 `note`。离线观测仍按原文去重。`ConsoleToolTip.qml` 统一纯文本换行、宽度和边距，普通提示跟随主题，画布提示始终为深色半透明。禁用主按钮用中性浅填充和细边框。Recovery 保留取景框徽章与舞台彩色边框，2026-12-19 取消顶部分段条。Virtual units 列表行高 32 px，选中用琥珀色，Moved 和 No pose 保留文字，Tab 可聚焦移除按钮。

### 画布层叠与避让（F23，2026-12-19 修订）

从底到顶，`Main.qml` 的舞台按以下顺序绘制。子项的 z 值只在同一父项内比较。

1. `boardImage` 放视频、Replay 截图或 What-if 定帧。沙盘只保留桌面内缘线。Live 与 What-if 共用舞台槽位，实际绘图区由视频宽高比或沙盘的 14 px 上边距、58 px 下边距决定。
2. `boardOverlay` 放地形、单位 mask 与托盘。常规 mask 填色为 76/255，非焦点为 32/255，沙盘虚拟托盘独立使用 38/255。LOS 可见目标仅叠加查询层的 76/255 填色，暂停该单位底层填色，轮廓与实线托盘的基准线宽分别为 1、2 px，保留托盘用虚线。沙盘显示虚拟托盘和原位虚影。
3. `boardInteractive` 放选框、查询证据（测距线、LOS、Move 范围）、正面及流程提示。按 2026-12-19 用户决定，各视口按显示比例换算测距线宽与圆点半径，先绘暗边再绘亮青色内层。无刻度，端点重合时只画一个接触点。
4. 绘图区的 `BoardBadges` 在这些图像之上。悬停名牌优先于选中名牌、Distance 目标及其他名牌，同级按后绘制者优先。Assign 先查 mask 和托盘，再按名牌实际圆角和层级命中。悬停不接管 Live 或 What-if 点击。
5. 舞台 z=2 放地形或单位 HUD，包含引线、半环和卡片。Move 预览与正面箭头在 HUD 内分别为 z=1.5、5。距离读数为舞台 z=3，侧栏阴影和侧栏为 4、5，悬浮查询栏为 6。弹出菜单和模态对话框由窗口叠加层管理。

沙盘优先保护平移中心和四角旋转柄，再考虑原位虚影。半环右侧不足时可翻到左边，信息卡按实际高度就近放在手柄旁或同侧上下方。拖动后按归一化坐标保留卡片中心，缩放时限制在可视范围内。单击卡片、收放侧栏和编辑其他单位不会重排它。换选、取消选择或所选单位位姿改变后恢复自动排布。各模式单位名牌默认显示 ID，悬停或选中展开，测距两端也展开。Python 提供归一化单位边界和初始位置。QML 按实际尺寸先排观察者，再排测距目标，避让读数、测距线、手柄、半环和卡片。胶囊与单位边界间的最短距离不超过 40 逻辑 px，分离时由 QML 绘制短引线。正面箭头允许覆盖名牌并优先接收点击。测距读数沿屏幕法线偏移，边界空间不足时优先换侧。

Live 和 What-if 选中单位及 Distance 双端保持全亮。LOS 纳入观察者、可见、被挡、不确定和缺高度单位，弧外目标不纳入。其他单位的名牌底、边框、阵营点及常规几何叠加降至 0.42，文字另用低亮度墨色和深描边保持可读。选中或查询不改变几何输入。侧栏、浮卡、菜单和查询栏以 140 ms 淡入，顶部模式色条同速过渡，均用 OutCubic。视频、mask、托盘和名牌位置没有补间。

### 界面术语（F21）

| 文案 | 含义 |
| --- | --- |
| Live / Replay | 在线实况／已完成动作回放，`Back to Live` 返回最新实况 |
| Timeline / History | 离线时间轴／已记录动作，`Back to Timeline` 返回时间轴 |
| Save / Saved / Start video | 完成注册／已保存且锁定／开始播放 |
| Undo / Undo terrain | 撤回当前草稿或沙盘操作／撤回最近保存的地形 |
| Reset / Reset sandbox | 重开整局注册／仅恢复进入沙盘时的局面 |
| Select / Distance / LOS / Move | 选择／最近距离／视线／移动预览，`Done` 退出工具 |
| Correct / Recover units | 矫正选中实例／打开恢复流程 |
| Remove / Restore | Live Units 悬停或键盘聚焦显示 ×，需确认移除，可恢复。沙盘名单悬停、选中或 Tab 聚焦显示移除图标，包括 No pose 行。Space 激活焦点按钮，Delete／Backspace 优先移除该行，否则移除所选单位。半环也可临时移除，支持撤回 |

### 观众窗口

启动时追加 `--audience`（也支持 `--offline RESULT --audience`），或点顶栏 **Audience**。宽度不足 1000 px 时按钮只显示屏幕图标。将 **RankSight - Audience** 拖到副屏或用 OBS 窗口采集。`F11` 或双击画面切换全屏，`Esc` 退出全屏。关闭观众窗口不影响比赛，关闭控制台会同时退出。

`AudienceWindow.qml` 在注册时只播原图，之后跟随 Live／Replay／What-if 或 Timeline／History。回放显示紫色步骤角标，推演显示品红角标。维护期间只显示已提交的拉正棋盘，Debug 随源暂停。观众看不到 Masks、候选、草稿和操作控件。`UnitBriefCard.qml` 在两窗共用，观众端关闭 Info 与拖动，保留 Select 和未完成 Distance 的信息卡及引线。详见[展示边界](../../docs/frontend/audience-window-design.md)。

### 解说画笔与激光笔

Live、Replay、What-if 和离线 Timeline／History 左下角的 `TelestrationDock.qml` 仅供操作端使用。点 Pen 直接画红线，再点选红、琥珀、青、白。Laser 在最后松手 2.5 秒后用 0.8 秒整批淡出。Undo 撤回上一笔画笔，Clear 清空两层并保留工具。右键或第一次 Esc 退回指针，Ctrl+Z 仍用于原工作流。

`telestration.py` 由桥持有，管理可用性、临时笔迹和计时。`TelestrationLayer.qml` 在两窗各用两张 Canvas，画笔和激光独立更新。操作端标注层在指针态为舞台 z=1.5，绘制态为 3.5，工具条为 7。观众只看笔迹。切换模式或回放事件、离线显式跳转、整盘还原和进入维护时清空。连续播放、布局变化和观众重开保留笔迹。详见[解说标注设计](../../docs/frontend/telestration-design.md)。

### 窗口与发布边界

`frontend.qt.window.create_window(qgui_app, match, visible=True, preview_width=960, open_audience=False)` 接管传入的比赛应用并返回 `(engine, bridge)`。调用方保留两者，退出时用 `destroy_window(engine, bridge)` 先停表，再在上下文对象仍有效时销毁 QML。`visible=False` 时两个窗口都不显示。加载失败也释放应用。窗口关闭、`aboutToQuit` 与调用方可以重复调用 `bridge.close()`。

`match_clock.py` 在 Qt 主线程维护一个 15 ms 定时器。首次桌角检测和发布早于定时器启动。`bridge.advance()` 和定时器走同一入口，每次调用一次 `match.tick()`，再接收桌角结果并发布。源播放进度、模型工作与历史记录仍归应用管理。离线直接跳转会同步更新当前几何查询。

| QML 入口 | 更新条件 |
| --- | --- |
| `ui.uiState` | 控件或面板值改变。目录、进度、A／B 名单、名牌、控制台与 Move 预览另有独立信号。 |
| `ui.video` | 新视频、回放画面或推演定帧，提供版本和宽高。点击仍核对实际画面 URL 中的版本。 |
| `ui.overlay`、`ui.interactive` | 各自的图层版本与可用性。后台叠加完成和暂停时返回的查询均可单独更新。 |
| `ui.audienceOpen`、`ui.audience`、`ui.audienceBadges` | 观众开关、只读画面和名牌。独立视口驱动卷尺缩放，不额外推进比赛或确认帧。 |
| `ui.telemetry` | 源、观测和几何时间、离线请求位置与观测说明、状态提示和错误。相同视频帧内也可更新进度条。 |
| `flow.state`、`flow.fields` 及各列表 | 辅助流程、资料表单和列表分别通知。重新加载资料或地形时才填入编辑值。 |

兼容调用方仍可读取完整的 `bridge.state` 和订阅 `changed`。所有属性先写入，再发通知，以便窗口调整尺寸时同步读到同一批数据。`Main.qml` 的窗口级 `modes` 区分播放阶段、有效工作流、注册绘图模式与工具，显式传给 `WorkflowControls.qml`。例如 N 允许在模型就绪前新建对象，按钮仍等模型就绪。Replay 的 A／D 始终由回放控制器限制在有效步骤内。

`workflows.py` 保留命令、草稿引用和按下／释放时的候选检查。`profile_form.py` 与 `terrain_view.py` 组装显示值并解析输入，Obstacle 高度来自规则常量。`replay_view.py` 分开缓存时间轴、步骤说明和冻结画面。切回 Live 时同步显示最新源和叠加。半环与避让算法共用菜单尺寸和弧线坐标，实际信息卡宽 274 px，避让时按 278 px 宽和 162／186 px 的估算高度留空。

2026-11-11 独立验收：CPU 真实视频解码配受控模型输出覆盖桌角／尺寸拒绝、点／多对象／撤回、A／B 导入／绑定、尺寸／正面、一次保存锁定、播放交接及 Reset。窗口加载的按钮同名冲突及 Flow 只读属性赋值已修正；用户报告后由 Terra-low 定向复查，桌面设置与注册两页均在 CPU offscreen/software 下加载，无属性绑定错误。当前窗口布局／实际点击拖放、取消文件选择、Reset 在途结果、真实模型／GPU及原生桌面未验证；受控播放不证明真实 tracker 或性能。证据在 `outputs/refactor_checks/qt_registration_terra_20261111`。

Live 后续集中验收检查了真实 QML 点选／半环／第二目标、两种窗口大小、公共几何距离／有正面 LOS／移动候选、固定菜单与更新选框、过期叠加及工具／Reset 清理、短段源推进。左边缘遮挡已修正并做局部 QML 复查。真实 tracker 持续输出／历史写入、所有 Estimated 组合和原生桌面／GPU仍未完整验证，详见 [TODO I16](../../TODO.md#7-叠加层与解说交互)。

代码导航：`window.py` 加载可用字体、暴露窗口级 `Appearance` 深浅色状态并组装 Qt、`Theme.qml` 集中管理深／浅色配色（琥珀选中／焦点＋A 蓝／B 红阵营色）、字体及字号/圆角刻度、`ConsoleButton.qml` 与 `ConsoleIcon.qml` 提供统一按钮样式与矢量图标（`visualFocus` 仅在键盘导航显式描边）、`ConsoleComboBox.qml` 与 `ConsoleCheckBox.qml` 提供深浅色一致的下拉框与复选框、`StatStrip.qml` 提供 `UnitHud` 与 `UnitInfoPanel` 共用的 Kings of War 横排属性条、`OverlayToggles.qml` 提供紧凑图层条（总叠加与四项细粒度图层开关）、`TerrainDialogs.qml` 提供新建地形弹窗与撤销确认、`TerrainHud.qml` 与 `TerrainPanel.qml` 提供注册期已有地形的浮动数据卡与右侧编辑／删除面板、`BoardBadges.qml` 在矢量层渲染圆角胶囊名牌与地形标签、`bridge.py` 适配输入／展示状态与独立目录/名牌信号、`live.py` 维护窗口内 Live 选择、避让半环与名牌的左卡定位并调用几何查询、`workflows.py` 路由辅助流程命令、表单与交互叠加，`replay_view.py` 绘制带起止虚影和运动箭头的历史棋盘，`profile_form.py` 与 `terrain_view.py` 生成资料展示值，`ConsoleTextField.qml` 复用现有输入框主题和焦点样式、`board.py` 拆分为纯视频帧、后台线程（`qt-overlay`）按紧密包围盒及二维积分占用图自动避让摆放名牌并输出布局的透明静态叠加层，以及瞬时响应选框／查询／提示点／桌角的透明交互层，分别通过 `BoardImages` 提供拥有自身像素的 QImage，QML 三层叠放交由 Qt 场景图合成，不再在每帧视频播放时逐像素混色。核心不导入 Qt。使用方式依据 Qt 官方 [Image provider](https://doc.qt.io/qtforpython-6/PySide6/QtQuick/QQuickImageProvider.html)、[Image](https://doc.qt.io/qt-6/qml-qtquick-image.html) 和 [FileDialog](https://doc.qt.io/qt-6/qml-qtquick-dialogs-filedialog.html)；同步提供图像、关闭缓存与点击版本校验是本客户端的选择。

Qt 启动时注册 `MatchTheme.Theme` 单例；窗口徽标和流程工具栏通过 `modeStyle()` 取色。`TerrainFields.qml` 由新增和编辑共用，`ModalDialog.qml` 提供复位及地形对话框外观，`ErrorBanner.qml` 显示地形和单位资料的校验错误。`SegmentedBar.qml` 用于模式和阵营选择，`FloatingHudCard.qml` 提供浮动资料卡的外观与拖动。

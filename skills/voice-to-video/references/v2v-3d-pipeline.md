# 3D 灰模 V2V 工作流操作指南 (v4.3)

本指南说明如何通过 **「3D 建模（Colab Hunyuan3D-2.1）→ Blender 灰模预演 → Google Flow V2V 渲染 → 可选 Colab 4K 60fps 升级」** 链路，精确控制镜头运动、场景空间布局与多镜切点。

---

## 适用边界

- **允许上传 Flow V2V**：无声 3D 灰模 / Blender Previs `.mp4`（`-an`，非真人素模、机甲、载具、建筑场景）。
- **禁止上传 Flow V2V**：真人实拍或带人声 `.mp4`（会触发 Flow `p=speech_edit` 拦截；此类素材继续走 `prep_v2v_segments.py` 抽音轨与分镜表翻拍）。

---

## Step 1：准备 3D 资产（`.glb`）

已有 `.glb` 资产可直接跳至 Step 2；需要从参考图转 3D 网格时：

1. 在 Flow 站内用 `Nano Banana 3` 生成中性灰底或原生透明底（RGBA PNG）、主体无遮挡的设定图，并裁出单个主体视角图（`hero_crops/*.png`）。
2. 启动免费 Colab GPU 会话，运行 `Hunyuan3D-2.1`（`Tencent-Hunyuan/Hunyuan3D-2.1`，含 PBR 贴图）将单图批量转换为 `.glb` 网格，并渲染四视图拼图（`glb_4views.jpg`）确认几何完整。
3. 将 `.glb` 拉回本地项目目录（如 `work/colab_3d/glbs/`），**立即终止 Colab 会话**并执行 `colab ls` 确认无残留运行实例。

---

## Step 2：Blender 灰模预演渲染（Previs `.mp4`）

1. 用无头 Blender（Python 脚本）搭建场景基础体块、导入 `.glb` 资产、设置 24fps 相机轨迹与关键帧动画（支持单段 10s 内按帧号切多机位硬切）。
2. 使用 EEVEE / Workbench 导出**无音轨** H.264 灰模视频：
   - 分辨率：`1280×720` 或 `1920×1080`
   - 帧率：`24fps`
   - 音频：`-an`（必须无声）
3. 抽取 `2fps` 灰模接触表，先确认构图、比例、运镜轨迹与切点无误后再进入 Flow 渲染。

---

## Step 3：Google Flow V2V 渲染

1. 将过审的灰模 `.mp4` 放入 `<artifact_dir>/browser_sandbox/uploads/<name>.mp4`。
2. 在 Google Flow 项目页（`https://flow.google.com/`）：
   - 因浏览器沙盒在 Google 认证页禁止自动化上传本地文件，**请用户在 Flow 面板手动点击 1 次 `上传媒体`** 将灰模 `.mp4` 上传入库。
   - 选择 **`Omni 1.2 Flash`**，确认目标时长（如 `10s`）、比例（`16:9`）与输出数量（`x1`），挂载已上传的灰模 `.mp4` 及站内风格/角色参考图，输入画面材质、光影与氛围提示词提交生成。
3. 下载结果（先下 `720p` 抽帧确认，通过后再下载免费的 **`1080p 已高清重塑`**）。

---

## Step 4：可选 Colab 4K 60fps 升级

当 `1080p @ 24fps` 成品验收通过且需要 4K 60fps 母版时，在免费 Colab GPU 运行内置脚本 `scripts/colab_4k60_upscale.py`（纯 PyTorch 实现，无需 `basicsr`）：

```bash
python3 scripts/colab_4k60_upscale.py \
  --input /content/master_1080p.mp4 \
  --output /content/master_4k60.mp4 \
  --target-fps 60 \
  --wdn 0.30 \
  --grain 2.4
```

- **切点感知插帧**：自动检测硬切边界（或用 `--cut-frames` 手动指定帧号），`Practical-RIFE v4.25` 不会跨切点插帧产生重影；
- **4K 超分**：`Real-ESRGAN general-x4v3` FP16 分块超分至 `3840×2160`（竖屏/方屏自动适配），保留原片音轨；
- **流式低内存**：采用 2 帧滑动窗口，任意时长成片均可稳定运行；
- 拉回成品后**立即销毁 Colab 会话**并执行 `colab ls` 确认 `0` 活跃会话。

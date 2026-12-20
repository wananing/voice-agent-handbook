# VoxCPM

> 仓库：https://github.com/OpenBMB/VoxCPM
> 许可：代码与模型权重均为 Apache-2.0（允许免费商业使用）
> 分析基于：commit f772e49；推理部署节补充 2026 Q4 `vLLM-Omni` 与 `nano-vllm-voxcpm` 核实进展
> 状态：草稿
> 最后更新：2026-12-19

## 定位

VoxCPM 是面壁智能（OpenBMB）开源的无离散分词器（tokenizer-free）语音合成模型。该模型不依赖离散音频 codec 码本，而是采用**扩散自回归（Diffusion Autoregressive）**架构在 AudioVAE 的连续隐空间内直接预测语音潜变量。当前主干版本为 **VoxCPM2**（2B 参数，基于 MiniCPM-4 骨干，覆盖 30 种语言与 9 种中文方言，原生输出 48 kHz 音频，见 `README_zh.md:43-54`）；同仓库亦向下兼容轻量级版本 VoxCPM1.5（0.6B，44.1 kHz）与 VoxCPM-0.5B（16 kHz）。

与同类开源 TTS 模型的核心差异：

- **音色控制维度完整**：支持仅输入参考音频（无需配套转写文本）的零样本克隆、在待合成文本首部通过圆括号注入自然语言风格指令，以及不提供参考音频、纯凭文本描述合成新音色（Voice Design）。
- **句内音频流式粒度细**：自回归主循环每推进一步产出一个连续 latent patch 即可立即送入流式解码器输出音频块。
- **开源许可无商业限制**：代码与官方模型权重均采用 Apache-2.0 协议，明确允许免费商用（`README_zh.md:54`）。

在实时语音 Agent 级联链路中，VoxCPM 适合作为短语级切分输入、句内流式输出音频的高采样率 TTS 节点；生产高并发部署需配合外部连续批处理推理引擎 `nano-vllm-voxcpm` 或 `vLLM-Omni`。

## 整体架构

```
text ─►（可选）TextNormalizer(wetext，默认关闭) ─► 中文多字 token 强制拆分为单字
reference_wav / prompt_wav(+prompt_text) ─►（可选 ZipEnhancer 降噪）─► AudioVAE 编码 ─► prompt_cache
                         ▼
输入序列：[参考潜变量] 文本 token <audio_start> [自回归续写音频 patch …]
                         ▼   每一步自回归（LM 帧率 6.25 Hz）
   TSLM / RALM（MiniCPM-4 骨干）─► LocDiT（flow matching，默认 10 步，CFG 2.0）─► 1 个 patch 的连续 latent
                         ▼   streaming=True 时即时解码
   AudioVAE.streaming_decode().decode_chunk ─► 48 kHz PCM 音频块（VoxCPM2）
   stop_head 判定生成结束
```

**模型结构**：由 `LocEnc → TSLM → RALM → LocDiT` 四级模块串联，在 AudioVAE 连续隐空间内逐帧自回归，每步通过局部扩散模块 `LocDiT` 执行 flow matching 采样生成单个音频 patch（`README_zh.md:386`、`src/voxcpm/model/voxcpm2.py:VoxCPM2Model._inference`），架构范式属于“自回归骨干 + 局部连续扩散 + 流式 VAE 解码”，而非“自回归语言模型 + 离散 RVQ 码本”。VoxCPM2 参考音频输入重采样为 16 kHz、合成输出为 48 kHz；VoxCPM1.5 输出为 44.1 kHz（`README_zh.md:372`）。

**进程与并发模型**：本仓库原生推理为单进程同步 Python generator，未内置后台工作线程池；`base_lm` 与 `residual_lm` 的静态 KV cache 固定按 `batch_size=1` 分配（`voxcpm2.py:184,199`），因此单实例进程内不支持并发请求。调用 `optimize()` 可通过 `torch.compile` 编译单步前向与 DiT 网络（`voxcpm2.py:279`），并在实例初始化阶段自动执行一次预热推理（`core.py:99-104`）。

**流式能力分析**：

- **音频流式输出（支持）**：自回归主循环每完成一步推理即将当前 patch 的连续 latent `yield` 给调用方（`voxcpm2.py:1095-1110`），外层通过有状态的 `audio_vae.streaming_decode()` 逐块还原波形（`voxcpm2.py:956-962`）。按 LM 6.25 Hz 步率计算，每个输出块对应约 160 ms 音频（推断）；首块音频仅需完成参考与文本序列的 prefill、1 步 `LocDiT`（默认 `inference_timesteps=10`）及 1 次 VAE 分块解码（推断）。
- **文本流式输入（不支持）**：模型输入序列固定按 `[参考] 文本 <audio_start> [音频]` 拼接，待合成文本必须在启动生成前一次性完整提供（`voxcpm2.py:845-858`）。
- **吞吐与首包基准**：本仓库原生 PyTorch 路径仅披露 RTX 4090 上的实时率（RTF）：VoxCPM2 约为 `0.30`，VoxCPM1.5 约为 `0.15`（`README_zh.md:379-380`），未提供原生路径首包（TTFB）数值；外部推理引擎实测数据见下文“推理部署与 2026 Q4 服务化演进”。
- **流式模式关闭异常重试**：非流式模式默认在“合成音频与文本长度比 ≥ 6”时触发最多 3 次重新采样以剔除拖长坏例，而流式模式因首块已提前发出，直接关闭了该重试保护（`voxcpm2.py:486-488,835-837`），偶发漏读或尾音异常拖长将直接送达播放端。
- **高层入口重复构建参考缓存的开销**：高层封装 `core.VoxCPM._generate` 在每次请求时均重新调用 `build_prompt_cache` 对参考音频做 VAE 编码（`core.py:266-277`）；常驻服务应直接调用底层 `VoxCPM2Model.build_prompt_cache` 与 `generate_with_prompt_cache_streaming`（`voxcpm2.py:695,791`）在启动期缓存固定音色特征。

**音色与韵律控制**：

- **零样本克隆**：VoxCPM2 支持三种克隆输入组合（`README_zh.md:161-194`）：①仅传入 `reference_wav_path`（无需参考音频转写文本）；②传入 `prompt_wav_path + prompt_text` 执行上下文续写式克隆；③同时提供两路参考以获得最高音色相似度（VoxCPM1.5 与 0.5B 仅支持续写式克隆）。
- **自然语言风格控制与音色设计**：支持在文本首部添加圆括号风格指令（如 `(稍快一点，欢快的语气)`，`README_zh.md:172-178`），或在不提供参考音频时直接用文本描述目标性别、年龄、音色与情绪特征合成新音色（`README_zh.md:47`）。官方文档同时说明音色设计与可控克隆受采样随机性影响，“结果可能因生成次数而异，建议尝试生成 1~3 次”（`README_zh.md:642`），生产环境需固定 `seed` 筛选固化参考样本。
- **多语言与混读**：覆盖 30 种语言且无需显式语言标签，可通过 `seed` 参数锁定随机种子（`core.py:_generate`）。

**中文前端与发音控制**：

- **文本规范化（TN）默认关闭**：`normalize` 参数默认为 `False`（`core.py:193`）；显式开启后调用基于 `wetext` 实现的 `src/voxcpm/utils/text_normalize.py`（文件头注释注明部分正则规则移植自 CosyVoice）。
- **单字粒度切分**：分词阶段通过 `src/voxcpm/model/utils.py:mask_multichar_chinese_tokens` 强制屏蔽词表中的多字中文 token，将其统一拆分为单字 token 输入骨干网络。
- **多音字纠音**：仓库未提供显式拼音或音素覆写标注语法，多音字消歧完全依赖上下文语义（待确认）。

**推理部署与 2026 Q4 服务化演进**：

- **本仓库内置形态**：提供同步 Python API（`src/voxcpm/core.py:VoxCPM`）、命令行工具（`src/voxcpm/cli.py`）与交互演示界面（`app.py`）；单实例显存占用分别为 VoxCPM2 约 8 GB、VoxCPM1.5 约 6 GB、VoxCPM-0.5B 约 5 GB（`README_zh.md:381`）。端侧实验路径 `llama.cpp-omni` 在 Apple M4 Pro 上运行 RTF 约为 `1.76`（尚慢于实时，`README_zh.md:360`）。
- **`nano-vllm-voxcpm` 专用高吞吐引擎**（外部配套仓库核实）：基于定制 CUDA / Triton 算子与 FlashAttention 实现，针对 VoxCPM 结构引入纯文本预填充掩码跳过（text-only prefill skip-mask）与融合 LongRoPE Q/K 计算，提供异步调度与 FastAPI HTTP 服务。VoxCPM2 的 RTF 降至约 **0.13**（VoxCPM1.5 约 **0.08**）；在 RTX 4090 低并发（`c ≤ 3`）下客户端首包延迟约为 **100–200 ms**，H800 上引擎内部首块生成耗时可压至 30 ms 以内。
- **`vLLM-Omni` 标准化生产集成**（2026 Q4 核实）：`vLLM-Omni` 将 VoxCPM2 纳入单阶段（single-stage）AR + LocDiT + AudioVAE 连续批处理服务框架，原生暴露 OpenAI 兼容的 `POST /v1/audio/speech` 流式分块输出接口，并支持通过 `vae_first_decode_every` 调节首包解码步数。在 L40S / A100 / H800 单卡单并发条件下，端到端首包延迟（TTFB）实测约为 **110–160 ms**；但在高并发（`c ≥ 8–10`）负载下，受单步 LocDiT 扩散计算开销制约，必须针对目标显卡收紧 `max_num_seqs` 并调优分桶参数，否则排队延迟易退化至秒级。

## 关键代码路径

| 功能 | 入口 | 说明 |
|---|---|---|
| 高层合成接口 | `src/voxcpm/core.py:VoxCPM.generate` / `generate_streaming` | 串联参考降噪、构建 prompt cache、可选 TN 与模型推理 |
| 模型初始化与预热 | `src/voxcpm/core.py:VoxCPM.__init__`、`from_pretrained` | 按需加载 ZipEnhancer 降噪模型，`optimize=True` 时执行编译预热 |
| 参考音色特征缓存 | `src/voxcpm/model/voxcpm2.py:VoxCPM2Model.build_prompt_cache` | 执行参考音频 VAE 编码，支持跨请求持久化复用 |
| 复用缓存的流式生成 | `src/voxcpm/model/voxcpm2.py:VoxCPM2Model.generate_with_prompt_cache_streaming` | 跳过重复参考编码；流式路径下禁用坏例重试 |
| 扩散自回归主循环 | `src/voxcpm/model/voxcpm2.py:VoxCPM2Model._inference` | 逐帧运行骨干 LM 与 LocDiT 采样，由 `stop_head` 判定终止 |
| 流式 VAE 波形解码 | `src/voxcpm/model/voxcpm2.py:VoxCPM2Model._generate_with_prompt_cache` 内的 `audio_vae.streaming_decode()` | 维护跨块解码器状态，逐 patch 还原 48 kHz 波形 |
| 中文文本规范化 | `src/voxcpm/utils/text_normalize.py:TextNormalizer` | 基于 `wetext`，默认未启用 |
| 事后词字级时间戳对齐 | `src/voxcpm/timestamps/stable_ts.py` | 合成结束后调用 `stable-ts`（Whisper）执行强制对齐 |

## 对各机制的回答

- **判停**：不涉及。
- **打断与截断**：原生流式接口为同步 generator，调用方在收到打断信号后停止迭代或关闭 generator 即可立即终止后续 patch 的扩散采样，中止粒度约为 160 ms（推断，`src/voxcpm/model/voxcpm2.py:VoxCPM2Model._inference`）。可选扩展 `voxcpm[timestamps]` 基于 `stable-ts` 提供合成后词级/字级对齐（`README_zh.md:244-258`），但属于整段生成后的离线后处理而非流式同步时间戳，无法直接用于实时流式播放中途的精确字级截断记账。
- **首音优化**：模型具备单步 160 ms patch 级句内流式输出结构优势；生产接入时须在进程启动期预构建并复用 `prompt_cache`、开启编译预热或部署于 `nano-vllm-voxcpm` / `vLLM-Omni` 上，配合上游 LLM 按短语或首逗点切分喂入文本。
- **工具回合 / 会话恢复**：不涉及。
- **音频前处理**：仅针对**音色克隆参考音频**提供预处理（`denoise=True` 时调用 `iic/speech_zipenhancer_ans_multiloss_16k_base` 降噪，另含默认关闭的 `_trim_audio_silence_vad` 静音裁剪），不处理用户侧实时上行语音。
- **评测**：`README_zh.md:400-450` 公布了 Seed-TTS-eval（VoxCPM2 `test-ZH` CER `0.97` / SIM `79.5`）与 CV3-eval 多语种评测表；仓库未附带评测复现脚本。

## 取舍与局限

- **流式首块理论延迟低，但 2B 骨干 + 局部扩散单步算力密集**：逐 patch 解码消除了攒够数秒语音 token 的结构性等待，但 2B 参数量配合每步 10 次 LocDiT 迭代使高并发吞吐显著低于 0.5B 级纯离散 token 模型，单卡并发容量须按目标首包 SLA 实测压测。
- **流式路径缺乏坏例兜底保护**：流式输出无法撤回已下发音频块，关闭长度比异常重试后，极短文本或超长复杂句偶发的漏字、复读与拖音需依靠上游控制单次送审句长规避。
- **风格指令与音色设计存在采样波动**：自然语言音色设计不宜在每次在线对话回合中动态生成，更稳妥的工程做法是离线固定 `seed` 生成目标音色样本后，在线走缓存过的 `prompt_cache` 零样本克隆路径。
- **跨项目自报指标口径不一**：VoxCPM 官方 README 的 Seed-TTS `test-ZH` 表中 VoxCPM2 相似度（`79.5`）高于 CosyVoice3-0.5B（`78.0`），而 IndexTTS 官方 README 的 CV3-Eval `zh` 表中 VoxCPM2 说话人相似度（`74.99`）则低于 CosyVoice3-0.5B（`80.01`）；选型前应在自有业务语料上执行双盲主观听测。
- **适用定位**：适合对采样率（48 kHz）、零样本免转写克隆及 Apache-2.0 商用合规有明确要求的自建级联链路；算力受限场景可平滑降级至同接口的 VoxCPM1.5（0.6B）。

## 相关

- 机制页：[首音优化](../../03-mechanisms/first-audio.md)、[打断与截断](../../03-mechanisms/interruption.md)、[音频前处理](../../03-mechanisms/audio-preprocessing.md)、[评测](../../03-mechanisms/evaluation.md)
- 对比页：[模型对比矩阵](../../05-comparison/model-matrix.md)

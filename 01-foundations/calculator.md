# 首音预算计算器

本页基于 [延迟预算](latency-budget.md) 与 [首音](../03-mechanisms/first-audio.md) 中的分段累加模型，用于估算并对照普通回合与工具回合的"有声音首音"和"有内容首音"。

在端到端 S2S 预设下勾选"静默收口 + 本地模板 TTS 播报"，可对比模型回传再生成（实测约 2.10 s）与跳过再生成、由本地 TTS 合成播报（推算约 1.32 s）的耗时差异。

<LatencyCalculator />

## 命令行脚本

同一计算逻辑位于 [`skills/voice-agent-handbook/scripts/latency_budget.py`](../skills/voice-agent-handbook/scripts/latency_budget.py)，可在本地直接运行：

```bash
python3 skills/voice-agent-handbook/scripts/latency_budget.py --preset list

python3 skills/voice-agent-handbook/scripts/latency_budget.py \
  --preset cascade-naive \
  --preset cascade-optimized \
  --preset s2s-button
```

预设参数包含实测值与推算值（详见各预设说明）。如需代入特定网络环境下的厂商实测分段耗时，可通过 [`voice-agent-kit`](https://github.com/wananing/voice-agent-kit) 的 `vak bench` 采集后填入对应参数。

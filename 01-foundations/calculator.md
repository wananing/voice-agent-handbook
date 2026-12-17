# 交互式首音延迟预算计算器

本页把 [延迟预算](latency-budget.md) 与 [首音机制](../03-mechanisms/first-audio.md) 中的公式做成了可实时调节的分段预算器，同时对比 **普通回合** 与 **工具回合** 的「有声音首音（Sound-First）」和「有内容首音（Content-First）」。

> [!TIP]
> 切换到 **端到端 S2S · 按键实测** 预设后，勾选工具回合右上角的 **「启用静默收口 + 本地模板 TTS 直念」**，可以直观看到为什么跳过 S2S 模型再生成能把工具回合首音从 `2.10 s` 压回 `1.32 s`。

<LatencyCalculator />

## 命令行版本（离线可跑）

同一套预算模型也随仓库内置在 Coding Agent Skill 脚本 [`latency_budget.py`](../skills/voice-agent-handbook/scripts/latency_budget.py) 中，可在终端直接对比多组方案：

```bash
# 查看全部内置预设
python3 skills/voice-agent-handbook/scripts/latency_budget.py --preset list

# 对比级联朴素实现（3.60 s）、级联优化版（1.08 s）与 S2S 按键实测（0.92 s / 工具回合 2.10 s）
python3 skills/voice-agent-handbook/scripts/latency_budget.py \
  --preset cascade-naive \
  --preset cascade-optimized \
  --preset s2s-button
```

如果要用真实网络下的云厂商实测耗时替代推算参数，可使用配套运行时 [`voice-agent-kit`](https://github.com/wananing/voice-agent-kit) 的 `vak bench` 命令测量各环节 P50 / P90 后填入上方滑块。

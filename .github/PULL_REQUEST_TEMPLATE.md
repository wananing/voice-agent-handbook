## 变更类型

- [ ] 新增 / 更新项目拆解页（`04-projects/`，按 `_templates/project.md` 结构）
- [ ] 更新机制页或对比矩阵（`02-architectures/`、`03-mechanisms/`、`05-comparison/`）
- [ ] 核实并回填「待确认」实测项（附测试条件与样本量）
- [ ] 更新 Coding Agent Skill（`skills/voice-agent-handbook/`）或在线站点配置

## 核对清单

- [ ] 所有源码结论均写到 **文件路径 + 函数/类名**，并在页首或出处标注 **commit hash**
- [ ] 数字明确区分口径：**实测**（附环境与样本量 `n`）、**仓库自述**（附原文档出处）或 **代码推断 / 待确认**
- [ ] 如新增/修改了项目结论，已同步更新对应 `03-mechanisms/*.md` 末尾的项目对比表与 `05-comparison/` 矩阵
- [ ] 本地运行 `python3 scripts/validate_handbook.py` 通过（无断链、SVG 浅深色成对）

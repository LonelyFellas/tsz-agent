# tsz-agent

所有用户沟通使用简体中文。Python 3.13，uv 管理依赖，FastAPI/PydanticAI/SQLAlchemy。

## 边界

- 正确答案、干扰项都必须来自 tsz-rust 授权接口返回的有效已发布词义，模型仅选候选引用。
- Agent 不连接业务数据库，不批准题目，不自行修改正式词库。所有结果 requires_human_review=true。
- 不把模型自评或未确认总结写成已生效规则。审核撤销、乱序、来源变化必须使旧经验停止用于新任务。
- 禁止记录密钥、完整 HTTP headers 或原始异常消息。模型费用未知时保留 null，不伪报 0。
- 数据库迁移显式执行；API/worker 启动不得自动迁移。

## 工作流

Superpowers 可用时，按任务调用对应技能：新功能的 `brainstorming`、`writing-plans` 和执行技能，Bug 的 `systematic-debugging`，需要回归测试时的 `test-driven-development`，完成前的 `verification-before-completion`。复用相同设计、验证和审查证据，不重复执行。测试任务加载 [test](.agents/skills/test/SKILL.md)，需要环境准备时加载 [dev-env](.agents/skills/dev-env/SKILL.md)，已授权交付时加载 [ship](.agents/skills/ship/SKILL.md)；这些项目约束无论插件是否可用均适用。

Superpowers 不可用时依据项目规则完成任务：新功能先核对现有能力与依赖，再按风险记录必要设计和验收；Bug 先固定现场、建立失败基线并定位根因，再沿原路径回归；完成前验证实际结果。不假装已调用插件，在交付结果中说明不可用。项目规则和用户明确指令优先于插件通用流程，尤其是：

- 小改动直接实施并定向验证；需求、方案和授权已明确时继续实施。只有影响产品行为、范围、不可逆风险或缺少授权的决定才提问，不为流程单独要求设计审批。
- 业务逻辑及可稳定复现的 Bug 优先测试先行，先确认失败再修复；纯文案、静态样式、文档等低风险变更不强制新建测试。不得为了形式删除已完成的有效代码或覆盖用户改动。
- 检查、审查及交付按本仓技能执行；不因通用技能重复最终门、逐任务审查或自动提交。子代理仅在宿主能力和授权允许时使用。

从 origin/main 创建 codex/ 任务分支及独立 worktree，复用已有本任务 checkout。首次空仓初始化没有 main 时可直接使用任务分支。
未经授权不提交、推送、合并或部署。不绕过已有 hooks。

验证流程与隔离约束维护在 [test](.agents/skills/test/SKILL.md)，本地 API/worker、数据库和模型来源维护在 [dev-env](.agents/skills/dev-env/SKILL.md)，交付按 [ship](.agents/skills/ship/SKILL.md)。

`.agents/skills` 是流程维护位置，`.claude/skills` 仅作兼容入口。真实 tsz-rust 联调、真实模型额度调用与模拟测试分别报告；缺环境和跳过不算通过，普通本地测试不自动授权真实模型调用。

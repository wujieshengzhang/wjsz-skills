# WJSZ Skills

面向组织内各项目的可复用 Agent Skills。

- [Development Acceptance](skills/development-acceptance/SKILL.md) 针对本次改动选择、执行和记录必要的验收检查。可用 `$development-acceptance` 显式调用。
- [Review PR](skills/review-pr/SKILL.md) 审查 GitHub PR，自动修复 P2、处理冲突并合并通过验证的变更。用 `$review-pr` 执行，或用 `$review-pr 只审查` 获取报告。
- [PharmSense 药企官网发现](skills/pharm-sense-source-discovery/SKILL.md) 从最新榜单和协会目录寻找药企官网，核对历史清单与已有抓取规则。用 `$pharm-sense-source-discovery` 查找新来源。
- [PharmSense 抓取规则工作台](skills/pharm-sense-crawl-rules/SKILL.md) 接入药企栏目，验证分页、正文、会议材料和管线快照。用 `$pharm-sense-crawl-rules` 配置并验证规则草稿。

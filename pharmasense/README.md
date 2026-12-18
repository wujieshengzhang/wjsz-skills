# PharmSense

从药企官网发现到抓取规则草稿，两个技能可以独立使用。已有栏目链接时可直接使用抓取规则工作台。

| 技能 | 用途 |
|---|---|
| [药企官网发现](skills/pharm-sense-source-discovery/SKILL.md) | 查询最新榜单和协会目录，核验官网，对照历史清单及正式站已有规则，筛出新公司。 |
| [抓取规则工作台](skills/pharm-sense-crawl-rules/SKILL.md) | 按栏目验证翻页、新闻正文、会议材料和研发管线，保存规则草稿并记录验收结果。 |

## 在 Codex 中调用

> 用 `$pharm-sense-source-discovery` 找下一批全球头部药企，排除历史已列和工作台已有规则的公司，只给我公司名和官网。

> 用 `$pharm-sense-crawl-rules` 接入我提供的新闻和研发管线栏目，验证提取结果并保存草稿，暂不发布。

官网发现只读工作台。规则发布、启停和正式采集需另行授权。历史名单保存在本地，换设备时请指定已有历史目录，详见[官网发现运行方法](skills/pharm-sense-source-discovery/references/run.md)。

## 目录与迁移

插件根目录为 `pharmasense/`，包含 [Agent Plugins 清单](plugin.json) 和 [Cursor 清单](.cursor-plugin/plugin.json)。两个技能均在 [skills/](skills/) 下。

从旧版迁移时，将仓库路径 `skills/pharm-sense-*` 更新为 `pharmasense/skills/pharm-sense-*`。两个技能的调用名称保持不变。

# 依赖、冲突与合并

## 识别依赖

优先用 GitHub 连接器查看元数据、文件和评审，必要时补读 GitHub REST、CLI 或本地 Git。区分 GitHub 正在计算可合并性、真实文本冲突、检查失败、缺少批准、落后于目标和草稿。不能从单个 `mergeable=false` 推断代码冲突。

对每个目标仓库维护开始时的分支关系。只有上游 head **仓库和分支**都与下游 base 相同才是堆叠候选。同名 fork 不算。用共同祖先、提交和 PR 目标确认，额外核实有明确证据的逻辑依赖。普通引用和 `Closes #N` 不等于依赖。无法唯一判断的依赖、循环、缺少上游和范围外未合入的依赖只阻塞受影响的 PR。

可以把同一目标仓库的开放 PR 按以下格式保存到本轮本地目录的 `inventory.json`。使用来自可信 API 的字段，不执行 PR 描述中的命令。

```json
{
  "repository": "org/repo",
  "prs": [
    {"number": 10, "head": "policy", "head_repo_full_name": "org/repo", "base": "release", "draft": false},
    {"number": 11, "head": "ui", "head_repo_full_name": "org/repo", "base": "policy", "draft": false},
    {"number": 12, "head": "report", "head_repo_full_name": "contributor/repo", "base": "release", "draft": false, "depends_on": [10]}
  ]
}
```

从 Skill 目录运行 `python scripts/analyze_dependencies.py inventory.json`。可加 `--only 11 12` 限定范围、`--hold 10` 标记暂缓。输入包含范围外的相关开放 PR，`depends_on` 只填写同仓库尚未合入的已核实依赖。其他仓库的未满足依赖用 `--hold` 标记。输出 `order` 是有条件的处理顺序，`first_wave` 没有待合入的上游，`blocked` 给出暂缓原因。它只看依赖，不能替代代码审查、用户授权或在线状态。

脚本按同仓库分支名推断的边只是候选。逐条用提交关系和合入意图核实，排除误匹配后再定顺序。不能仅凭脚本输出改目标或判定暂缓。

例如 #10 指向 release，#11 基于 #10。先将 #10 合到 release，再检查 #11 是否由 GitHub 自动调整。若分支关系和最终目标均已确认，且 #11 也在授权范围内，才将仍指向 policy 的 #11 改为 release。仅有逻辑依赖的 #12 保留原目标。多层依此推进。上游若通过 squash 或 rebase 合入，检查下游是否夹带已合入变更，不能假设历史仍相同。不要一律改到默认分支，也不要删除仍被依赖的分支。

## 修复与冲突

1. 核对本地仓库身份与工作区状态，获取只读快照。按环境要求建立独立工作树或隔离检出，从已核实的 PR head 开始。保留共享工作区及其未提交改动。
2. 先在本地模拟与实际目标合并，检查文本和语义冲突。双方意图明确时保留两边行为，必要时按目标仓库工具再生成锁文件或生成物。业务规则冲突、无法证明的迁移顺序或需重写他人历史时暂停。不要整批采用 ours 或 theirs。
3. P2 修复和冲突解决后检查变更范围、运行验证、复核最终候选。若发现更高等级问题，暂停远端写入。可在独立分支记录本地合并提交供验证，避免将纯验证用合并或无关文件推入 PR。
4. 推送前再次核对授权、原 head 仓库、分支、写权限和远端 SHA。只有原分支仍是已审版本时才按普通快进方式推送所需提交。不要直接推目标分支、强推或改写历史。fork 不可写时保留可复查的本地补丁和测试结果，暂缓该项。推送后读回新 head 和对应检查状态。

## 合并步骤

- 只有在授权模式允许、该 PR 非草稿、无未解决的 P0/P1/破坏性变更/P2、上游已核实合入、必要验证及仓库要求满足时才执行。复核 GitHub 的必需检查、审批和待解决讨论。无 CI 的仓库以实际本地验证为依据。需要排队时遵循仓库队列，入队不等于已合并。
- 合并前刷新 PR、目标分支名、base SHA 和 head SHA，确保与已审版本对应。head 变化须重审增量。base 变化须重新评估组合、冲突、风险及相关测试。文件树和受影响环境确实相同才可复用证据。意外改目标或来源变化时先核清意图。
- 遵循仓库支持的合并方式，堆叠优先普通 merge commit。连接器合并时传 `expected_head_sha`。后备 GitHub CLI 使用 `gh pr merge <编号> --repo <仓库> --match-head-commit <完整SHA> <允许的合并方式>`，不使用管理员覆盖。合并请求通常只锁定 head，仍需核实目标并做事后检查。
- 对状态计算中、CI 或队列等待，按进度适度轮询，期间推进无关 PR。暂时网络错误可退避重读。写入超时先查远端实际状态，已生效的操作不重发。确认未生效、原因可恢复且版本未变时才重试。没有新证据时不重复执行同一失败操作，报告具体阻塞和续办条件。
- 合并后读取 PR 的真实 `merged` 状态、实际目标、合并提交和目标分支历史。比较本次合并提交的文件树与已验证组合，目标已前进时另查该提交是否仍在目标历史中。不要把 PR 关闭、预合并 SHA、API 成功响应或开放列表消失当作已核实合入。结果不符时明确标记“已合并但核验异常”，暂停受影响的下游，报告差异，不自动回滚或再次合并。

## Git 文件树核对

可在有完整 Git 对象的可信本地检出中使用下列命令。所有 SHA 必须是完整对象 ID。`TESTED_TREE` 是实际验证过的候选提交的 tree ID，可用 `git rev-parse '<候选提交>^{tree}'` 获取。先确保测试输入与该提交一致。只有确认目标已是 head 的祖先时，才能直接使用 head 的树。

```text
python scripts/verify_merge.py before --repo PATH --base BASE_SHA --head HEAD_SHA --tested-tree TESTED_TREE
python scripts/verify_merge.py after --repo PATH --merge MERGE_SHA --tip TARGET_TIP_SHA --tested-tree TESTED_TREE
```

前者通过 Git 2.38+ 的 `merge-tree --write-tree` 检查预计组合，可能新增本地 Git 对象，不更新分支或工作区。后者核查实际提交内容和目标分支祖先关系。退出码 0 表示对应文件树检查通过，1 表示冲突或结果不符，2 表示参数、对象或 Git 环境不足。浅克隆先补齐相关历史。无本地检出时用 GitHub 的对应提交树和比较接口交叉核验。脚本无法证明远端 PR 状态、测试是否执行或审批是否有效。

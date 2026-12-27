# 微博收藏整理 · Weibo Favorites

把几百条微博收藏先变成一张能筛选的短表。选好以后，想学的方法写成 Obsidian 笔记，想再看的视频留下带用途的入口。

A local-first Agent Skill for triaging Weibo bookmarks and organizing them in Obsidian. The Python helper runs offline and never changes your Weibo account.

[安装](#安装) · [试用样例](#试用样例) · [操作指南](skills/weibo-favorites/references/guide.md) · [English](#english)

## 你会得到什么

| 你收藏的内容 | 在表里选什么 | 下次怎么找 |
| --- | --- | --- |
| 一篇讲自动化验收的长文 | 归档到 Obsidian 后取消收藏 | 按“怎样验收一个自动化任务”找到步骤、例外和原文 |
| 想周末看的纪录片 | 归档到 Obsidian 并保留收藏 | 在片单里按片名、主题和作者打开原帖 |
| 只看到一段引子，正文暂时打不开 | 待处理 | 保留来源，补齐后再判断 |
| 已经失去参考价值的旧消息 | 取消收藏 | 进入本批待核对清单 |

**每次只看变化。** 本地先按编号和原帖直链去重，模型按需查看小批节选。只精读选中的内容，默认不整段转写视频。遇到同编号冲突、仅限手机查看或缺关键正文，先保留。

> [!IMPORTANT]
> 筛选、归档和取消收藏是三个独立动作。脚本只生成文件和候选清单。实际清理须用户明确授权当批范围，并核对原帖和归档完整性。

## 安装

用已有的 [Skills CLI](https://github.com/vercel-labs/skills) 安装，按提示选择宿主。

```sh
npx skills add crystletouch41-blip/weibo-favorites --skill weibo-favorites
```

也可以下载仓库，把 [skills/weibo-favorites](skills/weibo-favorites) 整个目录放进宿主支持的技能目录。已有同名技能时先保留原版本。

在 Codex 中从这句开始，附上本批导出数据，或指定已授权且登录的浏览器页面。

> $weibo-favorites 整理我的新增微博收藏，先给我筛选表。已有记录跳过，暂时不改微博。

选好后导出选择文件，保留出表底稿，再交给助手。

> $weibo-favorites 按这份选择归档到我指定的 Obsidian 目录。需要回看的视频只留入口，内容缺失的单列。

## 试用样例

只需 Python 3.9+ 和浏览器。下载仓库后在仓库根目录运行以下命令。所有样例均为虚构，示例网址不指向真实推荐内容。

```sh
python3 skills/weibo-favorites/scripts/wb.py --vault demo-archive init
python3 skills/weibo-favorites/scripts/wb.py --vault demo-archive diff examples/demo.json --out delta.json
python3 skills/weibo-favorites/scripts/wb.py --vault demo-archive sheet delta.json --out review.html
```

[样例](examples/demo.json) 有 5 行。合并 1 条重复、暂留 1 条仅手机可见的记录，你会看到 **3 条待选**。双击 `review.html`，搜索或按分类筛选，选完点“导出选择”。关闭前请保存，重新打开页面时可载入上次选择。

把导出的 JSON 以 `choices.json` 命名放到当前目录，再核对去向。

```sh
python3 skills/weibo-favorites/scripts/wb.py --vault demo-archive plan choices.json --base delta.json --out plan.json
```

输出已存在时命令会停止。下一次使用不同的批次目录或文件名。真实底稿、选择文件、筛选页和笔记都应放在公开仓库以外。

## 数据与运行条件

- **本地脚本**负责建空目录、查重、分批预览、出表和回读。默认 HTML 版只用 Python 标准库。已有相应运行时的用户可选 [Excel 扩展](skills/weibo-favorites/references/guide.md#2-生成筛选表并核对决定)。
- **助手**负责按授权取得可见内容、判断用途、提炼知识、写入和验收。这里没有自动抓取器。也可以只用自己提供的 [JSON 数据](examples/demo.json)。不要提供 Cookie、密码或令牌。
- **隐私**　生成的 HTML 包含本批内容，点开原帖会访问微博。交给在线助手的材料按宿主的设置处理。脚本无需联网，不会发送笔记或浏览器凭据。
- **测试**　运行 `python3 -B tests/smoke.py`，在临时目录检查增量去重、820 条模拟记录、来源冲突、待补和归档判定。

## English

Install the skill with the command above or copy the complete skill folder into your agent's skills directory. Run the three demo commands with Python 3.9+ and open `review.html` locally. Filter by topic, choose an action, and export your decisions before closing. The demo uses fictional data. Keep real review files outside your repository. The helper does not log in, scrape, or remove bookmarks. The agent handles authorized reading and note-taking. Any removal requires a separate, explicit instruction for the current batch.

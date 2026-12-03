#!/usr/bin/env python3
"""Initialize a unified short/long/ai-drama market scan session directory and templates."""

from __future__ import annotations

import argparse
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import re
from datetime import date, timedelta
from pathlib import Path


PLATFORM_SLUG_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("fanqie", ("番茄", "fanqie")),
    ("zhihu", ("知乎", "盐言", "盐选", "zhihu")),
    ("qimao", ("七猫", "qimao")),
    ("dianzhong", ("点众", "书鬼", "ishugui", "dianzhong")),
    ("heiyan", ("黑岩", "heiyan")),
    ("qidian", ("起点", "qidian")),
    ("jjwxc", ("晋江", "jjwxc")),
    ("ciweimao", ("刺猬猫", "ciweimao")),
    ("hongguo", ("红果", "hongguo")),
    ("douyin", ("抖音", "shortdramas", "douyin")),
)


def safe_root(raw: str) -> Path:
    root = Path(raw).expanduser().resolve()
    if root.parent == root:
        raise ValueError("Refusing to initialize a filesystem root.")
    return root


def sanitize_slug(text: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\s]+", "_", text.strip())
    return cleaned.strip("_") or "multi"


def normalize_platform_slug(raw: str) -> str:
    """Map Chinese/mixed platform names to canonical ASCII slugs for downstream handoff."""
    lowered = raw.strip().lower()
    matched: list[tuple[int, str]] = []
    for slug, keywords in PLATFORM_SLUG_PATTERNS:
        positions = [lowered.find(kw) for kw in keywords if kw in lowered]
        if positions:
            matched.append((min(positions), slug))
    if matched:
        matched.sort(key=lambda item: item[0])
        ordered: list[str] = []
        for _, slug in matched:
            if slug not in ordered:
                ordered.append(slug)
        return " / ".join(ordered)
    if re.fullmatch(r"[a-z0-9][a-z0-9_\-]*", lowered):
        return lowered
    return "[待填：选择 canonical slug（fanqie / zhihu / qimao / dianzhong / heiyan / qidian / jjwxc / ciweimao / hongguo / douyin）]"


def default_quote_style(platform_slug: str) -> str:
    if platform_slug == "zhihu":
        return "「」（知乎盐言）"
    if platform_slug in ("fanqie", "qimao", "dianzhong", "heiyan", "qidian", "jjwxc", "ciweimao"):
        return "“”"
    return "[待填：“”（大陆各平台默认） 或 「」（仅知乎盐言）]"


def build_report_title(platform: str, track: str) -> str:
    if track == "ai-drama":
        return f"# AI 短剧/漫剧市场扫榜报告：{platform}（{track}）"
    if track == "both":
        return f"# 网文与 AI 短剧跨体量扫榜报告：{platform}（{track}）"
    return f"# 网文市场扫榜报告：{platform}（{track}）"


def build_report_template(
    platform: str,
    track: str,
    source_mode: str,
    scan_date: str,
    rescan_date: str,
) -> str:
    quality_default = "内置参考降级" if source_mode == "baseline" else "[待填：OK / 数据稀疏 / 内置参考降级]"
    source_default = (
        "内置历史参考基线（未完成实时榜单校验）"
        if source_mode == "baseline"
        else "[待填：本次实采公开榜单 URL 或用户投喂来源]"
    )

    extra_section = ""
    if track in ("short", "both"):
        extra_section += """
## 短篇专项维度（情绪与传播）

### 情绪热度排行
| 排名 | 情绪类型 | 榜上样本数 | 趋势 | 代表作（仅作样本记录） |
|---|---|---|---|---|
| 1 |  |  | ↑/→/↓ |  |

### 短篇核心特征洞察
- 主力篇幅区间：
- 高频开头 3 句模式：
- 结局偏好（HE / BE / 开放式）：
- 标题与导语/简介规律：
- 高频主角人设：
"""
    if track in ("long", "both"):
        extra_section += """
## 长篇专项维度（题材与追读）

### 题材热度排行
| 排名 | 题材 / 细分标签组合 | 榜上样本数 | 趋势 | 代表作（仅作样本记录） |
|---|---|---|---|---|
| 1 |  |  | ↑/→/↓ |  |

### 新元素三级甄别（跨样本重复才标趋势）
- **新题材信号**：
- **新金手指 / 机制变体**：
- **高频新噱头（警惕同质化）**：
- **主力字数区间与书名热词**：
"""

    if track == "ai-drama":
        extra_section += """
## AI 短剧 / 漫剧专项维度（创作者后台供需 + 红果实采）

### 1. 官方供需与飙升蓝海交叉（来自短剧创作者中心 `shortdramas.com`）
| 题材 | 供需/飙升表现 | 新上作品数 | 官方核心创意标签 | 竞争评估（蓝海/红海） |
|---|---|---|---|---|
|  |  |  |  |  |

### 2. AI 剧 vs 漫剧爆款样本与热评洞察（来自红果 `hongguoduanju.com` + 抖音热播榜）
| 排名 | 剧名 | 形态（AI剧/漫剧/沙雕） | 热度 / 收藏 / 季数集数 | 核心卖点与热评爽点/雷点 |
|---|---|---|---|---|
| 1 |  |  |  |  |

### 3. 平台政策与激励风向
- 最新官方激励计划 / 审稿红线（如红果 40× 旁白 ≤20% 线、虚拟形象确权、剧名 ≤20 字规范）：
"""

    if track == "both":
        extra_section += """
## 跨体量与「网文 → AI 短剧」改编信号对比
- 短篇先爆发、正外溢至商业长篇的情绪母题或脑洞：
- 长篇已验证、适合季播切片改编为 AI 短剧/漫剧（`ai-drama-script-studio`）的高视觉奇观/强冲突题材：
- 高赞热评/书评共性雷区提醒：
"""

    sample_table_header = (
        "| 排名 | 剧名 | 形态与题材标签 | 核心公开指标（热度/收藏/集数季数） | 截断公开简介与热评焦点 |"
        if track == "ai-drama"
        else "| 排名 | 书名 | 题材/标签 | 核心公开指标（在读/热度/收藏/字数） | 截断公开简介 |"
    )

    return f"""{build_report_title(platform, track)}

- 扫榜日期：{scan_date}
- 赛道类型：{track}
- 采集方式：{source_mode}
- 数据来源：{source_default}
- 有效样本数：0
- 数据质量：{quality_default}
- 建议复扫时间：{rescan_date}
- 问题摘要：无

---

## 市场概况
- 核心发现：[待填：基于有效样本总结一句话市场核心判断]
{extra_section}
## 风口与饱和预警
- 正在爆发：
- 即将起风：
- 即将饱和 / AI 同质化高危区：

## 清洗后公开样本明细（简介截断 ≤120 字）

{sample_table_header}
|---|---|---|---|---|
"""


def build_brief_template(
    platform: str,
    track: str,
    source_mode: str,
    scan_date: str,
) -> str:
    platform_slug = normalize_platform_slug(platform)
    quote_default = default_quote_style(platform_slug)
    quality_default = "内置参考降级" if source_mode == "baseline" else "[待填：OK / 数据稀疏 / 内置参考降级]"
    feasibility_note = (
        "中 — 内置参考降级模式强制封顶「中」，动笔前须实时复扫或小成本试水"
        if source_mode == "baseline"
        else "[待填：高/中/低] — [待填：写清同类样本数、趋势与依据；数据稀疏时不得标高]"
    )

    if track == "ai-drama":
        topic_block = f"""### 选题 1：[待填：一句话选题梗概（内部说明，非正式剧名）]
- 推荐写作管线：`ai-drama-script-studio`
- 目标平台：{platform_slug}
- 建议体量模板：[待填：ai-drama（MiniMax-H3写实）/ comic-drama（高奇观漫剧）/ shadiao（沙雕短剧）]
- 目标制作后端：[待填：minimax-h3 / jimeng / general]
- 红果 40× 与旁白控制预案：[待填：单集旁白≤20% 或 抖音解说流豁免]
- 高赞热评爽雷点：[待填：抽读 TOP 详情页高赞热评提炼观众买单爽点与弃剧雷区]
- 题材与情绪组合：[待填：主题材 + 核心情绪/视觉奇观]
- 核心情绪痛点：[待填：观众最买单的情绪缺口或奇观期待]
- 能爆假设：[待填：跨样本总结的爆点逻辑]（`待试写/市场验证`）
- 市场验证：[待填：同类样本 N 部 + 供需/飙升趋势 ↑/→/↓ + 同质化/反例观察]
- 差异化原创脑洞切口：[待填：强制置换的新奇观 / 新身份 / 新反转方向，严禁照抄榜上原剧剧情]
- 正式备选剧名方向（跨型谱 3 风格，红果≤20字）：[待填：①意象/概念短名 2–8 字；②半句悬念/反差短语 6–12 字；③按需附信息流钩子（≤20字且无《》<>【】空格与夸张营销词）]
- 可行性：{feasibility_note}
- 失败风险：[待填：最容易崩的点，如烧心憋屈/算力崩脸/旁白超线]
- 最小验证动作：[待填：如用 ai-drama-script-studio 过写前 5 问预匹配并试写第 1–3 集检验钩子与时长]"""
    elif track == "short":
        topic_block = f"""### 选题 1：[待填：一句话选题梗概（内部说明，非正式书名）]
- 推荐写作管线：`webnovel-short-studio`
- 目标平台：{platform_slug}
- 建议体量模板：[待填：flash（0.8–3万字超短篇）/ microdrama（2–5万字微短剧短中篇）]
- 建议推进叙事类型：[待填：dialogue / first_person / rules]
- 建议对话引号：{quote_default}
- 题材与情绪组合：[待填：主题材 + 核心情绪拉扯]
- 核心情绪痛点：[待填：读者最买单的情绪缺口]
- 能爆假设：[待填：跨样本总结的爆点逻辑]（`待试写/市场验证`）
- 市场验证：[待填：同类样本 N 本 + 趋势 ↑/→/↓ + 同质化/反例观察]
- 差异化原创脑洞切口：[待填：强制置换的新规则 / 新身份 / 新反转方向]
- 正式备选书名方向（跨型谱 3 风格）：[待填：①意象/概念短名 2–8 字；②半句对白/悬念截断 6–12 字；③商业高CTR信息流钩子（禁机械复读单一逗号套路），严禁拿选题梗概直接当书名]
- 标题与导语参考方向：[待填：适配目标平台的标题型谱配比与导语字数建议]
- 可行性：{feasibility_note}
- 失败风险：[待填：最容易崩的点]
- 最小验证动作：[待填：如先交 webnovel-short-studio 跑脑洞 5 问压测并试写前 500 字定调]"""
    elif track == "long":
        topic_block = f"""### 选题 1：[待填：一句话选题梗概（内部说明，非正式书名）]
- 推荐写作管线：`webnovel-long-studio`（商业连载长篇/中长篇默认；若为传统出版/厚重社科世界观长篇改用 `story-world-architect` → `story-outline-architect` → `story-prose-writer`）
- 目标平台：{platform_slug}
- 建议体量模板：[待填：long-commercial（5万–200万字+商业连载）/ long-literary（传统出版厚重长篇）]
- 建议推进叙事类型：[待填：爽文升级循环 / 脑洞悬疑推进 / 情感拉扯 / 传统多维叙事]
- 建议对话引号：{quote_default}
- 题材与情绪组合：[待填：主题材 + 核心情绪与升级期待]
- 核心情绪痛点：[待填：读者追读最买单的长期期待缺口]
- 能爆假设：[待填：跨样本总结的爆点与留存逻辑]（`待试写/市场验证`）
- 市场验证：[待填：同类样本 N 本 + 趋势 ↑/→/↓ + 同质化/反例观察]
- 差异化原创脑洞切口：[待填：强制置换的新金手指机制 / 新身份处境 / 新爽点循环]
- 正式备选书名方向（跨型谱 3 风格）：[待填：①意象/概念短名 2–8 字；②反差/职业锚点 4–10 字；③高CTR信息流钩子（番茄/七猫/起点按平台配比），严禁拿选题梗概直接当书名]
- 标题与导语参考方向：[待填：适配目标平台的书名点题度、简介【标签】与黄金三章钩子建议]
- 可行性：{feasibility_note}
- 失败风险：[待填：最容易中期疲软或同质化的点]
- 最小验证动作：[待填：如交 webnovel-long-studio 搭核心升级体系与 10 章细纲并试写黄金三章]"""
    else:
        topic_block = f"""### 选题 1：[待填：一句话选题梗概（内部说明，非正式书名/剧名）]
- 推荐写作管线：[待填：`webnovel-short-studio` / `webnovel-long-studio` / `ai-drama-script-studio` / 传统出版长篇三件套（若涉「网文→AI短剧」同步开发请写明主先发与改编路径）]
- 目标平台：{platform_slug}
- 建议体量模板：[待填：flash / microdrama / long-commercial / long-literary / ai-drama / comic-drama / shadiao]
- 建议推进叙事类型：[待填：若走网文填 dialogue / first_person / rules / 爽文升级循环；若走 ai-drama-script-studio 请替换为「目标制作后端」与「红果 40× 与旁白控制预案」]
- 建议对话引号：{quote_default}
- 题材与情绪组合：[待填：主题材 + 核心情绪拉扯]
- 核心情绪痛点：[待填：读者/观众最买单的缺口]
- 能爆假设：[待填：跨体量样本总结的爆点逻辑]（`待试写/市场验证`）
- 市场验证：[待填：同类样本 N 条 + 趋势 ↑/→/↓ + 跨媒介/同质化观察]
- 差异化原创脑洞切口：[待填：强制置换的新规则 / 新身份 / 新反转方向；含网文→AI短剧可视性评估]
- 正式备选书名方向（跨型谱 3 风格）：[待填：①意象/概念短名 2–8 字；②半句悬念/反差短语 6–12 字；③商业信息流钩子（若同时拍红果短剧须≤20字），严禁拿选题梗概直接当书名]
- 标题与导语参考方向：[待填：适配目标平台的标题型谱配比与导语/开屏钩子建议]
- 可行性：{feasibility_note}
- 失败风险：[待填：最容易崩的点]
- 最小验证动作：[待填：如先用对应下游技能试写前 500 字 / 黄金三章 / 前 3 集验证留存]"""

    return f"""# 选题简报：{platform}（{track}）

- 扫榜日期：{scan_date}
- 对应扫榜报告：`扫榜报告.md`
- 赛道类型：{track}
- 采集方式：{source_mode}
- 有效样本数：0
- 数据质量：{quality_default}

> 下游交接说明：本文件四路兼容 `webnovel-short-studio`（≤5万字短篇/微短剧）、`webnovel-long-studio`（5万–200万字+商业连载长篇网文）、`ai-drama-script-studio`（AI 短剧/漫剧/沙雕短剧）及传统出版长篇三件套（`story-world-architect` → `story-outline-architect` → `story-prose-writer`）。下游仅吸收情绪骨架与平台规律，**强制置换核心脑洞、规则机制、人物与反转角度**，严禁照抄榜上作品。

---

## 推荐选题（按可行性从高到低排序，2–3 个为宜）

{topic_block}
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="初始化统一网文与 AI 短剧扫榜目录，生成标准 扫榜报告.md 与 选题简报.md 模板。"
    )
    parser.add_argument("--root", required=True, help="工作区或项目根目录（将在其下创建 扫榜/...）")
    parser.add_argument("--platform", required=True, help="目标平台名称（如 番茄短故事、知乎盐言、起点、红果短剧、多平台）")
    parser.add_argument(
        "--track",
        choices=("short", "long", "ai-drama", "both"),
        default="short",
        help="扫榜赛道：short（短篇网文）/ long（长篇网文）/ ai-drama（AI短剧与漫剧）/ both（跨体量）",
    )
    parser.add_argument(
        "--source-mode",
        choices=("ego-browser", "builtin-browser", "user-input", "baseline"),
        default="ego-browser",
        help="采集方式标记",
    )
    parser.add_argument("--outdir", default="", help="可选自定义输出目录（默认 <root>/扫榜/<YYYYMMDD>_<平台>_<track>）")
    parser.add_argument("--dry-run", action="store_true", help="仅预览不写入")
    args = parser.parse_args()

    try:
        root = safe_root(args.root)
    except ValueError as exc:
        parser.error(str(exc))

    today = date.today()
    scan_date = today.isoformat()
    rescan_days = 14 if args.track == "ai-drama" else (21 if args.track in ("short", "both") else 45)
    rescan_date = (today + timedelta(days=rescan_days)).isoformat()

    if args.outdir.strip():
        out_dir = Path(args.outdir).expanduser().resolve()
    else:
        slug = sanitize_slug(args.platform)
        out_dir = root / "扫榜" / f"{today.strftime('%Y%m%d')}_{slug}_{args.track}"

    files = {
        "扫榜报告.md": build_report_template(
            platform=args.platform.strip(),
            track=args.track,
            source_mode=args.source_mode,
            scan_date=scan_date,
            rescan_date=rescan_date,
        ),
        "选题简报.md": build_brief_template(
            platform=args.platform.strip(),
            track=args.track,
            source_mode=args.source_mode,
            scan_date=scan_date,
        ),
    }

    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    created: list[Path] = []
    skipped: list[Path] = []
    for name, content in files.items():
        dest = out_dir / name
        if dest.exists():
            skipped.append(dest)
            continue
        created.append(dest)
        if not args.dry_run:
            dest.write_text(content.rstrip() + "\n", encoding="utf-8")

    print(f"outdir={out_dir}")
    print(f"track={args.track} source_mode={args.source_mode}")
    print(f"created={len(created)}")
    for p in created:
        print(f"  + {p.name}")
    print(f"skipped={len(skipped)}")
    for p in skipped:
        print(f"  = {p.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

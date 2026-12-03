#!/usr/bin/env python3
"""Validate market radar outputs (扫榜报告.md & 选题简报.md) for quality gates and track-aware handoff."""

from __future__ import annotations

import argparse
import json
import re
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


PLACEHOLDER_RE = re.compile(
    r"\[待填[^\]\n]*\]"
    r"|\[待基于[^\]\n]*\]"
    r"|\[高\s*/\s*中\s*/\s*低\]"
    r"|\[dialogue\s*/[^\]\n]+\]"
    r"|\[“”\s*/[^\]\n]+\]"
    r"|\[主题材\s*\+[^\]\n]+\]"
    r"|\[读者最买单[^\]\n]*\]"
    r"|\[跨样本总结[^\]\n]*\]"
    r"|\[同类样本[^\]\n]*\]"
    r"|\[强制置换[^\]\n]*\]"
    r"|\[适配目标平台[^\]\n]*\]"
    r"|\[最容易崩的点\]"
    r"|\[如先跑[^\]\n]*\]"
    r"|\{\{[^{}\n]+\}\}"
)

SAMPLE_COUNT_RE = re.compile(r"^-\s*\*{0,2}有效样本数\*{0,2}[：:]\s*[\[`*]*(\d+)", re.M)
QUALITY_RE = re.compile(r"^-\s*\*{0,2}数据质量\*{0,2}[：:]\s*(.+)$", re.M)
DATE_RE = re.compile(r"^-\s*\*{0,2}扫榜日期\*{0,2}[：:]\s*[\[`*]*(\d{4}-\d{2}-\d{2})", re.M)
SOURCE_RE = re.compile(r"^-\s*\*{0,2}数据来源\*{0,2}[：:]\s*(.+)$", re.M)
RESCAN_RE = re.compile(r"^-\s*\*{0,2}建议复扫时间\*{0,2}[：:]\s*[\[`*]*(\d{4}-\d{2}-\d{2})", re.M)
FEASIBILITY_RE = re.compile(r"^-\s*\*{0,2}可行性\*{0,2}[：:]\s*[\[`*]*(?!高\s*/\s*中)([高中低])", re.M)

SAMPLE_SECTION_HEADING_RE = re.compile(r"^#{2,3}\s+.*(?:清洗后|公开样本|样本明细)", re.M)
TABLE_SEP_RE = re.compile(r"^\|[\s:\-|]+\|$")

COMMON_HANDOFF_KEYS = (
    "推荐写作管线",
    "目标平台",
    "建议体量模板",
    "核心情绪痛点",
    "能爆假设",
    "市场验证",
    "差异化原创脑洞切口",
    "可行性",
    "失败风险",
    "最小验证动作",
)

NOVEL_ONLY_KEYS = (
    "建议推进叙事类型",
    "建议对话引号",
)


@dataclass
class CheckIssue:
    level: str  # "error" or "warning"
    file: str
    code: str
    message: str


def extract_quality(text: str) -> str:
    m = QUALITY_RE.search(text)
    if not m:
        return ""
    return m.group(1).strip().strip("[]`* ")


def has_field(block: str, key: str) -> bool:
    m = re.search(rf"^-\s*\*{{0,2}}{re.escape(key)}\*{{0,2}}[：:]\s*(.*)$", block, re.M)
    return bool(m and m.group(1).strip())


def has_field_pattern(block: str, key_pattern: str) -> bool:
    m = re.search(rf"^-\s*\*{{0,2}}(?:{key_pattern})\*{{0,2}}[：:]\s*(.*)$", block, re.M | re.I)
    return bool(m and m.group(1).strip())


def count_sample_table_rows(report_text: str) -> int | None:
    """Count non-empty data rows in the cleaned public sample table of 扫榜报告.md."""
    m = SAMPLE_SECTION_HEADING_RE.search(report_text)
    if not m:
        return None
    rest = report_text[m.end() :]
    next_h2 = re.search(r"^##\s+", rest, re.M)
    section_body = rest[: next_h2.start()] if next_h2 else rest

    data_rows = 0
    in_table = False
    seen_header = False
    for raw_line in section_body.splitlines():
        line = raw_line.strip()
        if not (line.startswith("|") and line.endswith("|") and line.count("|") >= 3):
            in_table = False
            seen_header = False
            continue
        if TABLE_SEP_RE.match(line):
            continue
        if not in_table:
            in_table = True
            seen_header = True
            continue
        if not seen_header:
            continue

        cells = [c.strip() for c in line.strip("|").split("|")]
        meaningful = [
            c
            for c in cells
            if c and c not in ("-", "—", "--", "N/A", "无", "[待补]") and not PLACEHOLDER_RE.fullmatch(c)
        ]
        non_rank = [c for c in meaningful if not re.fullmatch(r"#?\d+", c)]
        if len(meaningful) >= 2 and len(non_rank) >= 1:
            data_rows += 1
    return data_rows


def is_drama_topic_block(blk: str) -> bool:
    m_pipe = re.search(r"^-\s*\*{0,2}推荐写作管线\*{0,2}[：:]\s*(.+)$", blk, re.M)
    pipe_val = m_pipe.group(1).lower() if m_pipe else ""
    novel_pipes = (
        "webnovel-short-studio",
        "webnovel-long-studio",
        "story-world-architect",
        "story-outline-architect",
        "story-prose-writer",
    )
    if "ai-drama-script-studio" in pipe_val and not any(np in pipe_val for np in novel_pipes):
        return True
    m_tpl = re.search(r"^-\s*\*{0,2}建议体量模板\*{0,2}[：:]\s*(.+)$", blk, re.M)
    tpl_val = m_tpl.group(1) if m_tpl else ""
    if not any(np in pipe_val for np in novel_pipes) and re.search(r"\b(?:ai-drama|comic-drama|shadiao)\b", tpl_val, re.I):
        return True
    return False


def validate_session(scan_dir: Path, small_platform: bool = False) -> tuple[list[CheckIssue], dict[str, Any]]:
    issues: list[CheckIssue] = []
    report_path = scan_dir / "扫榜报告.md"
    brief_path = scan_dir / "选题简报.md"

    min_samples = 10 if small_platform else 15
    report_quality = ""
    sample_count: int | None = None
    actual_sample_rows: int | None = None

    if not report_path.is_file():
        issues.append(CheckIssue("error", "扫榜报告.md", "missing_report", "缺少 扫榜报告.md。"))
    else:
        r_text = report_path.read_text(encoding="utf-8-sig", errors="replace")
        m_ph = PLACEHOLDER_RE.search(r_text)
        if m_ph:
            issues.append(
                CheckIssue("error", "扫榜报告.md", "unfilled_placeholder", f"仍包含未填写的模板占位符：{m_ph.group(0)}。")
            )
        if not DATE_RE.search(r_text):
            issues.append(CheckIssue("error", "扫榜报告.md", "missing_date", "缺少 YYYY-MM-DD 格式的「扫榜日期」。"))
        if not SOURCE_RE.search(r_text):
            issues.append(CheckIssue("error", "扫榜报告.md", "missing_source", "缺少「数据来源」字段。"))
        if not RESCAN_RE.search(r_text):
            issues.append(CheckIssue("warning", "扫榜报告.md", "missing_rescan_date", "建议填写「建议复扫时间」以防止过时风口误导。"))

        m_cnt = SAMPLE_COUNT_RE.search(r_text)
        if not m_cnt:
            issues.append(CheckIssue("error", "扫榜报告.md", "missing_sample_count", "缺少数字格式的「有效样本数」。"))
        else:
            sample_count = int(m_cnt.group(1))

        actual_sample_rows = count_sample_table_rows(r_text)

        report_quality = extract_quality(r_text)
        if not report_quality:
            issues.append(CheckIssue("error", "扫榜报告.md", "missing_quality_tag", "缺少「数据质量」（OK / 数据稀疏 / 内置参考降级）。"))
        elif sample_count is not None:
            if sample_count == 0 and "内置参考降级" not in report_quality:
                issues.append(
                    CheckIssue(
                        "error",
                        "扫榜报告.md",
                        "zero_samples_wrong_quality",
                        "有效样本数为 0 时，数据质量必须标注为「内置参考降级」。",
                    )
                )
            elif 0 < sample_count < min_samples and "数据稀疏" not in report_quality and "内置参考降级" not in report_quality:
                issues.append(
                    CheckIssue(
                        "error",
                        "扫榜报告.md",
                        "sparse_sample_unmarked",
                        f"有效样本数 {sample_count} < {min_samples}，按质量门必须标注「数据稀疏」。",
                    )
                )

        if sample_count is not None and sample_count > 0:
            if actual_sample_rows is None or actual_sample_rows == 0:
                issues.append(
                    CheckIssue(
                        "error",
                        "扫榜报告.md",
                        "sample_table_mismatch",
                        f"宣称有效样本数为 {sample_count}，但「清洗后公开样本明细」表中未检测到任何有效数据行（实际 0 行）。",
                    )
                )
            else:
                diff_ratio = abs(actual_sample_rows - sample_count) / sample_count
                if diff_ratio > 0.30:
                    issues.append(
                        CheckIssue(
                            "error",
                            "扫榜报告.md",
                            "sample_table_mismatch",
                            f"宣称有效样本数（{sample_count}）与样本明细表实际有效行数（{actual_sample_rows}）偏差超过 30%，请核实并同步数据。",
                        )
                    )
                elif (
                    actual_sample_rows < min_samples
                    and "数据稀疏" not in report_quality
                    and "内置参考降级" not in report_quality
                ):
                    issues.append(
                        CheckIssue(
                            "error",
                            "扫榜报告.md",
                            "sample_table_mismatch",
                            f"样本明细表实际有效行数仅 {actual_sample_rows} < {min_samples}，不能标注「{report_quality}」，必须标注「数据稀疏」。",
                        )
                    )

    topic_count = 0
    high_feasibility_count = 0
    if not brief_path.is_file():
        issues.append(CheckIssue("error", "选题简报.md", "missing_brief", "缺少 选题简报.md。"))
    else:
        b_text = brief_path.read_text(encoding="utf-8-sig", errors="replace")
        m_ph_b = PLACEHOLDER_RE.search(b_text)
        if m_ph_b:
            issues.append(
                CheckIssue("error", "选题简报.md", "unfilled_placeholder", f"仍包含未填写的模板占位符：{m_ph_b.group(0)}。")
            )

        brief_quality = extract_quality(b_text)
        effective_quality = brief_quality or report_quality
        actual_under_min = actual_sample_rows is not None and actual_sample_rows < min_samples
        is_degraded = (
            ("数据稀疏" in effective_quality)
            or ("内置参考降级" in effective_quality)
            or (sample_count is not None and sample_count < min_samples)
            or actual_under_min
        )

        topic_blocks = re.split(r"(?=^###\s+\*{0,2}选题)", b_text, flags=re.M)
        topic_sections = [blk for blk in topic_blocks if re.match(r"^###\s+\*{0,2}选题", blk)]
        topic_count = len(topic_sections)
        if topic_count == 0:
            issues.append(CheckIssue("error", "选题简报.md", "no_topics", "未检测到任何「### 选题 N：...」条目。"))

        for idx, blk in enumerate(topic_sections, start=1):
            missing_keys = [k for k in COMMON_HANDOFF_KEYS if not has_field(blk, k)]
            if is_drama_topic_block(blk):
                if not has_field(blk, "目标制作后端"):
                    missing_keys.append("目标制作后端")
                if not has_field_pattern(blk, r"[^：\n]*(?:40[×xX]|红果[^：\n]*旁白|旁白控制|旁白预案)[^：\n]*"):
                    missing_keys.append("红果 40× 与旁白控制预案")
                if not has_field_pattern(blk, r"正式备选(?:剧名|书名)方向[^：\n]*"):
                    missing_keys.append("正式备选剧名方向")
            else:
                for k in NOVEL_ONLY_KEYS:
                    if not has_field(blk, k):
                        missing_keys.append(k)
                if not has_field_pattern(blk, r"正式备选书名方向[^：\n]*"):
                    missing_keys.append("正式备选书名方向")

            if missing_keys:
                issues.append(
                    CheckIssue(
                        "error",
                        "选题简报.md",
                        "missing_handoff_fields",
                        f"选题 {idx} 缺少下游交接必填字段：{'、'.join(missing_keys)}。",
                    )
                )

            m_feas = FEASIBILITY_RE.search(blk)
            if m_feas:
                rating = m_feas.group(1)
                if rating == "高":
                    high_feasibility_count += 1
                    if is_degraded:
                        if "数据稀疏" in effective_quality or "内置参考降级" in effective_quality:
                            degraded_reason = effective_quality
                        elif actual_under_min:
                            degraded_reason = f"样本表实际仅 {actual_sample_rows} 行 < {min_samples}"
                        else:
                            degraded_reason = f"有效样本仅 {sample_count} < {min_samples}（样本不足）"
                        issues.append(
                            CheckIssue(
                                "error",
                                "选题简报.md",
                                "degraded_high_feasibility",
                                f"选题 {idx} 标注了「可行性：高」，但当前为「{degraded_reason}」，按防幻觉规则可行性最高只能给「中」。",
                            )
                        )

    summary = {
        "scan_dir": str(scan_dir),
        "sample_count": sample_count,
        "actual_sample_rows": actual_sample_rows,
        "min_samples_threshold": min_samples,
        "data_quality": report_quality,
        "topics": topic_count,
        "high_feasibility_topics": high_feasibility_count,
        "errors": sum(1 for i in issues if i.level == "error"),
        "warnings": sum(1 for i in issues if i.level == "warning"),
    }
    return issues, summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="校验网文与 AI 短剧扫榜目录中的 扫榜报告.md 与 选题简报.md 是否通过质量门与下游交接契约。"
    )
    parser.add_argument("--dir", required=True, type=Path, help="本次扫榜输出目录")
    parser.add_argument(
        "--small-platform",
        action="store_true",
        help="小平台或细分短篇榜模式（有效样本门槛由 15 放宽至 10）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = parser.parse_args()

    scan_dir = args.dir.expanduser().resolve()
    if not scan_dir.is_dir():
        print(f"ERROR: Scan directory not found: {scan_dir}", file=sys.stderr)
        return 2

    issues, summary = validate_session(scan_dir, small_platform=args.small_platform)
    if args.json:
        print(json.dumps({"summary": summary, "issues": [asdict(i) for i in issues]}, ensure_ascii=False, indent=2))
    else:
        print(f"dir={summary['scan_dir']}")
        print(
            f"samples={summary['sample_count']} table_rows={summary['actual_sample_rows']} "
            f"quality={summary['data_quality']} topics={summary['topics']} "
            f"errors={summary['errors']} warnings={summary['warnings']}"
        )
        for iss in issues:
            print(f"  [{iss.level.upper()}] {iss.file} ({iss.code}): {iss.message}")
    return 1 if summary["errors"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())

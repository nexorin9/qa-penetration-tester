"""QA 渗透测试器 - CLI 入口

读取医院 QA 质控规则集，生成能通过规则检查但存在实质缺陷的对抗性模拟病历，
检测质控规则盲点，输出弱点报告和改进建议。
"""

import os
import sys
from pathlib import Path
from datetime import datetime

import click
import yaml
from loguru import logger

from src.rules.json_loader import load_json_rules
from src.rules.excel_loader import load_excel_rules
from src.generator.patient_generator import PatientGenerator
from src.generator.adversarial_generator import AdversarialGenerator
from src.engine.evaluator import QAEngine
from src.engine.weakness_detector import WeaknessDetector
from src.reports.html_reporter import HTMLReporter
from src.reports.json_reporter import JSONReporter
from src.llm.factory import create_llm_provider, load_config_from_yaml


# 移除默认 logger 配置，CLI 会根据 --verbose 配置
logger.remove()


def setup_logging(verbose: bool = False) -> None:
    """配置日志输出

    Args:
        verbose: 是否输出详细日志
    """
    log_level = "DEBUG" if verbose else "INFO"
    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )

    logger.add(
        sys.stderr,
        level=log_level,
        format=log_format,
        colorize=True
    )

    # 同时写入日志文件
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)
    logger.add(
        log_dir / "qa-penetration.log",
        level="DEBUG",
        format=log_format,
        rotation="10 MB",
        retention="7 days",
        encoding="utf-8",
        colorize=False
    )


def load_config(config_path: str = "config.yaml") -> dict:
    """加载配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典
    """
    if not Path(config_path).exists():
        logger.warning(f"配置文件不存在: {config_path}，使用默认配置")
        return {}

    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_rules(rules_path: str, file_format: str = None) -> list:
    """加载 QA 规则

    Args:
        rules_path: 规则文件路径
        file_format: 文件格式 (json/excel)，如果为 None 则根据扩展名自动判断

    Returns:
        QARule 对象列表
    """
    path = Path(rules_path)

    if not path.exists():
        raise FileNotFoundError(f"规则文件不存在: {rules_path}")

    # 自动判断格式
    if file_format is None:
        suffix = path.suffix.lower()
        if suffix == ".json":
            file_format = "json"
        elif suffix in [".xlsx", ".xls"]:
            file_format = "excel"
        else:
            raise ValueError(f"无法识别的文件格式: {suffix}，请使用 --format 指定")

    if file_format == "json":
        logger.info(f"加载 JSON 规则文件: {rules_path}")
        return load_json_rules(rules_path)
    elif file_format == "excel":
        logger.info(f"加载 Excel 规则文件: {rules_path}")
        return load_excel_rules(rules_path)
    else:
        raise ValueError(f"不支持的文件格式: {file_format}")


def setup_llm_provider(config: dict, model: str = None, provider: str = None):
    """设置 LLM 提供商

    Args:
        config: 配置字典
        model: 指定模型名称
        provider: 指定提供商名称

    Returns:
        LLM 提供商实例，如果没有配置则返回 None
    """
    try:
        llm_config = config.get("llm", {})
        effective_provider = provider or llm_config.get("provider", "openai")

        logger.info(f"初始化 LLM 提供商: {effective_provider}")
        provider_instance = create_llm_provider(
            config_or_path=config,
            provider=effective_provider,
            model=model
        )
        logger.info(f"LLM 提供商初始化成功")
        return provider_instance
    except Exception as e:
        logger.warning(f"LLM 提供商初始化失败: {e}")
        logger.warning("将使用备用规则引擎生成对抗样本（无需 API 密钥）")
        return None


@click.command()
@click.option(
    "--rules",
    "-r",
    required=True,
    type=click.Path(exists=True),
    help="QA 规则文件路径 (JSON 或 Excel 格式)"
)
@click.option(
    "--format",
    "-f",
    "file_format",
    type=click.Choice(["json", "excel"], case_sensitive=False),
    default=None,
    help="规则文件格式 (json/excel)，如果为 None 则根据扩展名自动判断"
)
@click.option(
    "--output",
    "-o",
    "output_dir",
    type=click.Path(),
    default="./output",
    help="输出目录路径 (默认: ./output)"
)
@click.option(
    "--model",
    "-m",
    "model",
    type=str,
    default=None,
    help="LLM 模型名称 (如 gpt-4o、claude-sonnet-4-20250514)"
)
@click.option(
    "--count",
    "-c",
    "count",
    type=int,
    default=10,
    help="生成对抗性样本数量 (默认: 10)"
)
@click.option(
    "--report",
    "-R",
    "report_format",
    type=click.Choice(["html", "json", "all"], case_sensitive=False),
    default="all",
    help="报告格式: html/json/all (默认: all)"
)
@click.option(
    "--config",
    "-C",
    "config_path",
    type=click.Path(exists=True),
    default="config.yaml",
    help="配置文件路径 (默认: config.yaml)"
)
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="输出详细日志"
)
def main(
    rules: str,
    file_format: str,
    output_dir: str,
    model: str,
    count: int,
    report_format: str,
    config_path: str,
    verbose: bool
):
    """QA 渗透测试器

    读取医院 QA 质控规则集，生成能通过规则检查但存在实质缺陷的对抗性模拟病历，
    检测质控规则盲点，输出弱点报告和改进建议。
    """
    # 设置日志
    setup_logging(verbose)

    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("QA 渗透测试器启动")
    logger.info(f"规则文件: {rules}")
    logger.info(f"样本数量: {count}")
    logger.info(f"报告格式: {report_format}")
    logger.info("=" * 60)

    try:
        # 1. 加载配置
        logger.info("[1/6] 加载配置文件...")
        config = load_config(config_path)

        # 2. 加载规则
        logger.info("[2/6] 加载 QA 规则...")
        qa_rules = load_rules(rules, file_format)
        logger.info(f"成功加载 {len(qa_rules)} 条 QA 规则")

        if not qa_rules:
            logger.error("没有找到有效的 QA 规则")
            sys.exit(1)

        # 3. 设置 LLM 提供商
        logger.info("[3/6] 初始化 LLM 提供商...")
        llm_provider = setup_llm_provider(config, model)
        if llm_provider is None:
            logger.info("使用备用规则引擎（无需 API 密钥）")

        # 4. 生成对抗性样本
        logger.info(f"[4/6] 生成 {count} 条对抗性样本...")
        patient_gen = PatientGenerator()
        adversarial_gen = AdversarialGenerator(
            llm_provider=llm_provider,
            patient_generator=patient_gen,
            config=config.get("generation", {})
        )

        adversarial_records = []
        for i in range(count):
            # 轮换使用不同规则作为目标
            target_rule = qa_rules[i % len(qa_rules)]

            record = adversarial_gen.generate_adversarial_patient(
                target_rule=target_rule
            )
            adversarial_records.append(record)

            if (i + 1) % 5 == 0 or (i + 1) == count:
                logger.info(f"已生成 {i + 1}/{count} 条对抗性样本")

        logger.info(f"对抗性样本生成完成，共 {len(adversarial_records)} 条")

        # 5. 评估样本
        logger.info("[5/6] 评估对抗性样本...")
        engine = QAEngine(rules=qa_rules)
        evaluation_results = engine.evaluate_batch_detailed(adversarial_records)

        passed_count = sum(1 for r in evaluation_results if r.overall_passed)
        logger.info(
            f"评估完成: {len(evaluation_results)} 条样本，"
            f"{passed_count} 条通过所有规则"
        )

        # 6. 检测弱点
        logger.info("[6/6] 检测规则弱点...")
        detector = WeaknessDetector(rules=qa_rules)
        weaknesses = detector.detect_weaknesses(adversarial_records, evaluation_results)

        logger.info(f"弱点检测完成，发现 {len(weaknesses)} 个规则弱点")

        # 生成弱点汇总
        summary = detector.get_weakness_summary(weaknesses)
        logger.info(f"  - 高风险规则 (≥7分): {len(summary.get('high_risk_rules', []))} 条")
        logger.info(f"  - 平均严重度: {summary.get('avg_severity', 0):.1f}")
        logger.info(f"  - 弱点类型数: {summary.get('weakness_types_count', 0)}")

        # 7. 生成报告
        logger.info("生成报告...")

        # 确保输出目录存在
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # 生成元数据
        metadata = {
            "rules_file": rules,
            "rules_count": len(qa_rules),
            "sample_count": count,
            "model": model or config.get("llm", {}).get("openai", {}).get("model", "N/A"),
            "provider": config.get("llm", {}).get("provider", "N/A"),
        }

        reports_generated = []

        if report_format in ["html", "all"]:
            html_reporter = HTMLReporter(output_dir=str(output_path))
            html_path = html_reporter.generate_report(
                weaknesses=weaknesses,
                adversarial_records=adversarial_records,
                stats=summary
            )
            reports_generated.append(html_path)
            logger.info(f"HTML 报告已生成: {html_path}")

        if report_format in ["json", "all"]:
            json_reporter = JSONReporter(output_dir=str(output_path))
            json_path = json_reporter.generate_json_report(
                weaknesses=weaknesses,
                adversarial_records=adversarial_records,
                evaluation_results=evaluation_results,
                metadata=metadata
            )
            reports_generated.append(json_path)
            logger.info(f"JSON 报告已生成: {json_path}")

        # 完成
        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info("=" * 60)
        logger.info("QA 渗透测试完成!")
        logger.info(f"总耗时: {elapsed:.2f} 秒")
        logger.info(f"生成报告: {len(reports_generated)} 个")
        for report_path in reports_generated:
            logger.info(f"  - {report_path}")
        logger.info("=" * 60)

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        sys.exit(1)
    except Exception as e:
        logger.exception(f"执行过程中发生错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

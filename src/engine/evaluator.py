"""QA 质控规则评估引擎"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from loguru import logger

from src.rules.models import QARule


@dataclass
class RuleEvaluationDetail:
    """单条规则评估详情"""
    rule_id: str
    rule_name: str
    passed: bool
    actual_value: Any = None  # 实际检测到的值
    expected_value: Any = None  # 期望值
    error_message: str = ""  # 失败时的错误信息


@dataclass
class EvaluationResult:
    """单条病历记录评估结果"""
    record_id: str  # 病历记录ID
    overall_passed: bool  # 是否通过所有规则
    rule_results: List[RuleEvaluationDetail] = field(default_factory=list)  # 每条规则的结果
    passed_count: int = 0  # 通过的规则数
    failed_count: int = 0  # 失败的规则数
    total_count: int = 0  # 总规则数

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "record_id": self.record_id,
            "overall_passed": self.overall_passed,
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "total_count": self.total_count,
            "rule_results": [
                {
                    "rule_id": r.rule_id,
                    "rule_name": r.rule_name,
                    "passed": r.passed,
                    "actual_value": r.actual_value,
                    "expected_value": r.expected_value,
                    "error_message": r.error_message,
                }
                for r in self.rule_results
            ]
        }


class QAEngine:
    """QA 质控规则评估引擎

    将患者病历记录对每条 QA 规则进行 evaluate()，
    返回规则ID -> 通过/失败的结果映射，支持批量评估。
    """

    def __init__(self, rules: Optional[List[QARule]] = None):
        """初始化评估引擎

        Args:
            rules: QA 规则列表，如果为 None 则需要在评估时传入
        """
        self.rules: List[QARule] = rules or []

    def set_rules(self, rules: List[QARule]) -> None:
        """设置评估规则

        Args:
            rules: QA 规则列表
        """
        self.rules = rules
        logger.debug(f"已加载 {len(self.rules)} 条评估规则")

    def _evaluate_single_rule(
        self,
        record: Dict[str, Any],
        rule: QARule
    ) -> RuleEvaluationDetail:
        """评估单条规则

        Args:
            record: 病历记录字典
            rule: QA 规则

        Returns:
            规则评估详情
        """
        try:
            passed = rule.evaluate(record)
            actual_value = None

            # 获取实际值用于诊断
            if rule.predicate:
                actual_value = record.get(rule.predicate.field)

            detail = RuleEvaluationDetail(
                rule_id=rule.id,
                rule_name=rule.name,
                passed=passed,
                actual_value=actual_value,
                expected_value=rule.predicate.value if rule.predicate else None,
                error_message="" if passed else f"规则 '{rule.name}' 未通过"
            )
            return detail

        except Exception as e:
            logger.warning(f"评估规则 {rule.id} 时发生异常: {e}")
            return RuleEvaluationDetail(
                rule_id=rule.id,
                rule_name=rule.name,
                passed=False,
                error_message=f"评估异常: {str(e)}"
            )

    def evaluate_record(
        self,
        record: Dict[str, Any],
        rules: Optional[List[QARule]] = None
    ) -> Dict[str, bool]:
        """评估单条病历记录

        Args:
            record: 病历记录字典
            rules: QA 规则列表，如果为 None 则使用引擎内置规则

        Returns:
            规则ID -> 通过/失败 的结果映射
        """
        target_rules = rules if rules is not None else self.rules

        if not target_rules:
            logger.warning("没有可用的评估规则")
            return {}

        record_id = record.get("id", record.get("record_id", "unknown"))
        logger.debug(f"开始评估病历记录: {record_id}")

        result_map: Dict[str, bool] = {}
        for rule in target_rules:
            detail = self._evaluate_single_rule(record, rule)
            result_map[rule.id] = detail.passed

        passed_count = sum(1 for v in result_map.values() if v)
        logger.debug(
            f"病历 {record_id} 评估完成: "
            f"{passed_count}/{len(result_map)} 条规则通过"
        )

        return result_map

    def evaluate_record_detailed(
        self,
        record: Dict[str, Any],
        rules: Optional[List[QARule]] = None
    ) -> EvaluationResult:
        """评估单条病历记录（详细信息）

        Args:
            record: 病历记录字典
            rules: QA 规则列表，如果为 None 则使用引擎内置规则

        Returns:
            包含详细信息的评估结果
        """
        target_rules = rules if rules is not None else self.rules

        record_id = record.get("id", record.get("record_id", "unknown"))

        if not target_rules:
            logger.warning("没有可用的评估规则")
            return EvaluationResult(
                record_id=record_id,
                overall_passed=True,
                rule_results=[],
                passed_count=0,
                failed_count=0,
                total_count=0
            )

        rule_results: List[RuleEvaluationDetail] = []
        for rule in target_rules:
            detail = self._evaluate_single_rule(record, rule)
            rule_results.append(detail)

        passed_count = sum(1 for r in rule_results if r.passed)
        failed_count = len(rule_results) - passed_count
        overall_passed = failed_count == 0

        return EvaluationResult(
            record_id=record_id,
            overall_passed=overall_passed,
            rule_results=rule_results,
            passed_count=passed_count,
            failed_count=failed_count,
            total_count=len(rule_results)
        )

    def evaluate_batch(
        self,
        records: List[Dict[str, Any]],
        rules: Optional[List[QARule]] = None
    ) -> List[Dict[str, bool]]:
        """批量评估病历记录

        Args:
            records: 病历记录列表
            rules: QA 规则列表，如果为 None 则使用引擎内置规则

        Returns:
            每条记录的规则评估结果列表
        """
        target_rules = rules if rules is not None else self.rules

        if not target_rules:
            logger.warning("没有可用的评估规则")
            return [{} for _ in records]

        if not records:
            return []

        logger.info(f"开始批量评估 {len(records)} 条病历记录，规则数: {len(target_rules)}")

        results: List[Dict[str, bool]] = []
        for idx, record in enumerate(records):
            record_id = record.get("id", record.get("record_id", f"record_{idx}"))
            logger.debug(f"评估进度: {idx + 1}/{len(records)} - {record_id}")
            result_map = self.evaluate_record(record, target_rules)
            results.append(result_map)

        total_passed = sum(
            sum(1 for v in r.values() if v)
            for r in results
        )
        total_rules = len(results) * len(target_rules)
        logger.info(
            f"批量评估完成: {len(records)} 条记录, "
            f"总规则执行 {total_rules} 次, "
            f"通过率 {total_passed}/{total_rules} ({100*total_passed/max(1,total_rules):.1f}%)"
        )

        return results

    def evaluate_batch_detailed(
        self,
        records: List[Dict[str, Any]],
        rules: Optional[List[QARule]] = None
    ) -> List[EvaluationResult]:
        """批量评估病历记录（详细信息）

        Args:
            records: 病历记录列表
            rules: QA 规则列表，如果为 None 则使用引擎内置规则

        Returns:
            每条记录的详细评估结果列表
        """
        target_rules = rules if rules is not None else self.rules

        if not target_rules:
            logger.warning("没有可用的评估规则")
            return [
                EvaluationResult(
                    record_id=r.get("id", r.get("record_id", f"record_{i}")),
                    overall_passed=True,
                    rule_results=[],
                    passed_count=0,
                    failed_count=0,
                    total_count=0
                )
                for i, r in enumerate(records)
            ]

        if not records:
            return []

        logger.info(f"开始批量详细评估 {len(records)} 条病历记录")

        results: List[EvaluationResult] = []
        for idx, record in enumerate(records):
            result = self.evaluate_record_detailed(record, target_rules)
            results.append(result)

        return results

    def get_failed_rules_summary(
        self,
        evaluation_results: List[EvaluationResult]
    ) -> Dict[str, int]:
        """获取失败规则的汇总统计

        Args:
            evaluation_results: 详细评估结果列表

        Returns:
            规则ID -> 失败次数 的映射
        """
        failed_summary: Dict[str, int] = {}

        for result in evaluation_results:
            for rule_result in result.rule_results:
                if not rule_result.passed:
                    failed_summary[rule_result.rule_id] = (
                        failed_summary.get(rule_result.rule_id, 0) + 1
                    )

        return failed_summary

    def get_pass_rate_by_rule(
        self,
        evaluation_results: List[EvaluationResult]
    ) -> Dict[str, float]:
        """计算每条规则的通过率

        Args:
            evaluation_results: 详细评估结果列表

        Returns:
            规则ID -> 通过率 的映射
        """
        total_counts: Dict[str, int] = {}
        passed_counts: Dict[str, int] = {}

        for result in evaluation_results:
            for rule_result in result.rule_results:
                rule_id = rule_result.rule_id
                total_counts[rule_id] = total_counts.get(rule_id, 0) + 1
                if rule_result.passed:
                    passed_counts[rule_id] = passed_counts.get(rule_id, 0) + 1

        pass_rates: Dict[str, float] = {}
        for rule_id, total in total_counts.items():
            passed = passed_counts.get(rule_id, 0)
            pass_rates[rule_id] = passed / total if total > 0 else 0.0

        return pass_rates

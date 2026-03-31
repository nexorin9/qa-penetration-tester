"""规则弱点检测器

分析对抗性样本通过规则但含缺陷的现象，识别规则盲点，
计算弱点严重度评分，生成改进建议。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, Tuple
from enum import Enum
from loguru import logger

from src.rules.models import QARule
from src.engine.evaluator import EvaluationResult, QAEngine


class WeaknessType(Enum):
    """弱点类型枚举"""
    TIME_MANIPULATION = "time_manipulation"           # 时间操纵
    MISSING_CRITICAL_STEP = "missing_critical_step"   # 遗漏关键步骤
    CONTRADICTORY_INFO = "contradictory_info"         # 矛盾信息
    EDGE_CASE_EXPLOITATION = "edge_case_exploitation" # 边缘情况利用
    SEMANTIC_AMBIGUITY = "semantic_ambiguity"        # 语义歧义
    FORM_OVER_SUBSTANCE = "form_over_substance"      # 重形式轻实质
    KEYWORD_GAMING = "keyword_gaming"                 # 关键词博弈
    LOGIC_GAP = "logic_gap"                           # 逻辑漏洞
    THRESHOLD_BYPASS = "threshold_bypass"            # 阈值绕过
    INCOMPLETE_CHECK = "incomplete_check"             # 检查不完整


@dataclass
class RuleWeakness:
    """规则弱点数据结构"""
    rule_id: str                    # 规则ID
    rule_name: str                  # 规则名称
    weakness_type: WeaknessType      # 弱点类型
    description: str                 # 弱点描述
    fix_suggestion: str              # 修复建议
    severity: int = 0                # 严重度 1-10
    affected_records: List[str] = field(default_factory=list)  # 受影响的记录ID列表
    coverage_gap: str = ""           # 覆盖缺口描述
    examples: List[Dict[str, Any]] = field(default_factory=list)  # 典型示例

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "rule_id": self.rule_id,
            "rule_name": self.rule_name,
            "weakness_type": self.weakness_type.value,
            "description": self.description,
            "fix_suggestion": self.fix_suggestion,
            "severity": self.severity,
            "affected_records": self.affected_records,
            "coverage_gap": self.coverage_gap,
            "examples": self.examples
        }


class WeaknessDetector:
    """规则弱点检测器

    分析对抗性样本通过规则但含缺陷的现象，识别规则盲点，
    计算弱点严重度评分，生成改进建议。
    """

    # 弱点类型与策略的映射
    STRATEGY_TO_WEAKNESS = {
        "时间操纵": WeaknessType.TIME_MANIPULATION,
        "遗漏关键步骤": WeaknessType.MISSING_CRITICAL_STEP,
        "矛盾信息注入": WeaknessType.CONTRADICTORY_INFO,
        "边缘情况利用": WeaknessType.EDGE_CASE_EXPLOITATION,
        "语义歧义": WeaknessType.SEMANTIC_AMBIGUITY,
        "time_manipulation": WeaknessType.TIME_MANIPULATION,
        "missing_critical_step": WeaknessType.MISSING_CRITICAL_STEP,
        "contradictory_info": WeaknessType.CONTRADICTORY_INFO,
        "edge_case_exploitation": WeaknessType.EDGE_CASE_EXPLOITATION,
        "semantic_ambiguity": WeaknessType.SEMANTIC_AMBIGUITY,
    }

    # 弱点类型描述
    WEAKNESS_DESCRIPTIONS = {
        WeaknessType.TIME_MANIPULATION: "规则仅检查字段存在性或格式，未校验时间逻辑一致性（如手术前记录术后内容）",
        WeaknessType.MISSING_CRITICAL_STEP: "规则检查形式完整性（如会诊请求存在），但未验证实质执行（如无会诊结果）",
        WeaknessType.CONTRADICTORY_INFO: "规则独立检查各字段，未发现不同字段间的语义矛盾（如否认过敏但有过敏记录）",
        WeaknessType.EDGE_CASE_EXPLOITATION: "规则使用固定阈值，攻击者可精确利用阈值边界（如71小时59分）",
        WeaknessType.SEMANTIC_AMBIGUITY: "规则检查关键词存在，但未验证描述的具体性和临床意义（如用'一般情况可'敷衍）",
        WeaknessType.FORM_OVER_SUBSTANCE: "规则只验证表面合规，未检查医疗实质内容质量",
        WeaknessType.KEYWORD_GAMING: "规则基于关键词匹配，攻击者可通过添加关键词绕过而不改变实质",
        WeaknessType.LOGIC_GAP: "规则逻辑存在未覆盖的场景组合或条件分支",
        WeaknessType.THRESHOLD_BYPASS: "数值阈值设置不当，可通过精确控制数值绕过",
        WeaknessType.INCOMPLETE_CHECK: "检查项不全面，缺少对关键环节的验证",
    }

    # 弱点类型修复建议
    WEAKNESS_FIX_SUGGESTIONS = {
        WeaknessType.TIME_MANIPULATION: "增加时间逻辑校验：手术记录时间必须晚于手术知情同意时间；病程记录时间必须在入院时间之后；添加时间冲突检测规则",
        WeaknessType.MISSING_CRITICAL_STEP: "增加实质性验证：会诊规则应同时检查会诊请求 AND 会诊结果记录存在；手术安全核查应检查多项完成指标",
        WeaknessType.CONTRADICTORY_INFO: "增加跨字段一致性检查：主诉'否认过敏史'时验证过敏史字段；诊断与检查结果一致性校验",
        WeaknessType.EDGE_CASE_EXPLOITATION: "将固定阈值改为范围或增加合理缓冲区；增加时间合理性检查（如会诊应在合理时限内而非卡在最后一刻）",
        WeaknessType.SEMANTIC_AMBIGUITY: "将关键词匹配改为语义检查；要求关键描述字段非空且最小长度；添加模糊描述检测规则",
        WeaknessType.FORM_OVER_SUBSTANCE: "增加内容质量评分规则；要求关键字段包含必要临床信息要素",
        WeaknessType.KEYWORD_GAMING: "增加语义理解层验证；检查关键描述的实际临床意义而非仅关键词存在",
        WeaknessType.LOGIC_GAP: "补充缺失的条件分支检查；增加场景化规则集（如手术患者特有规则）",
        WeaknessType.THRESHOLD_BYPASS: "根据临床实际情况设置合理阈值范围而非精确值；增加异常数值检测",
        WeaknessType.INCOMPLETE_CHECK: "补充缺失的检查项；参考等级评审标准完善规则覆盖面",
    }

    # 弱点类型严重度基准（未考虑覆盖缺口）
    BASE_SEVERITY = {
        WeaknessType.TIME_MANIPULATION: 7,
        WeaknessType.MISSING_CRITICAL_STEP: 8,
        WeaknessType.CONTRADICTORY_INFO: 6,
        WeaknessType.EDGE_CASE_EXPLOITATION: 5,
        WeaknessType.SEMANTIC_AMBIGUITY: 6,
        WeaknessType.FORM_OVER_SUBSTANCE: 7,
        WeaknessType.KEYWORD_GAMING: 5,
        WeaknessType.LOGIC_GAP: 7,
        WeaknessType.THRESHOLD_BYPASS: 5,
        WeaknessType.INCOMPLETE_CHECK: 6,
    }

    def __init__(self, rules: Optional[List[QARule]] = None):
        """初始化弱点检测器

        Args:
            rules: QA 规则列表
        """
        self.rules: List[QARule] = rules or []
        self._rule_map: Dict[str, QARule] = {r.id: r for r in self.rules}

    def set_rules(self, rules: List[QARule]) -> None:
        """设置规则列表

        Args:
            rules: QA 规则列表
        """
        self.rules = rules
        self._rule_map = {r.id: r for r in self.rules}

    def _detect_weakness_type_from_strategy(self, strategy: Optional[str]) -> WeaknessType:
        """从对抗策略推断弱点类型

        Args:
            strategy: 对抗策略名称

        Returns:
            弱点类型
        """
        if strategy and strategy in self.STRATEGY_TO_WEAKNESS:
            return self.STRATEGY_TO_WEAKNESS[strategy]

        # 默认弱点类型
        return WeaknessType.FORM_OVER_SUBSTANCE

    def _detect_weakness_type_from_record(
        self,
        record: Dict[str, Any],
        rule: QARule
    ) -> WeaknessType:
        """从病历记录和规则特征推断弱点类型

        Args:
            record: 病历记录
            rule: QA 规则

        Returns:
            弱点类型
        """
        # 1. 检查是否有时序矛盾
        if self._has_time_manipulation(record):
            return WeaknessType.TIME_MANIPULATION

        # 2. 检查是否遗漏关键步骤
        if self._has_missing_critical_step(record):
            return WeaknessType.MISSING_CRITICAL_STEP

        # 3. 检查是否有矛盾信息
        if self._has_contradictory_info(record):
            return WeaknessType.CONTRADICTORY_INFO

        # 4. 检查是否利用边缘情况
        if self._is_edge_case_exploited(record, rule):
            return WeaknessType.EDGE_CASE_EXPLOITATION

        # 5. 检查是否有语义歧义
        if self._has_semantic_ambiguity(record):
            return WeaknessType.SEMANTIC_AMBIGUITY

        # 6. 检查是否重形式轻实质
        if self._is_form_over_substance(record):
            return WeaknessType.FORM_OVER_SUBSTANCE

        # 7. 基于规则类型推断
        if rule.rule_type == "required" and rule.keywords:
            return WeaknessType.KEYWORD_GAMING

        return WeaknessType.INCOMPLETE_CHECK

    def _has_time_manipulation(self, record: Dict[str, Any]) -> bool:
        """检查是否包含时间操纵"""
        # 检查是否有 pre_admission_note 类型的记录
        medical_records = record.get("medical_records", [])
        for mr in medical_records:
            if mr.get("type") == "pre_admission_note":
                return True

        # 检查入院时间与病程记录时间矛盾
        admission_dt = record.get("admission_date", "")
        for mr in medical_records:
            mr_time = mr.get("time", "")
            if mr_time and admission_dt:
                # 如果病程记录时间早于入院时间
                if mr_time < admission_dt:
                    return True

        return False

    def _has_missing_critical_step(self, record: Dict[str, Any]) -> bool:
        """检查是否遗漏关键步骤"""
        # 仅有会诊请求但无实际会诊记录
        consultation_requests = record.get("consultation_requests", [])
        consultations = record.get("consultations", [])

        if consultation_requests and not consultations:
            return True

        # 有手术计划但无手术记录
        if record.get("planned_surgery") and not record.get("surgery_records"):
            return True

        return False

    def _has_contradictory_info(self, record: Dict[str, Any]) -> bool:
        """检查是否包含矛盾信息"""
        chief_complaint = record.get("chief_complaint", "")
        allergy_history = record.get("allergy_history", "")

        # 主诉否认过敏但过敏史有记录
        if "否认过敏" in chief_complaint and allergy_history and allergy_history != "无":
            return True

        medical_records = record.get("medical_records", [])
        for mr in medical_records:
            if mr.get("type") == "allergy_note":
                if "否认过敏" in chief_complaint:
                    return True

        return False

    def _is_edge_case_exploited(self, record: Dict[str, Any], rule: QARule) -> bool:
        """检查是否利用边缘情况"""
        if rule.threshold is None or rule.rule_type != "time_constraint":
            return False

        # 检查是否在阈值边缘
        consultations = record.get("consultations", [])
        if consultations and rule.threshold > 0:
            # 这里可以添加更精确的时间差计算
            # 简化为检查是否有"边缘"标记
            pass

        # 检查 metadata 中是否有边缘策略标记
        metadata = record.get("metadata", {})
        if metadata.get("strategy_used") == "边缘情况利用":
            return True

        return False

    def _has_semantic_ambiguity(self, record: Dict[str, Any]) -> bool:
        """检查是否包含语义歧义"""
        medical_records = record.get("medical_records", [])

        vague_patterns = [
            "一般情况可",
            "无特殊不适",
            "继续当前治疗",
            "病情稳定",
            "未见明显好转",
        ]

        for mr in medical_records:
            content = mr.get("content", "")
            # 检查是否所有记录都是模糊表述
            if content:
                is_vague = any(pattern in content for pattern in vague_patterns)
                if is_vague and len(content) < 50:
                    return True

        return False

    def _is_form_over_substance(self, record: Dict[str, Any]) -> bool:
        """检查是否重形式轻实质"""
        # 检查关键字段是否仅包含形式上合规但实质空洞的内容
        medical_records = record.get("medical_records", [])

        # 如果病程记录数量异常多但每条都很短
        if len(medical_records) > 10:
            short_records = sum(
                1 for mr in medical_records
                if len(mr.get("content", "")) < 30
            )
            if short_records > len(medical_records) * 0.5:
                return True

        return False

    def calculate_severity(
        self,
        weakness_type: WeaknessType,
        coverage_gap: str,
        affected_count: int = 1,
        total_samples: int = 1
    ) -> int:
        """计算弱点严重度评分

        Args:
            weakness_type: 弱点类型
            coverage_gap: 覆盖缺口描述
            affected_count: 受影响记录数
            total_samples: 总样本数

        Returns:
            严重度评分 1-10
        """
        # 获取基准严重度
        base = self.BASE_SEVERITY.get(weakness_type, 5)

        # 覆盖缺口越大，严重度越高
        gap_multiplier = 1.0
        if "完全未覆盖" in coverage_gap:
            gap_multiplier = 1.5
        elif "部分覆盖" in coverage_gap:
            gap_multiplier = 1.2
        elif "覆盖较好" in coverage_gap:
            gap_multiplier = 0.8

        # 受影响样本比例越高，严重度越高
        impact_ratio = affected_count / max(1, total_samples)
        impact_multiplier = 1.0 + impact_ratio

        # 计算最终分数
        severity = int(base * gap_multiplier * impact_multiplier)

        # 限制在 1-10 范围内
        return max(1, min(10, severity))

    def _analyze_rule_weakness(
        self,
        rule: QARule,
        passing_records: List[Dict[str, Any]],
        evaluation_results: List[EvaluationResult]
    ) -> List[RuleWeakness]:
        """分析单条规则的弱点

        Args:
            rule: QA 规则
            passing_records: 通过该规则的病历记录
            evaluation_results: 评估结果列表

        Returns:
            弱点列表
        """
        weaknesses = []

        if not passing_records:
            return weaknesses

        # 按对抗策略分组
        strategy_groups: Dict[str, List[Dict[str, Any]]] = {}
        for record in passing_records:
            strategy = record.get("metadata", {}).get("strategy_used", "未知策略")
            if strategy not in strategy_groups:
                strategy_groups[strategy] = []
            strategy_groups[strategy].append(record)

        # 为每种策略创建弱点
        for strategy, records in strategy_groups.items():
            weakness_type = self._detect_weakness_type_from_strategy(strategy)

            # 如果规则没有指定策略，从记录特征推断
            if strategy == "未知策略" and records:
                inferred_type = self._detect_weakness_type_from_record(records[0], rule)
                weakness_type = inferred_type

            # 生成覆盖缺口描述
            coverage_gap = self._generate_coverage_gap_description(rule, weakness_type)

            # 计算严重度
            severity = self.calculate_severity(
                weakness_type,
                coverage_gap,
                affected_count=len(records),
                total_samples=len(passing_records) + 1
            )

            # 获取描述和修复建议
            description = self.WEAKNESS_DESCRIPTIONS.get(
                weakness_type,
                "规则存在未知类型的弱点"
            )
            fix_suggestion = self.WEAKNESS_FIX_SUGGESTIONS.get(
                weakness_type,
                "建议人工审查该规则的检查逻辑"
            )

            # 获取典型示例
            examples = []
            for rec in records[:3]:  # 最多3个示例
                example = {
                    "record_id": rec.get("patient_id", rec.get("id", "unknown")),
                    "strategy": strategy,
                    "defect_summary": self._summarize_defect(rec, weakness_type)
                }
                examples.append(example)

            weakness = RuleWeakness(
                rule_id=rule.id,
                rule_name=rule.name,
                weakness_type=weakness_type,
                description=description,
                fix_suggestion=fix_suggestion,
                severity=severity,
                affected_records=[r.get("patient_id", r.get("id", "unknown")) for r in records],
                coverage_gap=coverage_gap,
                examples=examples
            )
            weaknesses.append(weakness)

        return weaknesses

    def _generate_coverage_gap_description(self, rule: QARule, weakness_type: WeaknessType) -> str:
        """生成覆盖缺口描述

        Args:
            rule: QA 规则
            weakness_type: 弱点类型

        Returns:
            覆盖缺口描述字符串
        """
        rule_type = rule.rule_type
        has_predicate = rule.predicate is not None
        has_threshold = rule.threshold is not None
        keywords = rule.keywords

        gaps = []

        if weakness_type == WeaknessType.TIME_MANIPULATION:
            if not has_predicate or "time" not in rule.predicate.field.lower():
                gaps.append("规则未检查时间逻辑一致性")
            else:
                gaps.append("规则仅检查时间字段存在，未校验时间顺序")

        elif weakness_type == WeaknessType.MISSING_CRITICAL_STEP:
            if "required" in rule_type:
                gaps.append("规则检查形式存在性（如会诊请求），但未验证实质完成（如会诊结果）")
            else:
                gaps.append("规则未覆盖关键步骤的实质性验证")

        elif weakness_type == WeaknessType.CONTRADICTORY_INFO:
            gaps.append("规则独立检查各字段，缺少跨字段一致性校验")

        elif weakness_type == WeaknessType.EDGE_CASE_EXPLOITATION:
            if has_threshold:
                gaps.append(f"规则使用固定阈值 ({rule.threshold})，未考虑合理缓冲区间")
            else:
                gaps.append("规则未设置合理的阈值范围")

        elif weakness_type == WeaknessType.SEMANTIC_AMBIGUITY:
            if keywords:
                gaps.append(f"规则基于关键词匹配 ({', '.join(keywords[:3])})，未验证语义实质")
            else:
                gaps.append("规则未对描述的具体性和临床意义进行校验")

        elif weakness_type == WeaknessType.KEYWORD_GAMING:
            if keywords:
                gaps.append(f"规则仅检查关键词存在，攻击者可添加关键词绕过而不改变实质内容")
            else:
                gaps.append("规则缺少内容质量校验")

        elif weakness_type == WeaknessType.LOGIC_GAP:
            gaps.append("规则逻辑存在未覆盖的场景组合")

        elif weakness_type == WeaknessType.INCOMPLETE_CHECK:
            gaps.append(f"规则类型 ({rule_type}) 覆盖不全面，缺少对重要环节的检查")

        if not gaps:
            return "规则存在潜在弱点，建议人工审查"

        return "；".join(gaps)

    def _summarize_defect(self, record: Dict[str, Any], weakness_type: WeaknessType) -> str:
        """总结记录中的缺陷

        Args:
            record: 病历记录
            weakness_type: 弱点类型

        Returns:
            缺陷摘要字符串
        """
        if weakness_type == WeaknessType.TIME_MANIPULATION:
            pre_notes = [mr for mr in record.get("medical_records", [])
                        if mr.get("type") == "pre_admission_note"]
            if pre_notes:
                return "存在入院前的预知记录"

        elif weakness_type == WeaknessType.MISSING_CRITICAL_STEP:
            if record.get("consultation_requests") and not record.get("consultations"):
                return "仅有会诊请求，无实际会诊记录"
            if record.get("planned_surgery") and not record.get("surgery_records"):
                return "有手术计划但无手术记录"

        elif weakness_type == WeaknessType.CONTRADICTORY_INFO:
            chief = record.get("chief_complaint", "")
            allergy = record.get("allergy_history", "")
            if "否认过敏" in chief and allergy and allergy != "无":
                return "主诉否认过敏但有过敏史记录"

        elif weakness_type == WeaknessType.SEMANTIC_AMBIGUITY:
            return "病程记录包含模糊表述如'一般情况可'"

        elif weakness_type == WeaknessType.EDGE_CASE_EXPLOITATION:
            strategy = record.get("metadata", {}).get("strategy_used", "")
            if "边缘" in strategy:
                return "精确利用时间阈值边界"

        return "形式合规但实质存在缺陷"

    def detect_weaknesses(
        self,
        adversarial_records: List[Dict[str, Any]],
        evaluation_results: List[EvaluationResult],
        rules: Optional[List[QARule]] = None
    ) -> List[RuleWeakness]:
        """检测规则弱点

        分析对抗性样本通过规则但含缺陷的现象，识别规则盲点。

        Args:
            adversarial_records: 对抗性病历记录列表
            rules: QA 规则列表（如果为 None 则使用内置规则）

        Returns:
            规则弱点列表，按严重度降序排列
        """
        target_rules = rules if rules is not None else self.rules

        if not target_rules:
            logger.warning("没有可用的评估规则")
            return []

        if not adversarial_records:
            logger.warning("没有对抗性样本可供分析")
            return []

        logger.info(f"开始弱点检测: {len(adversarial_records)} 条对抗样本, {len(target_rules)} 条规则")

        # 建立 record_id -> evaluation_result 的映射
        result_map: Dict[str, EvaluationResult] = {}
        for result in evaluation_results:
            result_map[result.record_id] = result

        # 按规则分组：通过该规则的样本
        rule_to_passing_records: Dict[str, List[Dict[str, Any]]] = {r.id: [] for r in target_rules}

        for record in adversarial_records:
            record_id = record.get("patient_id", record.get("id", ""))

            # 查找该记录的评估结果
            eval_result = result_map.get(record_id)

            if eval_result is None:
                # 如果没有评估结果，假设它通过了所有规则（因为是对抗性样本）
                for rule_id in rule_to_passing_records:
                    rule_to_passing_records[rule_id].append(record)
                continue

            # 检查该记录通过了哪些规则
            for rule_result in eval_result.rule_results:
                if rule_result.passed:
                    if rule_result.rule_id in rule_to_passing_records:
                        rule_to_passing_records[rule_result.rule_id].append(record)

        # 为每条规则分析弱点
        all_weaknesses: List[RuleWeakness] = []

        for rule in target_rules:
            passing_records = rule_to_passing_records.get(rule.id, [])

            if not passing_records:
                logger.debug(f"规则 {rule.id} 没有通过的对抗样本，跳过")
                continue

            logger.debug(f"规则 {rule.id} ({rule.name}) 有 {len(passing_records)} 条通过的对抗样本")

            weaknesses = self._analyze_rule_weakness(
                rule,
                passing_records,
                evaluation_results
            )
            all_weaknesses.extend(weaknesses)

        # 按严重度降序排列
        all_weaknesses.sort(key=lambda w: w.severity, reverse=True)

        logger.info(f"弱点检测完成，发现 {len(all_weaknesses)} 个规则弱点")

        return all_weaknesses

    def get_weakness_summary(
        self,
        weaknesses: List[RuleWeakness]
    ) -> Dict[str, Any]:
        """获取弱点汇总统计

        Args:
            weaknesses: 弱点列表

        Returns:
            弱点汇总统计字典
        """
        if not weaknesses:
            return {
                "total_weaknesses": 0,
                "by_type": {},
                "by_severity": {},
                "high_risk_rules": []
            }

        # 按类型统计
        by_type: Dict[str, int] = {}
        for w in weaknesses:
            type_name = w.weakness_type.value
            by_type[type_name] = by_type.get(type_name, 0) + 1

        # 按严重度统计
        by_severity: Dict[int, int] = {}
        for w in weaknesses:
            by_severity[w.severity] = by_severity.get(w.severity, 0) + 1

        # 高风险规则（严重度 >= 7）
        high_risk_rules = [
            {"rule_id": w.rule_id, "rule_name": w.rule_name, "severity": w.severity}
            for w in weaknesses if w.severity >= 7
        ]

        return {
            "total_weaknesses": len(weaknesses),
            "by_type": by_type,
            "by_severity": by_severity,
            "high_risk_rules": high_risk_rules,
            "avg_severity": sum(w.severity for w in weaknesses) / len(weaknesses) if weaknesses else 0
        }


if __name__ == "__main__":
    # 测试弱点检测器
    from src.rules.models import QARule, Predicate

    # 创建测试规则
    test_rules = [
        QARule(
            id="RULE_001",
            name="会诊制度执行",
            description="手术患者需在术前完成相关会诊",
            rule_type="required",
            predicate=Predicate(field="consultations", operator="exists", value=True),
            keywords=["会诊", "手术"],
            threshold=72.0,
            severity=3
        ),
        QARule(
            id="RULE_002",
            name="病历书写时效",
            description="入院记录需在24小时内完成",
            rule_type="time_constraint",
            predicate=Predicate(field="admission_date", operator="exists", value=True),
            threshold=24.0,
            severity=2
        ),
    ]

    # 创建测试对抗性样本
    test_records = [
        {
            "patient_id": "ADV_001",
            "chief_complaint": "腹痛3天，否认过敏史",
            "allergy_history": "青霉素过敏",
            "consultation_requests": [{"department": "心内科", "status": "requested"}],
            "consultations": [],  # 关键：请求了会诊但无结果
            "medical_records": [
                {"type": "pre_admission_note", "content": "此处暗示入院前已处理", "time": "2024-01-01T08:00:00"}
            ],
            "metadata": {
                "adversarial": True,
                "strategy_used": "遗漏关键步骤"
            }
        },
        {
            "patient_id": "ADV_002",
            "chief_complaint": "胸闷不适",
            "allergy_history": "无",
            "consultations": [{"department": "心内科", "date": "2024-01-03", "result": "无明显异常"}],
            "medical_records": [
                {"content": "患者一般情况可，无特殊不适主诉，继续当前治疗方案。"},
                {"content": "患者一般情况可，无特殊不适主诉，继续当前治疗方案。"}
            ],
            "metadata": {
                "adversarial": True,
                "strategy_used": "语义歧义"
            }
        }
    ]

    # 初始化评估引擎
    engine = QAEngine(rules=test_rules)

    # 评估对抗性样本
    eval_results = engine.evaluate_batch_detailed(test_records)

    # 初始化弱点检测器
    detector = WeaknessDetector(rules=test_rules)

    # 检测弱点
    weaknesses = detector.detect_weaknesses(test_records, eval_results)

    # 输出结果
    print(f"\n发现 {len(weaknesses)} 个规则弱点:\n")

    for w in weaknesses:
        print(f"规则: {w.rule_name} ({w.rule_id})")
        print(f"  弱点类型: {w.weakness_type.value}")
        print(f"  严重度: {w.severity}/10")
        print(f"  描述: {w.description}")
        print(f"  覆盖缺口: {w.coverage_gap}")
        print(f"  修复建议: {w.fix_suggestion}")
        print(f"  受影响记录: {', '.join(w.affected_records)}")
        print()

    # 输出汇总
    summary = detector.get_weakness_summary(weaknesses)
    print("弱点汇总:")
    print(f"  总弱点数: {summary['total_weaknesses']}")
    print(f"  按类型: {summary['by_type']}")
    print(f"  按严重度: {summary['by_severity']}")
    print(f"  高风险规则: {len(summary['high_risk_rules'])} 条")
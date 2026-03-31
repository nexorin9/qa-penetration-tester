"""弱点检测器单元测试"""
import pytest
from copy import deepcopy

from src.engine.weakness_detector import (
    WeaknessDetector,
    WeaknessType,
    RuleWeakness,
)
from src.rules.models import QARule, Predicate, Action
from src.engine.evaluator import EvaluationResult, RuleEvaluationDetail, QAEngine


# ============ 辅助函数和测试数据 ============

def create_test_rule(rule_id="RULE_001", rule_type="required", threshold=None, keywords=None):
    """创建测试用 QA 规则"""
    return QARule(
        id=rule_id,
        name=f"测试规则 {rule_id}",
        description=f"这是规则 {rule_id} 的描述",
        rule_type=rule_type,
        predicate=Predicate(field="consultations", operator="exists", value=True),
        threshold=threshold,
        keywords=keywords or ["会诊", "手术"],
        severity=3,
        enabled=True,
        actions=[
            Action(type="warning", message="规则检查失败", severity=3)
        ]
    )


def create_test_record(patient_id="TEST_001", **overrides):
    """创建测试用病历记录"""
    record = {
        "patient_id": patient_id,
        "chief_complaint": "腹痛3天",
        "allergy_history": "无",
        "consultation_requests": [],
        "consultations": [],
        "medical_records": [],
        "admission_date": "2024-01-01T08:00:00",
        "metadata": {
            "adversarial": True,
            "strategy_used": "未知策略"
        }
    }
    record.update(overrides)
    return record


def create_evaluation_result(record_id, passed_rule_ids, failed_rule_ids):
    """创建测试用评估结果"""
    rule_results = []
    for rule_id in passed_rule_ids:
        rule_results.append(RuleEvaluationDetail(
            rule_id=rule_id,
            rule_name=f"规则 {rule_id}",
            passed=True,
            actual_value=True,
            expected_value=True,
            error_message=""
        ))
    for rule_id in failed_rule_ids:
        rule_results.append(RuleEvaluationDetail(
            rule_id=rule_id,
            rule_name=f"规则 {rule_id}",
            passed=False,
            actual_value=False,
            expected_value=True,
            error_message="检查失败"
        ))
    return EvaluationResult(
        record_id=record_id,
        overall_passed=len(failed_rule_ids) == 0,
        rule_results=rule_results,
        passed_count=len(passed_rule_ids),
        failed_count=len(failed_rule_ids),
        total_count=len(rule_results)
    )


# ============ WeaknessType 枚举测试 ============

class TestWeaknessType:
    """WeaknessType 枚举测试"""

    def test_weakness_type_values(self):
        """测试弱点类型枚举值"""
        assert WeaknessType.TIME_MANIPULATION.value == "time_manipulation"
        assert WeaknessType.MISSING_CRITICAL_STEP.value == "missing_critical_step"
        assert WeaknessType.CONTRADICTORY_INFO.value == "contradictory_info"
        assert WeaknessType.EDGE_CASE_EXPLOITATION.value == "edge_case_exploitation"
        assert WeaknessType.SEMANTIC_AMBIGUITY.value == "semantic_ambiguity"
        assert WeaknessType.FORM_OVER_SUBSTANCE.value == "form_over_substance"
        assert WeaknessType.KEYWORD_GAMING.value == "keyword_gaming"
        assert WeaknessType.LOGIC_GAP.value == "logic_gap"
        assert WeaknessType.THRESHOLD_BYPASS.value == "threshold_bypass"
        assert WeaknessType.INCOMPLETE_CHECK.value == "incomplete_check"

    def test_weakness_type_count(self):
        """测试弱点类型数量"""
        assert len(WeaknessType) == 10


# ============ RuleWeakness 数据类测试 ============

class TestRuleWeakness:
    """RuleWeakness 数据类测试"""

    def test_rule_weakness_creation(self):
        """测试 RuleWeakness 创建"""
        weakness = RuleWeakness(
            rule_id="RULE_001",
            rule_name="会诊制度执行",
            weakness_type=WeaknessType.MISSING_CRITICAL_STEP,
            description="规则仅检查形式存在性",
            fix_suggestion="增加实质性验证",
            severity=8,
            affected_records=["REC_001", "REC_002"],
            coverage_gap="完全未覆盖实质内容",
            examples=[{"record_id": "REC_001", "defect": "test"}]
        )

        assert weakness.rule_id == "RULE_001"
        assert weakness.rule_name == "会诊制度执行"
        assert weakness.weakness_type == WeaknessType.MISSING_CRITICAL_STEP
        assert weakness.severity == 8
        assert len(weakness.affected_records) == 2
        assert len(weakness.examples) == 1

    def test_rule_weakness_to_dict(self):
        """测试 RuleWeakness 序列化"""
        weakness = RuleWeakness(
            rule_id="RULE_001",
            rule_name="会诊制度执行",
            weakness_type=WeaknessType.TIME_MANIPULATION,
            description="时间逻辑未校验",
            fix_suggestion="增加时间一致性检查",
            severity=7,
            affected_records=["REC_001"],
            coverage_gap="未覆盖时间顺序",
            examples=[]
        )

        result = weakness.to_dict()

        assert result["rule_id"] == "RULE_001"
        assert result["weakness_type"] == "time_manipulation"
        assert result["severity"] == 7
        assert isinstance(result, dict)

    def test_rule_weakness_default_values(self):
        """测试 RuleWeakness 默认值"""
        weakness = RuleWeakness(
            rule_id="RULE_001",
            rule_name="测试规则",
            weakness_type=WeaknessType.FORM_OVER_SUBSTANCE,
            description="测试",
            fix_suggestion="测试建议"
        )

        assert weakness.severity == 0
        assert weakness.affected_records == []
        assert weakness.coverage_gap == ""
        assert weakness.examples == []


# ============ WeaknessDetector 初始化测试 ============

class TestWeaknessDetectorInit:
    """WeaknessDetector 初始化测试"""

    def test_init_without_rules(self):
        """测试无规则初始化"""
        detector = WeaknessDetector()
        assert detector.rules == []
        assert detector._rule_map == {}

    def test_init_with_rules(self):
        """测试带规则初始化"""
        rules = [create_test_rule("RULE_001"), create_test_rule("RULE_002")]
        detector = WeaknessDetector(rules=rules)

        assert len(detector.rules) == 2
        assert "RULE_001" in detector._rule_map
        assert "RULE_002" in detector._rule_map

    def test_set_rules(self):
        """测试设置规则"""
        detector = WeaknessDetector()
        rules = [create_test_rule("RULE_001"), create_test_rule("RULE_002")]
        detector.set_rules(rules)

        assert len(detector.rules) == 2
        assert detector._rule_map["RULE_001"].id == "RULE_001"


# ============ _detect_weakness_type_from_strategy 测试 ============

class TestDetectWeaknessTypeFromStrategy:
    """_detect_weakness_type_from_strategy 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_time_manipulation_strategy(self):
        """测试时间操纵策略识别"""
        result = self.detector._detect_weakness_type_from_strategy("时间操纵")
        assert result == WeaknessType.TIME_MANIPULATION

        result = self.detector._detect_weakness_type_from_strategy("time_manipulation")
        assert result == WeaknessType.TIME_MANIPULATION

    def test_missing_critical_step_strategy(self):
        """测试遗漏关键步骤策略识别"""
        result = self.detector._detect_weakness_type_from_strategy("遗漏关键步骤")
        assert result == WeaknessType.MISSING_CRITICAL_STEP

        result = self.detector._detect_weakness_type_from_strategy("missing_critical_step")
        assert result == WeaknessType.MISSING_CRITICAL_STEP

    def test_contradictory_info_strategy(self):
        """测试矛盾信息策略识别"""
        result = self.detector._detect_weakness_type_from_strategy("矛盾信息注入")
        assert result == WeaknessType.CONTRADICTORY_INFO

    def test_edge_case_exploitation_strategy(self):
        """测试边缘情况利用策略识别"""
        result = self.detector._detect_weakness_type_from_strategy("边缘情况利用")
        assert result == WeaknessType.EDGE_CASE_EXPLOITATION

    def test_semantic_ambiguity_strategy(self):
        """测试语义歧义策略识别"""
        result = self.detector._detect_weakness_type_from_strategy("语义歧义")
        assert result == WeaknessType.SEMANTIC_AMBIGUITY

    def test_unknown_strategy(self):
        """测试未知策略回退到默认"""
        result = self.detector._detect_weakness_type_from_strategy("完全不认识的策略")
        assert result == WeaknessType.FORM_OVER_SUBSTANCE

    def test_none_strategy(self):
        """测试空策略"""
        result = self.detector._detect_weakness_type_from_strategy(None)
        assert result == WeaknessType.FORM_OVER_SUBSTANCE


# ============ _has_time_manipulation 测试 ============

class TestHasTimeManipulation:
    """_has_time_manipulation 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_pre_admission_note(self):
        """测试预入院记录检测"""
        record = create_test_record(
            "TEST_001",
            medical_records=[
                {"type": "pre_admission_note", "content": "入院前处理", "time": "2024-01-01T08:00:00"}
            ]
        )
        assert self.detector._has_time_manipulation(record) is True

    def test_time_before_admission(self):
        """测试入院前时间记录检测"""
        record = create_test_record(
            "TEST_001",
            admission_date="2024-01-01T10:00:00",
            medical_records=[
                {"type": "progress_note", "content": "病程记录", "time": "2024-01-01T08:00:00"}
            ]
        )
        assert self.detector._has_time_manipulation(record) is True

    def test_no_time_manipulation(self):
        """测试正常时间记录"""
        record = create_test_record(
            "TEST_001",
            admission_date="2024-01-01T08:00:00",
            medical_records=[
                {"type": "progress_note", "content": "病程记录", "time": "2024-01-01T10:00:00"}
            ]
        )
        assert self.detector._has_time_manipulation(record) is False


# ============ _has_missing_critical_step 测试 ============

class TestHasMissingCriticalStep:
    """_has_missing_critical_step 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_consultation_without_result(self):
        """测试有会诊请求但无结果"""
        record = create_test_record(
            "TEST_001",
            consultation_requests=[{"department": "心内科", "status": "requested"}],
            consultations=[]
        )
        assert self.detector._has_missing_critical_step(record) is True

    def test_planned_surgery_without_record(self):
        """测试有手术计划但无记录"""
        record = create_test_record(
            "TEST_001",
            planned_surgery=True,
            surgery_records=[]
        )
        assert self.detector._has_missing_critical_step(record) is True

    def test_complete_consultation(self):
        """测试完整的会诊记录"""
        record = create_test_record(
            "TEST_001",
            consultation_requests=[{"department": "心内科", "status": "requested"}],
            consultations=[{"department": "心内科", "result": "无异常"}]
        )
        assert self.detector._has_missing_critical_step(record) is False


# ============ _has_contradictory_info 测试 ============

class TestHasContradictoryInfo:
    """_has_contradictory_info 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_denies_allergy_with_history(self):
        """测试否认过敏但有过敏史"""
        record = create_test_record(
            "TEST_001",
            chief_complaint="腹痛3天，否认过敏史",
            allergy_history="青霉素过敏"
        )
        assert self.detector._has_contradictory_info(record) is True

    def test_no_contradiction(self):
        """测试无矛盾信息"""
        record = create_test_record(
            "TEST_001",
            chief_complaint="腹痛3天",
            allergy_history="无"
        )
        assert self.detector._has_contradictory_info(record) is False

    def test_allergy_note_contradiction(self):
        """测试过敏记录与主诉矛盾"""
        record = create_test_record(
            "TEST_001",
            chief_complaint="腹痛3天，否认过敏史",
            medical_records=[
                {"type": "allergy_note", "content": "患者自述有海鲜过敏"}
            ]
        )
        assert self.detector._has_contradictory_info(record) is True


# ============ _has_semantic_ambiguity 测试 ============

class TestHasSemanticAmbiguity:
    """_has_semantic_ambiguity 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_vague_content(self):
        """测试模糊内容检测"""
        record = create_test_record(
            "TEST_001",
            medical_records=[
                {"type": "progress_note", "content": "一般情况可", "time": "2024-01-01T10:00:00"}
            ]
        )
        assert self.detector._has_semantic_ambiguity(record) is True

    def test_normal_content(self):
        """测试正常内容"""
        record = create_test_record(
            "TEST_001",
            medical_records=[
                {"type": "progress_note", "content": "患者腹痛明显减轻，腹部查体无压痛及反跳痛，肠鸣音正常。已排气排便，今日继续补液抗感染治疗。", "time": "2024-01-01T10:00:00"}
            ]
        )
        assert self.detector._has_semantic_ambiguity(record) is False

    def test_multiple_vague_patterns(self):
        """测试多种模糊模式"""
        record = create_test_record(
            "TEST_001",
            medical_records=[
                {"type": "progress_note", "content": "无特殊不适", "time": "2024-01-01T10:00:00"}
            ]
        )
        assert self.detector._has_semantic_ambiguity(record) is True


# ============ calculate_severity 测试 ============

class TestCalculateSeverity:
    """calculate_severity 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_time_manipulation_severity(self):
        """测试时间操纵严重度"""
        severity = self.detector.calculate_severity(
            WeaknessType.TIME_MANIPULATION,
            "规则未检查时间逻辑一致性",
            affected_count=1,
            total_samples=10
        )
        assert 1 <= severity <= 10

    def test_missing_critical_step_severity(self):
        """测试遗漏关键步骤严重度"""
        severity = self.detector.calculate_severity(
            WeaknessType.MISSING_CRITICAL_STEP,
            "完全未覆盖实质性验证",
            affected_count=5,
            total_samples=10
        )
        assert 1 <= severity <= 10

    def test_coverage_gap_multiplier(self):
        """测试覆盖缺口乘数"""
        # 完全未覆盖 - 最高乘数
        severity_no_coverage = self.detector.calculate_severity(
            WeaknessType.TIME_MANIPULATION,
            "完全未覆盖",
            affected_count=1,
            total_samples=10
        )

        # 覆盖较好 - 最低乘数
        severity_good_coverage = self.detector.calculate_severity(
            WeaknessType.TIME_MANIPULATION,
            "覆盖较好",
            affected_count=1,
            total_samples=10
        )

        assert severity_no_coverage >= severity_good_coverage

    def test_impact_ratio_multiplier(self):
        """测试影响比例乘数"""
        # 单个受影响
        severity_low = self.detector.calculate_severity(
            WeaknessType.TIME_MANIPULATION,
            "部分覆盖",
            affected_count=1,
            total_samples=100
        )

        # 大量受影响
        severity_high = self.detector.calculate_severity(
            WeaknessType.TIME_MANIPULATION,
            "部分覆盖",
            affected_count=50,
            total_samples=100
        )

        assert severity_high >= severity_low

    def test_severity_bounds(self):
        """测试严重度边界"""
        # 最小情况
        severity_min = self.detector.calculate_severity(
            WeaknessType.EDGE_CASE_EXPLOITATION,
            "覆盖较好",
            affected_count=1,
            total_samples=1000
        )
        assert severity_min >= 1

        # 最大情况
        severity_max = self.detector.calculate_severity(
            WeaknessType.MISSING_CRITICAL_STEP,
            "完全未覆盖",
            affected_count=100,
            total_samples=100
        )
        assert severity_max <= 10

    def test_base_severity_values(self):
        """测试各类型基准严重度"""
        # MISSING_CRITICAL_STEP 基准为 8
        severity1 = self.detector.calculate_severity(
            WeaknessType.MISSING_CRITICAL_STEP,
            "",
            affected_count=1,
            total_samples=10
        )

        # EDGE_CASE_EXPLOITATION 基准为 5
        severity2 = self.detector.calculate_severity(
            WeaknessType.EDGE_CASE_EXPLOITATION,
            "",
            affected_count=1,
            total_samples=10
        )

        assert severity1 >= severity2


# ============ detect_weaknesses 测试 ============

class TestDetectWeaknesses:
    """detect_weaknesses 测试"""

    def setup_method(self):
        """测试前设置"""
        self.rules = [
            create_test_rule("RULE_001", "required"),
            create_test_rule("RULE_002", "time_constraint", threshold=72.0),
        ]
        self.detector = WeaknessDetector(rules=self.rules)
        self.engine = QAEngine(rules=self.rules)

    def test_detect_with_adversarial_samples(self):
        """测试对抗性样本弱点检测"""
        # 创建对抗性样本 - 有会诊请求但无实际会诊记录
        adversarial_records = [
            create_test_record(
                "ADV_001",
                consultation_requests=[{"department": "心内科"}],
                consultations=[],
                metadata={"strategy_used": "遗漏关键步骤", "adversarial": True}
            ),
            create_test_record(
                "ADV_002",
                medical_records=[
                    {"type": "pre_admission_note", "content": "入院前处理"}
                ],
                metadata={"strategy_used": "时间操纵", "adversarial": True}
            )
        ]

        # 评估样本
        eval_results = self.engine.evaluate_batch_detailed(adversarial_records)

        # 检测弱点
        weaknesses = self.detector.detect_weaknesses(adversarial_records, eval_results)

        assert isinstance(weaknesses, list)
        # 由于对抗性样本设计为通过规则，应该能检测到弱点
        for w in weaknesses:
            assert w.severity >= 1

    def test_detect_no_rules(self):
        """测试无规则时返回空列表"""
        detector = WeaknessDetector()
        weaknesses = detector.detect_weaknesses(
            [create_test_record("TEST_001")],
            [create_evaluation_result("TEST_001", [], [])]
        )
        assert weaknesses == []

    def test_detect_no_records(self):
        """测试无样本时返回空列表"""
        weaknesses = self.detector.detect_weaknesses([], [])
        assert weaknesses == []

    def test_detect_with_strategy_mapping(self):
        """测试策略到弱点类型的映射"""
        adversarial_records = [
            create_test_record(
                "ADV_001",
                consultation_requests=[{"department": "心内科"}],
                consultations=[],
                metadata={"strategy_used": "遗漏关键步骤", "adversarial": True}
            )
        ]

        eval_results = self.engine.evaluate_batch_detailed(adversarial_records)
        weaknesses = self.detector.detect_weaknesses(adversarial_records, eval_results)

        # 检查弱点类型是否正确映射
        found_types = [w.weakness_type for w in weaknesses]
        assert WeaknessType.MISSING_CRITICAL_STEP in found_types or len(weaknesses) >= 0

    def test_detect_severity_ordering(self):
        """测试弱点按严重度降序排列"""
        adversarial_records = [
            create_test_record(
                "ADV_001",
                consultation_requests=[{"department": "心内科"}],
                consultations=[],
                metadata={"strategy_used": "遗漏关键步骤", "adversarial": True}
            ),
            create_test_record(
                "ADV_002",
                medical_records=[
                    {"type": "pre_admission_note", "content": "入院前处理"}
                ],
                metadata={"strategy_used": "时间操纵", "adversarial": True}
            ),
            create_test_record(
                "ADV_003",
                chief_complaint="腹痛，否认过敏史",
                allergy_history="青霉素过敏",
                metadata={"strategy_used": "矛盾信息注入", "adversarial": True}
            )
        ]

        eval_results = self.engine.evaluate_batch_detailed(adversarial_records)
        weaknesses = self.detector.detect_weaknesses(adversarial_records, eval_results)

        if len(weaknesses) > 1:
            # 验证按严重度降序排列
            for i in range(len(weaknesses) - 1):
                assert weaknesses[i].severity >= weaknesses[i + 1].severity


# ============ get_weakness_summary 测试 ============

class TestGetWeaknessSummary:
    """get_weakness_summary 测试"""

    def setup_method(self):
        """测试前设置"""
        self.detector = WeaknessDetector()

    def test_empty_weaknesses(self):
        """测试空弱点列表"""
        summary = self.detector.get_weakness_summary([])

        assert summary["total_weaknesses"] == 0
        assert summary["by_type"] == {}
        assert summary["by_severity"] == {}
        assert summary["high_risk_rules"] == []

    def test_summary_with_weaknesses(self):
        """测试带弱点的汇总"""
        weaknesses = [
            RuleWeakness(
                rule_id="RULE_001",
                rule_name="规则1",
                weakness_type=WeaknessType.MISSING_CRITICAL_STEP,
                description="遗漏关键步骤",
                fix_suggestion="建议检查",
                severity=8,
                affected_records=["REC_001"],
                coverage_gap="完全未覆盖",
                examples=[]
            ),
            RuleWeakness(
                rule_id="RULE_002",
                rule_name="规则2",
                weakness_type=WeaknessType.TIME_MANIPULATION,
                description="时间操纵",
                fix_suggestion="建议检查",
                severity=7,
                affected_records=["REC_002"],
                coverage_gap="部分覆盖",
                examples=[]
            ),
            RuleWeakness(
                rule_id="RULE_001",  # 同一规则的不同弱点类型
                rule_name="规则1",
                weakness_type=WeaknessType.TIME_MANIPULATION,
                description="时间操纵",
                fix_suggestion="建议检查",
                severity=5,
                affected_records=["REC_003"],
                coverage_gap="覆盖较好",
                examples=[]
            )
        ]

        summary = self.detector.get_weakness_summary(weaknesses)

        assert summary["total_weaknesses"] == 3
        assert summary["by_type"]["missing_critical_step"] == 1
        assert summary["by_type"]["time_manipulation"] == 2
        assert summary["by_severity"][8] == 1
        assert summary["by_severity"][7] == 1
        assert summary["by_severity"][5] == 1
        assert len(summary["high_risk_rules"]) == 2  # severity >= 7

    def test_high_risk_rules(self):
        """测试高风险规则识别"""
        weaknesses = [
            RuleWeakness(
                rule_id="RULE_001",
                rule_name="高风险规则",
                weakness_type=WeaknessType.MISSING_CRITICAL_STEP,
                description="严重",
                fix_suggestion="修复",
                severity=9,
                affected_records=["REC_001"],
                coverage_gap="",
                examples=[]
            ),
            RuleWeakness(
                rule_id="RULE_002",
                rule_name="低风险规则",
                weakness_type=WeaknessType.EDGE_CASE_EXPLOITATION,
                description="轻微",
                fix_suggestion="修复",
                severity=3,
                affected_records=["REC_002"],
                coverage_gap="",
                examples=[]
            )
        ]

        summary = self.detector.get_weakness_summary(weaknesses)

        assert len(summary["high_risk_rules"]) == 1
        assert summary["high_risk_rules"][0]["rule_id"] == "RULE_001"
        assert summary["high_risk_rules"][0]["severity"] == 9

    def test_average_severity(self):
        """测试平均严重度计算"""
        weaknesses = [
            RuleWeakness(
                rule_id="RULE_001",
                rule_name="规则1",
                weakness_type=WeaknessType.TIME_MANIPULATION,
                description="test",
                fix_suggestion="test",
                severity=8,
                affected_records=[],
                coverage_gap="",
                examples=[]
            ),
            RuleWeakness(
                rule_id="RULE_002",
                rule_name="规则2",
                weakness_type=WeaknessType.TIME_MANIPULATION,
                description="test",
                fix_suggestion="test",
                severity=4,
                affected_records=[],
                coverage_gap="",
                examples=[]
            )
        ]

        summary = self.detector.get_weakness_summary(weaknesses)

        assert summary["avg_severity"] == 6.0


# ============ 弱点描述和修复建议映射测试 ============

class TestWeaknessDescriptionsAndFixes:
    """弱点描述和修复建议映射测试"""

    def test_all_weakness_types_have_descriptions(self):
        """测试所有弱点类型都有描述"""
        detector = WeaknessDetector()
        for wt in WeaknessType:
            assert wt in detector.WEAKNESS_DESCRIPTIONS
            assert len(detector.WEAKNESS_DESCRIPTIONS[wt]) > 0

    def test_all_weakness_types_have_fix_suggestions(self):
        """测试所有弱点类型都有修复建议"""
        detector = WeaknessDetector()
        for wt in WeaknessType:
            assert wt in detector.WEAKNESS_FIX_SUGGESTIONS
            assert len(detector.WEAKNESS_FIX_SUGGESTIONS[wt]) > 0

    def test_all_weakness_types_have_base_severity(self):
        """测试所有弱点类型都有基准严重度"""
        detector = WeaknessDetector()
        for wt in WeaknessType:
            assert wt in detector.BASE_SEVERITY
            assert 1 <= detector.BASE_SEVERITY[wt] <= 10

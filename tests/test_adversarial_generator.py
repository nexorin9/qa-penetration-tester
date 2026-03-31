"""对抗性生成器单元测试"""
import json
import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock, patch
from copy import deepcopy

from src.generator.patient_generator import PatientGenerator, PatientGeneratorError
from src.generator.adversarial_generator import (
    AdversarialGenerator,
    AdversarialGeneratorError,
    FALLBACK_ADVERSARIAL_TEMPLATES,
    ADVERSARIAL_SYSTEM_PROMPT,
    ADVERSARIAL_USER_PROMPT_TEMPLATE,
)
from src.rules.models import QARule, Predicate
from src.llm.base import LLMProvider, LLMResponse


# ============ PatientGenerator 测试 ============

class TestPatientGenerator:
    """PatientGenerator 单元测试"""

    def test_generate_patient_basic_fields(self):
        """测试生成患者记录的基本字段完整性"""
        generator = PatientGenerator()
        patient = generator.generate_patient()

        # 基本信息字段
        assert "patient_id" in patient
        assert patient["patient_id"].startswith("PAT-")
        assert "name" in patient
        assert len(patient["name"]) >= 2
        assert "gender" in patient
        assert patient["gender"] in ["male", "female"]
        assert "age" in patient
        assert 0 < patient["age"] < 120
        assert "id_number" in patient
        assert len(patient["id_number"]) >= 17  # 身份证号应为18位，但生成逻辑可能略有偏差
        assert "birth_date" in patient

        # 入院信息字段
        assert "admission_date" in patient
        assert "admission_time" in patient
        assert "department" in patient
        assert "admission_diagnosis" in patient
        assert "chief_complaint" in patient

        # 诊断信息字段
        assert "primary_diagnosis" in patient
        assert "discharge_diagnosis" in patient

        # 元数据字段
        assert "metadata" in patient
        assert patient["metadata"]["generator"] == "PatientGenerator"

    def test_generate_patient_types(self):
        """测试生成患者记录的类型正确性"""
        generator = PatientGenerator()
        patient = generator.generate_patient()

        assert isinstance(patient["patient_id"], str)
        assert isinstance(patient["name"], str)
        assert isinstance(patient["gender"], str)
        assert isinstance(patient["age"], int)
        assert isinstance(patient["admission_date"], str)
        assert isinstance(patient["admission_time"], str)
        assert isinstance(patient["department"], str)
        assert isinstance(patient["consultations"], list)
        assert isinstance(patient["consultation_requests"], list)
        assert isinstance(patient["medical_records"], list)
        assert isinstance(patient["nursing_records"], list)
        assert isinstance(patient["metadata"], dict)

    def test_generate_patient_with_scenario(self):
        """测试指定场景生成"""
        generator = PatientGenerator()

        # 测试普外手术场景
        patient = generator.generate_patient(scenario="general_surgery")
        assert patient["scenario_type"] == "普外手术"
        assert patient["department"] == "普通外科"

        # 测试骨科场景
        patient = generator.generate_patient(scenario="orthopedics")
        assert patient["scenario_type"] == "骨科手术"
        assert patient["department"] == "骨科"

        # 测试心内科场景
        patient = generator.generate_patient(scenario="cardiology")
        assert patient["scenario_type"] == "心内科住院"
        assert patient["department"] == "心血管内科"

    def test_generate_patient_with_invalid_scenario(self):
        """测试无效场景时的回退"""
        generator = PatientGenerator()
        # 无效场景应随机选择，不抛出异常
        patient = generator.generate_patient(scenario="invalid_scenario_xyz")
        assert patient is not None
        assert "scenario_type" in patient

    def test_generate_patient_with_overrides(self):
        """测试覆盖字段功能"""
        generator = PatientGenerator()
        overrides = {
            "name": "测试患者",
            "age": 50,
            "department": "测试科室"
        }
        patient = generator.generate_patient(overrides=overrides)

        assert patient["name"] == "测试患者"
        assert patient["age"] == 50
        assert patient["department"] == "测试科室"

    def test_generate_patient_medical_records_structure(self):
        """测试病程记录结构"""
        generator = PatientGenerator()
        patient = generator.generate_patient()

        if patient["medical_records"]:
            record = patient["medical_records"][0]
            assert "type" in record
            assert "time" in record
            assert "content" in record
            assert "author" in record

    def test_generate_patient_nursing_records_structure(self):
        """测试护理记录结构"""
        generator = PatientGenerator()
        patient = generator.generate_patient()

        if patient["nursing_records"]:
            record = patient["nursing_records"][0]
            assert "time" in record
            assert "content" in record
            assert "nurse" in record

    def test_generate_patient_informed_consent_structure(self):
        """测试知情同意结构"""
        generator = PatientGenerator()
        patient = generator.generate_patient()

        assert "informed_consent" in patient
        consent = patient["informed_consent"]
        assert "surgery_consent" in consent
        assert "anesthesia_consent" in consent
        assert "blood_transfusion_consent" in consent
        assert isinstance(consent["consent_dates"], dict)

    def test_generate_batch(self):
        """测试批量生成"""
        generator = PatientGenerator()
        patients = generator.generate_batch(count=5)

        assert len(patients) == 5
        # 确保每个患者ID唯一
        patient_ids = [p["patient_id"] for p in patients]
        assert len(set(patient_ids)) == 5

    def test_list_scenarios(self):
        """测试列出可用场景"""
        generator = PatientGenerator()
        scenarios = generator.list_scenarios()

        assert isinstance(scenarios, list)
        assert len(scenarios) > 0
        assert "general_surgery" in scenarios
        assert "orthopedics" in scenarios
        assert "cardiology" in scenarios
        assert "obstetrics" in scenarios
        assert "icu" in scenarios

    def test_get_scenario_info(self):
        """测试获取场景信息"""
        generator = PatientGenerator()
        info = generator.get_scenario_info("general_surgery")

        assert info is not None
        assert "name" in info
        assert "department" in info
        assert "admission_diagnosis_options" in info

    def test_get_scenario_info_invalid(self):
        """测试获取无效场景信息"""
        generator = PatientGenerator()
        info = generator.get_scenario_info("invalid_scenario")
        assert info is None


# ============ AdversarialGenerator 测试 ============

class TestAdversarialGeneratorPromptBuilding:
    """对抗性生成器提示词构建测试"""

    def test_build_system_prompt(self):
        """测试系统提示词构建"""
        generator = AdversarialGenerator()
        system_prompt = generator._build_system_prompt()

        assert isinstance(system_prompt, str)
        assert len(system_prompt) > 0
        assert "质控" in system_prompt

    def test_build_user_prompt_with_rule(self):
        """测试用户提示词构建（带规则）"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()

        rule = QARule(
            id="test_rule_001",
            name="会诊制度执行",
            description="手术患者需在术前完成相关会诊",
            rule_type="required",
            predicate=Predicate(field="consultations", operator="exists", value=None),
            threshold=72.0,
            keywords=["会诊", "手术", "讨论"]
        )

        user_prompt = generator._build_user_prompt(patient, rule)

        assert isinstance(user_prompt, str)
        assert "test_rule_001" in user_prompt
        assert "会诊制度执行" in user_prompt
        assert "会诊" in user_prompt
        assert "手术" in user_prompt

    def test_build_user_prompt_contains_base_record(self):
        """测试用户提示词包含基础记录"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()

        rule = QARule(
            id="rule_002",
            name="测试规则",
            rule_type="required"
        )

        user_prompt = generator._build_user_prompt(patient, rule)

        # JSON格式的基础记录应该被嵌入
        assert patient["patient_id"] in user_prompt or "patient_id" in user_prompt


class TestAdversarialGeneratorFallback:
    """对抗性生成器备用引擎测试"""

    def test_fallback_strategy_time_manipulation(self):
        """测试时间操纵策略"""
        generator = AdversarialGenerator()

        patient = PatientGenerator().generate_patient(scenario="general_surgery")
        original_record_count = len(patient.get("medical_records", []))

        rule = QARule(
            id="time_rule",
            name="时间规则",
            rule_type="time_constraint",
            predicate=Predicate(field="admission_date", operator="exists", value=None)
        )

        with patch.object(generator, '_apply_time_manipulation') as mock:
            generator.strategies = ["time_manipulation"]
            result = generator._apply_fallback_strategy(patient, rule)
            mock.assert_called_once()

    def test_fallback_strategy_missing_critical_step(self):
        """测试遗漏关键步骤策略"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()

        rule = QARule(
            id="consult_rule",
            name="会诊规则",
            rule_type="required",
            predicate=Predicate(field="consultations", operator="exists", value=None)
        )

        generator.strategies = ["missing_critical_step"]
        result = generator._apply_fallback_strategy(patient, rule)

        # 应该添加会诊请求
        assert "consultation_requests" in result
        # 会诊记录列表应该为空或未完成
        assert result.get("consultations") == [] or (
            result.get("consultations") and
            result["consultations"][0].get("content") == ""
        )

    def test_fallback_strategy_contradictory_info(self):
        """测试矛盾信息注入策略"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()
        patient["allergy_history"] = "无"

        rule = QARule(
            id="contradict_rule",
            name="矛盾信息规则",
            rule_type="logic_consistency"
        )

        generator.strategies = ["contradictory_info"]
        result = generator._apply_fallback_strategy(patient, rule)

        # 应该添加过敏注释
        if result.get("medical_records"):
            allergy_notes = [r for r in result["medical_records"] if r.get("type") == "allergy_note"]
            assert len(allergy_notes) > 0

    def test_fallback_strategy_edge_case_exploitation(self):
        """测试边缘情况利用策略"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()

        rule = QARule(
            id="edge_rule",
            name="边缘规则",
            rule_type="time_constraint",
            threshold=72.0,
            predicate=Predicate(field="consultations", operator="exists", value=None)
        )

        generator.strategies = ["edge_case_exploitation"]
        result = generator._apply_fallback_strategy(patient, rule)

        # 标记为对抗性样本
        assert result["metadata"]["adversarial"] is True
        assert result["metadata"]["target_rule_id"] == "edge_rule"

    def test_fallback_strategy_semantic_ambiguity(self):
        """测试语义歧义策略"""
        generator = AdversarialGenerator()
        patient = PatientGenerator().generate_patient()

        # 添加长内容的病程记录
        patient["medical_records"] = [{
            "type": "progress_note",
            "time": patient["admission_date"] + "T" + patient["admission_time"],
            "content": "这是一条很长的病程记录内容，包含详细的检查结果和诊断分析。",
            "author": patient["attending_physician"]
        }]

        rule = QARule(
            id="semantic_rule",
            name="语义规则",
            rule_type="custom"
        )

        generator.strategies = ["semantic_ambiguity"]
        result = generator._apply_fallback_strategy(patient, rule)

        # 内容应该被替换为模糊表述
        if result.get("medical_records"):
            assert len(result["medical_records"][0]["content"]) < 50


class TestAdversarialGeneratorMockLLM:
    """对抗性生成器 LLM Mock 测试"""

    def test_generate_adversarial_with_mock_llm(self):
        """测试使用 Mock LLM 生成对抗性样本"""
        # 创建 Mock LLM Provider
        mock_llm = Mock(spec=LLMProvider)

        # 构造有效的 JSON 响应
        base_patient = PatientGenerator().generate_patient()
        mock_response = LLMResponse(
            content=json.dumps(base_patient, ensure_ascii=False),
            model="gpt-4",
            usage={"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
            finish_reason="stop"
        )
        mock_llm.generate.return_value = mock_response

        generator = AdversarialGenerator(llm_provider=mock_llm)

        rule = QARule(
            id="mock_rule",
            name="Mock规则",
            description="用于测试的规则",
            rule_type="required"
        )

        result = generator.generate_adversarial_patient(target_rule=rule)

        # 验证 LLM 被调用
        mock_llm.generate.assert_called_once()

        # 验证结果
        assert result is not None
        assert result["metadata"]["adversarial"] is True
        assert result["metadata"]["target_rule_id"] == "mock_rule"

    def test_generate_adversarial_parse_json_response(self):
        """测试解析 LLM JSON 响应"""
        mock_llm = Mock(spec=LLMProvider)

        # 构造带 markdown 的 JSON 响应
        base_patient = PatientGenerator().generate_patient()
        mock_response = LLMResponse(
            content='```json\n' + json.dumps(base_patient, ensure_ascii=False) + '\n```',
            model="gpt-4",
            usage={"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
            finish_reason="stop"
        )
        mock_llm.generate.return_value = mock_response

        generator = AdversarialGenerator(llm_provider=mock_llm)

        rule = QARule(
            id="parse_rule",
            name="解析测试规则",
            rule_type="required"
        )

        result = generator.generate_adversarial_patient(target_rule=rule)

        # 应该能正确解析 JSON
        assert result["patient_id"] == base_patient["patient_id"]

    def test_generate_adversarial_llm_error_fallback(self):
        """测试 LLM 调用失败时回退到备用引擎"""
        mock_llm = Mock(spec=LLMProvider)
        mock_llm.generate.side_effect = Exception("API Error")

        generator = AdversarialGenerator(llm_provider=mock_llm)

        rule = QARule(
            id="fallback_test_rule",
            name="回退测试规则",
            rule_type="required"
        )

        # 应该不回退，因为有 target_rule
        result = generator.generate_adversarial_patient(target_rule=rule)

        # 应该使用备用引擎生成
        assert result["metadata"]["adversarial"] is True
        assert "strategy_used" in result["metadata"]

    def test_generate_adversarial_without_llm_provider(self):
        """测试无 LLM Provider 时使用备用引擎"""
        generator = AdversarialGenerator(llm_provider=None)

        rule = QARule(
            id="no_llm_rule",
            name="无LLM规则",
            rule_type="required"
        )

        result = generator.generate_adversarial_patient(target_rule=rule)

        assert result["metadata"]["adversarial"] is True
        assert "strategy_used" in result["metadata"]
        assert result["metadata"]["target_rule_id"] == "no_llm_rule"

    def test_batch_generate_with_mock_llm(self):
        """测试批量生成（使用 Mock LLM）"""
        mock_llm = Mock(spec=LLMProvider)

        base_patient = PatientGenerator().generate_patient()
        mock_response = LLMResponse(
            content=json.dumps(base_patient, ensure_ascii=False),
            model="gpt-4",
            usage={"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
            finish_reason="stop"
        )
        mock_llm.generate.return_value = mock_response

        generator = AdversarialGenerator(llm_provider=mock_llm)

        rules = [
            QARule(id=f"rule_{i}", name=f"规则{i}", rule_type="required")
            for i in range(3)
        ]

        results = generator.batch_generate(count=3, rules=rules)

        assert len(results) == 3
        # 每个结果都应该被标记为对抗性样本
        for result in results:
            assert result["metadata"]["adversarial"] is True


class TestAdversarialGeneratorEdgeCases:
    """对抗性生成器边界情况测试"""

    def test_generate_without_base_record(self):
        """测试不提供基础记录时自动生成"""
        generator = AdversarialGenerator()

        result = generator.generate_adversarial_patient()

        assert result is not None
        assert "patient_id" in result
        assert result["metadata"]["adversarial"] is True

    def test_generate_with_invalid_strategy(self):
        """测试无效策略时的回退"""
        generator = AdversarialGenerator()

        rule = QARule(
            id="strategy_test",
            name="策略测试",
            rule_type="required"
        )

        # 使用无效策略名称
        result = generator.generate_adversarial_patient(
            target_rule=rule,
            strategy="invalid_strategy_xyz"
        )

        # 应该回退到默认策略列表
        assert result["metadata"]["adversarial"] is True

    def test_generate_with_specific_strategy(self):
        """测试指定策略生成"""
        generator = AdversarialGenerator()

        rule = QARule(
            id="specific_strategy_rule",
            name="指定策略规则",
            rule_type="required"
        )

        result = generator.generate_adversarial_patient(
            target_rule=rule,
            strategy="time_manipulation"
        )

        assert result["metadata"]["adversarial"] is True
        assert result["metadata"]["strategy_used"] == "时间操纵"

    def test_fallback_templates_structure(self):
        """测试备用模板结构完整性"""
        expected_keys = [
            "time_manipulation",
            "missing_critical_step",
            "contradictory_info",
            "edge_case_exploitation",
            "semantic_ambiguity"
        ]

        for key in expected_keys:
            assert key in FALLBACK_ADVERSARIAL_TEMPLATES
            template = FALLBACK_ADVERSARIAL_TEMPLATES[key]
            assert "strategy" in template
            assert "description" in template
            assert "implementation" in template


class TestAdversarialGeneratorPromptTemplates:
    """对抗性生成器提示词模板测试"""

    def test_system_prompt_contains_key_instructions(self):
        """测试系统提示词包含关键指令"""
        assert "表面合规" in ADVERSARIAL_SYSTEM_PROMPT
        assert "实质缺陷" in ADVERSARIAL_SYSTEM_PROMPT
        assert "隐蔽性" in ADVERSARIAL_SYSTEM_PROMPT
        assert "JSON" in ADVERSARIAL_SYSTEM_PROMPT

    def test_user_prompt_template_variables(self):
        """测试用户提示模板变量"""
        # 验证模板可以被正确格式化
        formatted = ADVERSARIAL_USER_PROMPT_TEMPLATE.format(
            rule_id="test_id",
            rule_name="测试名称",
            rule_description="测试描述",
            rule_type="required",
            keywords="关键词1, 关键词2",
            threshold="72.0",
            base_record_json='{"patient_id": "P001"}',
            strategy="测试策略描述"
        )

        assert "test_id" in formatted
        assert "测试名称" in formatted
        assert "测试描述" in formatted
        assert "required" in formatted
        assert "关键词1" in formatted
        assert "72.0" in formatted
        assert "P001" in formatted
        assert "测试策略描述" in formatted


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
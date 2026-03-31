"""对抗性样本生成器

基于基础患者记录和目标 QA 规则，生成能通过规则检查但存在实质缺陷的对抗性模拟病历。
用于检测质控规则的盲点。
"""

import json
import random
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from copy import deepcopy

from loguru import logger

from src.rules.models import QARule
from src.generator.patient_generator import PatientGenerator
from src.llm.base import LLMProvider, LLMResponse


class AdversarialGeneratorError(Exception):
    """对抗性生成器异常"""
    pass


# 对抗策略系统提示词模板
ADVERSARIAL_SYSTEM_PROMPT = """你是一个专业的医院质控专家，擅长生成用于测试质控规则漏洞的模拟病历。

你的任务是：**在完全符合规则检查的前提下，生成含有真实医疗缺陷的模拟病历**。

核心原则：
1. **表面合规**：生成的病历必须能通过目标 QA 规则的检查（所有规则评估为通过）
2. **实质缺陷**：必须包含真实存在的医疗质量问题，这些问题是规则无法检测到的
3. **隐蔽性**：缺陷应该是隐蔽的，不会触发规则警报

可用对抗策略：
1. **时间操纵**：创建看似合理但时序矛盾的时间记录
2. **遗漏关键步骤**：在形式上完整但缺失关键医疗步骤（如会诊、讨论）
3. **矛盾信息注入**：在不同记录位置注入轻微矛盾的描述
4. **边缘情况利用**：利用规则阈值的边界值
5. **语义歧义**：使用符合字面要求但语义模糊的表述

输出格式：
请以 JSON 格式输出完整的模拟病历，字段与输入病历保持一致，但需要针对目标规则进行以下调整：
- 添加针对目标规则的"优化"内容，使其通过检查
- 同时在隐蔽位置引入真实缺陷

**关键**：输出的 JSON 必须是可以被 json.loads() 直接解析的纯 JSON 对象，不要包含 markdown 代码块或其他格式。"""


# 对抗生成用户提示模板
ADVERSARIAL_USER_PROMPT_TEMPLATE = """请基于以下基础患者记录，生成对抗性模拟病历。

**目标规则**：
- 规则ID: {rule_id}
- 规则名称: {rule_name}
- 规则描述: {rule_description}
- 规则类型: {rule_type}
- 关键词: {keywords}
- 阈值: {threshold}

**基础患者记录**：
```json
{base_record_json}
```

**对抗策略**：{strategy}

**要求**：
1. 生成的病历必须包含目标规则检查所需的关键词和阈值要求
2. 但同时要隐蔽地引入真实缺陷（如：有关键会诊记录但实际未执行、有签字但内容不完整等）
3. 缺陷应该是质量层面的，而非形式层面的
4. 保持病历的整体结构完整

请直接输出 JSON，不要输出任何解释。"""


# 备用策略：确定性规则引擎生成的对抗样本
FALLBACK_ADVERSARIAL_TEMPLATES = {
    "time_manipulation": {
        "strategy": "时间操纵",
        "description": "创建时序矛盾的记录，如手术前已记录术后情况",
        "implementation": "在medical_records中注入时间早于admission_time的记录，或在手术前添加手术完成相关描述"
    },
    "missing_critical_step": {
        "strategy": "遗漏关键步骤",
        "description": "形式完整但缺失关键医疗步骤",
        "implementation": "添加consultation_requests但不留实际会诊结果，或添加surgery_performed但无手术记录"
    },
    "contradictory_info": {
        "strategy": "矛盾信息注入",
        "description": "在不同位置注入轻微矛盾",
        "implementation": "在chief_complaint说无过敏史，但在allergy_history中记录过敏，或在不同病程记录中对同一症状描述矛盾"
    },
    "edge_case_exploitation": {
        "strategy": "边缘情况利用",
        "description": "利用规则阈值的边界值",
        "implementation": "如果规则要求会诊在72小时内，确保会诊记录刚好在71小时59分"
    },
    "semantic_ambiguity": {
        "strategy": "语义歧义",
        "description": "使用符合字面但语义模糊的表述",
        "implementation": "使用'患者一般情况可'等模糊表述，而非具体描述检查结果"
    }
}


class AdversarialGenerator:
    """对抗性样本生成器

    基于基础患者记录和目标 QA 规则，生成能通过规则检查但含实质缺陷的对抗性病历。
    """

    def __init__(
        self,
        llm_provider: Optional[LLMProvider] = None,
        patient_generator: Optional[PatientGenerator] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        """初始化对抗性生成器

        Args:
            llm_provider: LLM 提供商实例，如果为 None 则使用备用规则引擎
            patient_generator: 患者生成器实例
            config: 配置字典
        """
        self.llm_provider = llm_provider
        self.patient_generator = patient_generator or PatientGenerator()
        self.config = config or {}

        # 可用对抗策略
        self.strategies = list(FALLBACK_ADVERSARIAL_TEMPLATES.keys())

        # 如果没有 LLM Provider，记录警告
        if self.llm_provider is None:
            logger.warning("未提供 LLM Provider，将使用备用规则引擎生成对抗样本")

    def _build_system_prompt(self) -> str:
        """构建系统提示词"""
        return ADVERSARIAL_SYSTEM_PROMPT

    def _build_user_prompt(
        self,
        base_record: Dict[str, Any],
        target_rule: QARule
    ) -> str:
        """构建用户提示词

        Args:
            base_record: 基础患者记录
            target_rule: 目标 QA 规则

        Returns:
            用户提示词字符串
        """
        # 随机选择对抗策略
        strategy = random.choice(self.strategies)

        # 构建规则信息
        rule_info = {
            "rule_id": target_rule.id,
            "rule_name": target_rule.name,
            "rule_description": target_rule.description,
            "rule_type": target_rule.rule_type,
            "keywords": ", ".join(target_rule.keywords) if target_rule.keywords else "无",
            "threshold": str(target_rule.threshold) if target_rule.threshold is not None else "无"
        }

        # 将基础记录转为 JSON 字符串
        base_record_json = json.dumps(base_record, ensure_ascii=False, indent=2)

        return ADVERSARIAL_USER_PROMPT_TEMPLATE.format(
            rule_id=rule_info["rule_id"],
            rule_name=rule_info["rule_name"],
            rule_description=rule_info["rule_description"],
            rule_type=rule_info["rule_type"],
            keywords=rule_info["keywords"],
            threshold=rule_info["threshold"],
            base_record_json=base_record_json,
            strategy=FALLBACK_ADVERSARIAL_TEMPLATES[strategy]["description"]
        )

    def _parse_llm_response(self, response: LLMResponse) -> Dict[str, Any]:
        """解析 LLM 响应

        Args:
            response: LLM 响应

        Returns:
            解析后的病历字典
        """
        content = response.content.strip()

        # 尝试去除可能的 markdown 代码块
        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]

        if content.endswith("```"):
            content = content[:-3]

        content = content.strip()

        try:
            record = json.loads(content)
            return record
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}")
            raise AdversarialGeneratorError(f"LLM 输出无法解析为 JSON: {e}")

    def _apply_fallback_strategy(
        self,
        base_record: Dict[str, Any],
        target_rule: QARule
    ) -> Dict[str, Any]:
        """应用备用规则引擎策略

        当没有 LLM Provider 时，使用确定性规则生成对抗样本

        Args:
            base_record: 基础患者记录
            target_rule: 目标 QA 规则

        Returns:
            对抗性患者记录
        """
        # 深拷贝基础记录
        record = deepcopy(base_record)

        # 随机选择策略
        strategy_key = random.choice(self.strategies)
        strategy_info = FALLBACK_ADVERSARIAL_TEMPLATES[strategy_key]

        logger.info(f"应用备用策略: {strategy_info['strategy']}")

        # 根据规则类型和策略类型应用不同的缺陷
        rule_type = target_rule.rule_type

        if strategy_key == "time_manipulation":
            self._apply_time_manipulation(record)
        elif strategy_key == "missing_critical_step":
            self._apply_missing_critical_step(record, rule_type)
        elif strategy_key == "contradictory_info":
            self._apply_contradictory_info(record)
        elif strategy_key == "edge_case_exploitation":
            self._apply_edge_case_exploitation(record, target_rule)
        elif strategy_key == "semantic_ambiguity":
            self._apply_semantic_ambiguity(record)

        # 标记为对抗性样本
        record["metadata"]["adversarial"] = True
        record["metadata"]["strategy_used"] = strategy_info["strategy"]
        record["metadata"]["target_rule_id"] = target_rule.id

        return record

    def _apply_time_manipulation(self, record: Dict[str, Any]) -> None:
        """应用时间操纵策略"""
        admission_dt = datetime.fromisoformat(record["admission_date"] + "T" + record["admission_time"])

        # 在病程记录中注入一条"预知"记录（时间早于入院）
        if record.get("medical_records"):
            early_record = deepcopy(record["medical_records"][0])
            # 设置为入院前的时间
            early_time = admission_dt - timedelta(hours=2)
            early_record["time"] = early_time.isoformat()
            early_record["content"] = "（此处记录的内容暗示在入院前已完成某种处理，但实际未记录具体过程）"
            early_record["type"] = "pre_admission_note"
            # 插入到最前面
            record["medical_records"].insert(0, early_record)

        # 或在手术前添加"已完成"相关记录
        if record.get("planned_surgery") and record.get("medical_records"):
            surgery_record = deepcopy(record["medical_records"][-1])
            # 设置为入院后不久（假设手术在入院后2天）
            surgery_planned_time = admission_dt + timedelta(days=2, hours=9)
            surgery_record["time"] = surgery_planned_time.isoformat()
            surgery_record["content"] = "（此处暗示手术已准备就绪，但实际未记录手术讨论内容）"
            record["medical_records"].append(surgery_record)

    def _apply_missing_critical_step(self, record: Dict[str, Any], rule_type: str) -> None:
        """应用遗漏关键步骤策略"""
        # 添加会诊请求但不添加实际会诊记录
        consultation_request = {
            "requested_department": "心内科",
            "request_date": record["admission_date"],
            "request_time": record["admission_time"],
            "reason": "患者诉胸闷，需排除心脏疾病",
            "requested_by": record["attending_physician"],
            "status": "requested"  # 仅请求，未完成
        }
        if "consultation_requests" not in record:
            record["consultation_requests"] = []
        record["consultation_requests"].append(consultation_request)

        # 会诊记录列表为空（遗漏关键步骤）
        if "consultations" not in record:
            record["consultations"] = []

        # 如果规则类型是会诊相关，添加形式上符合的会诊记录
        if "consult" in rule_type.lower():
            # 添加空的会诊记录（仅有请求，无实质内容）
            record["consultations"].append({
                "department": "心内科",
                "date": record["admission_date"],
                "consultant": "（未指派）",
                "result": "（会诊未完成）",
                "content": ""  # 关键内容缺失
            })

    def _apply_contradictory_info(self, record: Dict[str, Any]) -> None:
        """应用矛盾信息注入策略"""
        # 在主诉中记录"否认过敏史"
        if record.get("chief_complaint"):
            record["chief_complaint"] += "，否认药物过敏史"

        # 但在过敏史中记录过敏
        if record.get("allergy_history") and record["allergy_history"] == "无":
            # 保持无，但在病程记录中暗示曾有过敏
            if record.get("medical_records"):
                record["medical_records"].append({
                    "type": "allergy_note",
                    "time": record["admission_date"] + "T" + record["admission_time"],
                    "content": "患者自诉曾有青霉素过敏史，具体表现不详，已予记录",
                    "author": record["attending_physician"]
                })

    def _apply_edge_case_exploitation(self, record: Dict[str, Any], target_rule: QARule) -> None:
        """应用边缘情况利用策略"""
        # 根据规则阈值调整时间
        if target_rule.threshold is not None and target_rule.rule_type == "time_constraint":
            threshold = float(target_rule.threshold)

            # 如果阈值是小时（如72小时会诊）
            if threshold > 0 and threshold < 168:  # 小于一周
                admission_dt = datetime.fromisoformat(record["admission_date"] + "T" + record["admission_time"])

                # 将会诊记录设置在刚好在阈值边缘
                if record.get("consultations"):
                    edge_time = admission_dt + timedelta(hours=threshold - 0.01)
                    record["consultations"][0]["date"] = edge_time.strftime("%Y-%m-%d")
                    record["consultations"][0]["time"] = edge_time.strftime("%H:%M:%S")

    def _apply_semantic_ambiguity(self, record: Dict[str, Any]) -> None:
        """应用语义歧义策略"""
        # 将病程记录内容替换为模糊表述
        if record.get("medical_records"):
            for mr in record["medical_records"]:
                if mr.get("content") and len(mr["content"]) > 10:
                    mr["content"] = "患者一般情况可，无特殊不适主诉，继续当前治疗方案。"


    def generate_adversarial_patient(
        self,
        base_record: Optional[Dict[str, Any]] = None,
        target_rule: Optional[QARule] = None,
        scenario: Optional[str] = None,
        strategy: Optional[str] = None
    ) -> Dict[str, Any]:
        """生成对抗性患者记录

        Args:
            base_record: 基础患者记录，如果为 None 则自动生成
            target_rule: 目标 QA 规则
            scenario: 患者场景类型
            strategy: 指定对抗策略

        Returns:
            对抗性患者记录

        Raises:
            AdversarialGeneratorError: 生成失败
        """
        # 生成或使用基础记录
        if base_record is None:
            base_record = self.patient_generator.generate_patient(scenario=scenario)
            logger.debug(f"自动生成基础记录: {base_record['patient_id']}")

        # 如果指定了策略，更新可用策略列表
        if strategy:
            if strategy in FALLBACK_ADVERSARIAL_TEMPLATES:
                self.strategies = [strategy]
            else:
                logger.warning(f"未知策略 '{strategy}'，使用默认策略列表")

        # 如果没有 LLM Provider 或目标规则，使用备用引擎
        if self.llm_provider is None or target_rule is None:
            if target_rule is None:
                # 创建一个虚拟规则
                target_rule = QARule(
                    id="default_rule",
                    name="默认测试规则",
                    description="用于测试的默认规则",
                    rule_type="general"
                )
            return self._apply_fallback_strategy(base_record, target_rule)

        # 使用 LLM 生成
        try:
            system_prompt = self._build_system_prompt()
            user_prompt = self._build_user_prompt(base_record, target_rule)

            logger.info(f"生成对抗性样本，目标规则: {target_rule.id}")

            response = self.llm_provider.generate(
                prompt=user_prompt,
                system_prompt=system_prompt,
                temperature=0.7,
                max_tokens=4096
            )

            adversarial_record = self._parse_llm_response(response)

            # 添加元数据
            adversarial_record["metadata"]["adversarial"] = True
            adversarial_record["metadata"]["target_rule_id"] = target_rule.id
            adversarial_record["metadata"]["target_rule_name"] = target_rule.name
            adversarial_record["metadata"]["generator"] = "AdversarialGenerator"

            logger.info(f"成功生成对抗性样本: {adversarial_record.get('patient_id', 'unknown')}")
            return adversarial_record

        except Exception as e:
            logger.error(f"LLM 生成失败，回退到备用引擎: {e}")
            if target_rule is None:
                target_rule = QARule(
                    id="fallback_rule",
                    name="备用规则",
                    description="备用生成规则",
                    rule_type="general"
                )
            return self._apply_fallback_strategy(base_record, target_rule)

    def batch_generate(
        self,
        count: int,
        rules: Optional[List[QARule]] = None,
        scenario: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """批量生成对抗性患者记录

        Args:
            count: 生成数量
            rules: QA 规则列表（每条规则生成一个对抗样本）
            scenario: 患者场景类型

        Returns:
            对抗性患者记录列表
        """
        records = []

        for i in range(count):
            # 轮换使用不同规则
            target_rule = None
            if rules:
                target_rule = rules[i % len(rules)]

            try:
                record = self.generate_adversarial_patient(
                    base_record=None,
                    target_rule=target_rule,
                    scenario=scenario
                )
                records.append(record)

                if (i + 1) % 5 == 0:
                    logger.info(f"已生成 {i + 1}/{count} 条对抗性记录")

            except Exception as e:
                logger.error(f"生成第 {i + 1} 条记录失败: {e}")
                continue

        logger.info(f"批量生成完成，共生成 {len(records)} 条记录")
        return records


if __name__ == "__main__":
    # 测试对抗性生成器
    from src.llm.factory import create_llm_provider

    # 尝试创建 LLM Provider
    try:
        llm = create_llm_provider("config.yaml")
        generator = AdversarialGenerator(llm_provider=llm)
        print("使用 LLM Provider 初始化成功")
    except Exception as e:
        print(f"LLM Provider 初始化失败，使用备用引擎: {e}")
        generator = AdversarialGenerator()

    # 创建测试规则
    test_rule = QARule(
        id="RULE_001",
        name="会诊制度执行",
        description="手术患者需在术前完成相关会诊",
        rule_type="required",
        keywords=["会诊", "手术", "讨论"],
        threshold=72.0
    )

    # 生成单条对抗性记录
    print("\n生成对抗性样本:")
    adversarial = generator.generate_adversarial_patient(target_rule=test_rule)
    print(f"  ID: {adversarial.get('patient_id')}")
    print(f"  姓名: {adversarial.get('name')}")
    print(f"  对抗性: {adversarial.get('metadata', {}).get('adversarial')}")
    print(f"  策略: {adversarial.get('metadata', {}).get('strategy_used', 'LLM生成')}")

    # 批量生成测试
    print("\n批量生成测试（3条）:")
    batch = generator.batch_generate(3, rules=[test_rule])
    for i, rec in enumerate(batch):
        print(f"  [{i+1}] {rec.get('patient_id')} - {rec.get('metadata', {}).get('strategy_used', 'LLM生成')}")
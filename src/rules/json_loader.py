"""JSON 格式 QA 规则文件解析器"""
import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from loguru import logger

from src.rules.models import QARule, Predicate, Action


class JSONRuleLoaderError(Exception):
    """JSON 规则加载错误"""
    pass


def validate_rule_structure(rule: Dict[str, Any], rule_id: str) -> None:
    """验证规则结构的必填字段

    Args:
        rule: 规则字典
        rule_id: 规则ID（用于错误信息）

    Raises:
        JSONRuleLoaderError: 当必填字段缺失或类型错误时
    """
    required_fields = ["id", "name", "type"]
    for field in required_fields:
        if field not in rule:
            raise JSONRuleLoaderError(f"规则 [{rule_id}] 缺少必填字段: {field}")
        if not isinstance(rule[field], str):
            raise JSONRuleLoaderError(f"规则 [{rule_id}] 字段 {field} 必须为字符串类型")

    # 验证 type 字段的值是否合法
    valid_types = ["required", "time_constraint", "logic_consistency", "completeness", "custom"]
    if rule["type"] not in valid_types:
        raise JSONRuleLoaderError(
            f"规则 [{rule_id}] type 字段值不合法: {rule['type']}，"
            f"可选值: {', '.join(valid_types)}"
        )

    # 如果有 predicate 字段，验证其结构
    if "predicate" in rule:
        pred = rule["predicate"]
        if not isinstance(pred, dict):
            raise JSONRuleLoaderError(f"规则 [{rule_id}] predicate 必须为对象类型")
        if "field" not in pred:
            raise JSONRuleLoaderError(f"规则 [{rule_id}] predicate 缺少 field 字段")

    # 如果有 threshold 字段，验证其为数值类型
    if "threshold" in rule and not isinstance(rule["threshold"], (int, float)):
        raise JSONRuleLoaderError(f"规则 [{rule_id}] threshold 必须为数值类型")

    # 如果有 severity 字段，验证其为 1-5 的整数
    if "severity" in rule:
        sev = rule["severity"]
        if not isinstance(sev, int) or sev < 1 or sev > 5:
            raise JSONRuleLoaderError(
                f"规则 [{rule_id}] severity 必须为 1-5 的整数"
            )


def parse_predicate(pred_data: Optional[Dict[str, Any]]) -> Optional[Predicate]:
    """解析谓词数据为 Predicate 对象

    Args:
        pred_data: 谓词字典数据

    Returns:
        Predicate 对象或 None
    """
    if pred_data is None:
        return None

    return Predicate(
        field=pred_data.get("field", ""),
        operator=pred_data.get("operator", "equals"),
        value=pred_data.get("value"),
        description=pred_data.get("description", "")
    )


def parse_action(action_data: Optional[Dict[str, Any]]) -> Optional[Action]:
    """解析动作数据为 Action 对象

    Args:
        action_data: 动作字典数据

    Returns:
        Action 对象或 None
    """
    if action_data is None:
        return None

    return Action(
        type=action_data.get("type", "log"),
        message=action_data.get("message", ""),
        severity=action_data.get("severity", "warning")
    )


def dict_to_qa_rule(rule_dict: Dict[str, Any]) -> QARule:
    """将字典转换为 QARule 对象

    Args:
        rule_dict: 规则字典

    Returns:
        QARule 对象
    """
    return QARule(
        id=rule_dict["id"],
        name=rule_dict["name"],
        description=rule_dict.get("description", ""),
        rule_type=rule_dict["type"],
        predicate=parse_predicate(rule_dict.get("predicate")),
        threshold=rule_dict.get("threshold"),
        keywords=rule_dict.get("keywords", []),
        severity=rule_dict.get("severity", 3),
        enabled=rule_dict.get("enabled", True),
        actions=[parse_action(a) for a in rule_dict.get("actions", []) if a]
    )


def load_json_rules(filepath: str) -> List[QARule]:
    """加载 JSON 格式的 QA 规则文件

    Args:
        filepath: JSON 规则文件路径

    Returns:
        QARule 对象列表

    Raises:
        JSONRuleLoaderError: 当文件格式错误或解析失败时
    """
    path = Path(filepath)

    # 检查文件是否存在
    if not path.exists():
        raise JSONRuleLoaderError(f"规则文件不存在: {filepath}")

    # 检查文件扩展名
    if path.suffix.lower() != ".json":
        raise JSONRuleLoaderError(f"文件不是 JSON 格式: {filepath}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise JSONRuleLoaderError(f"JSON 解析失败: {e}")
    except Exception as e:
        raise JSONRuleLoaderError(f"读取文件失败: {e}")

    # 支持两种格式：1) {"rules": [...]}  2) [...]
    if isinstance(data, dict):
        if "rules" not in data:
            raise JSONRuleLoaderError(
                f"JSON 文件格式错误：期望包含 'rules' 字段，"
                f"或者直接为规则数组格式"
            )
        rules_list = data["rules"]
    elif isinstance(data, list):
        rules_list = data
    else:
        raise JSONRuleLoaderError(
            f"JSON 文件格式错误：期望为对象或数组格式"
        )

    # 验证每个规则的结构并转换为 QARule 对象
    qa_rules = []
    for idx, rule in enumerate(rules_list):
        if not isinstance(rule, dict):
            raise JSONRuleLoaderError(
                f"规则列表中第 {idx + 1} 项不是对象类型"
            )

        rule_id = rule.get("id", f"index_{idx}")
        try:
            validate_rule_structure(rule, rule_id)
            qa_rule = dict_to_qa_rule(rule)
            qa_rules.append(qa_rule)
            logger.debug(f"成功加载规则: {rule_id} - {rule.get('name', '')}")
        except JSONRuleLoaderError:
            raise
        except Exception as e:
            raise JSONRuleLoaderError(
                f"规则 [{rule_id}] 解析失败: {e}"
            )

    logger.info(f"成功加载 {len(qa_rules)} 条 QA 规则")
    return qa_rules
"""QA 规则数据模型"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class Predicate:
    """规则谓词条件"""
    field: str = ""  # 检查的字段名
    operator: str = "equals"  # 操作符: equals, not_equals, contains, greater_than, less_than, etc.
    value: Any = None  # 期望值
    description: str = ""  # 谓词描述


@dataclass
class Action:
    """规则触发时的动作"""
    type: str = "log"  # 动作类型: log, warning, error, block
    message: str = ""  # 动作消息
    severity: str = "warning"  # 严重程度: info, warning, error, critical


@dataclass
class QARule:
    """QA 规则"""
    id: str = ""  # 规则唯一标识
    name: str = ""  # 规则名称
    description: str = ""  # 规则描述
    rule_type: str = "required"  # 规则类型: required, time_constraint, logic_consistency, completeness, custom
    predicate: Optional[Predicate] = None  # 谓词条件
    threshold: Optional[float] = None  # 阈值（用于数值比较）
    keywords: List[str] = field(default_factory=list)  # 关键词列表
    severity: int = 3  # 严重程度 1-5
    enabled: bool = True  # 规则是否启用
    actions: List[Action] = field(default_factory=list)  # 触发的动作列表

    def to_dict(self) -> Dict[str, Any]:
        """将规则转换为字典

        Returns:
            规则字典
        """
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "type": self.rule_type,
            "predicate": {
                "field": self.predicate.field,
                "operator": self.predicate.operator,
                "value": self.predicate.value,
                "description": self.predicate.description,
            } if self.predicate else None,
            "threshold": self.threshold,
            "keywords": self.keywords,
            "severity": self.severity,
            "enabled": self.enabled,
            "actions": [
                {
                    "type": a.type,
                    "message": a.message,
                    "severity": a.severity,
                }
                for a in self.actions
            ],
        }

    def evaluate(self, record: Dict[str, Any]) -> bool:
        """评估记录是否满足规则

        Args:
            record: 病历记录字典

        Returns:
            规则是否通过
        """
        if not self.enabled:
            return True

        if self.predicate is None:
            return True

        field_value = record.get(self.predicate.field)

        operator = self.predicate.operator
        expected_value = self.predicate.value

        if operator == "equals":
            return field_value == expected_value
        elif operator == "not_equals":
            return field_value != expected_value
        elif operator == "contains":
            if field_value is None:
                return False
            return expected_value in str(field_value)
        elif operator == "greater_than":
            if field_value is None:
                return False
            try:
                return float(field_value) > float(expected_value)
            except (ValueError, TypeError):
                return False
        elif operator == "less_than":
            if field_value is None:
                return False
            try:
                return float(field_value) < float(expected_value)
            except (ValueError, TypeError):
                return False
        elif operator == "exists":
            return field_value is not None
        elif operator == "not_exists":
            return field_value is None
        else:
            return True
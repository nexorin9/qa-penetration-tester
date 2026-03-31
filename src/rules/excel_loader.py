"""Excel 格式 QA 规则文件解析器"""
import pandas as pd
from pathlib import Path
from typing import List, Dict, Any, Optional
from loguru import logger

from src.rules.models import QARule, Predicate, Action


class ExcelRuleLoaderError(Exception):
    """Excel 规则加载错误"""
    pass


# Excel 列名与 QARule 字段的映射（支持多种常见列名变体）
COLUMN_MAPPING = {
    "id": ["id", "规则ID", "规则编号", "编号"],
    "name": ["name", "规则名称", "名称", "规则名"],
    "description": ["description", "描述", "规则描述", "说明"],
    "type": ["type", "类型", "规则类型"],
    "predicate_field": ["predicate_field", "检查字段", "字段", "predicate.field", "检查字段名"],
    "predicate_operator": ["predicate_operator", "操作符", "运算符", "operator"],
    "predicate_value": ["predicate_value", "期望值", "值", "predicate.value"],
    "threshold": ["threshold", "阈值"],
    "keywords": ["keywords", "关键词", "关键字"],
    "severity": ["severity", "严重度", "严重程度"],
    "enabled": ["enabled", "启用", "是否启用", "状态"],
    "actions": ["actions", "动作", "触发动作"],
}


def _find_column(df: pd.DataFrame, field: str) -> Optional[str]:
    """在 DataFrame 中查找对应字段的列名

    Args:
        df: pandas DataFrame
        field: 字段名（来自 COLUMN_MAPPING 的 key）

    Returns:
        实际列名或 None
    """
    possible_names = COLUMN_MAPPING.get(field, [field])
    for col in df.columns:
        if col in possible_names:
            return col
        # 忽略空格和大小写匹配
        col_normalized = col.strip().lower()
        for possible in possible_names:
            if possible.lower() == col_normalized:
                return col
    return None


def _safe_get_cell(row: pd.Series, col: str, default: Any = None) -> Any:
    """安全获取单元格值，处理 NaN"""
    if col is None:
        return default
    val = row.get(col, default)
    if pd.isna(val):
        return default
    return val


def _parse_keywords(value: Any) -> List[str]:
    """解析关键词字段，支持逗号/分号/空格分隔"""
    if not value or pd.isna(value):
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if v]
    val_str = str(value)
    # 支持多种分隔符
    for sep in ["，", ",", "；", ";", " "]:
        if sep in val_str:
            return [v.strip() for v in val_str.split(sep) if v.strip()]
    return [val_str.strip()] if val_str.strip() else []


def _parse_predicate(row: pd.Series, df: pd.DataFrame) -> Optional[Predicate]:
    """从 DataFrame 行解析 Predicate 对象"""
    field_col = _find_column(df, "predicate_field")
    if field_col is None:
        return None

    field_val = _safe_get_cell(row, field_col)
    if not field_val or str(field_val).strip() == "":
        return None

    operator_col = _find_column(df, "predicate_operator")
    operator_val = _safe_get_cell(row, operator_col, "equals")

    value_col = _find_column(df, "predicate_value")
    value_val = _safe_get_cell(row, value_col)

    desc_col = _find_column(df, "description")
    desc_val = _safe_get_cell(row, desc_col, "")

    return Predicate(
        field=str(field_val).strip(),
        operator=str(operator_val).strip() if operator_val else "equals",
        value=value_val,
        description=str(desc_val).strip() if desc_val else ""
    )


def _parse_actions(action_str: Any) -> List[Action]:
    """解析动作字段，支持 JSON 字符串或结构化格式"""
    if not action_str or pd.isna(action_str):
        return []

    action_str_val = str(action_str).strip()
    if not action_str_val or action_str_val in ["", "[]", "{}"]:
        return []

    # 尝试 JSON 解析
    import json
    try:
        actions_data = json.loads(action_str_val)
        if isinstance(actions_data, dict):
            actions_data = [actions_data]
        if isinstance(actions_data, list):
            return [
                Action(
                    type=a.get("type", "log"),
                    message=a.get("message", ""),
                    severity=a.get("severity", "warning")
                )
                for a in actions_data
            ]
    except (json.JSONDecodeError, TypeError):
        pass

    # 简单格式: type:message:severity
    if ":" in action_str_val:
        parts = action_str_val.split(":")
        if len(parts) >= 1:
            return [Action(
                type=parts[0].strip(),
                message=parts[1].strip() if len(parts) > 1 else "",
                severity=parts[2].strip() if len(parts) > 2 else "warning"
            )]

    return []


def _infer_type_from_content(row: pd.Series, df: pd.DataFrame) -> str:
    """根据内容推断规则类型"""
    desc_col = _find_column(df, "description")
    desc_val = _safe_get_cell(row, desc_col, "")

    desc_str = str(desc_val).lower()

    if "必填" in desc_str or "必须" in desc_str or "required" in desc_str:
        return "required"
    elif "时间" in desc_str or "时效" in desc_str or "time" in desc_str:
        return "time_constraint"
    elif "逻辑" in desc_str or "一致" in desc_str or "logic" in desc_str:
        return "logic_consistency"
    elif "完整" in desc_str or " completeness" in desc_str:
        return "completeness"
    else:
        return "custom"


def _validate_and_create_rule(row: pd.Series, df: pd.DataFrame, row_idx: int) -> Optional[QARule]:
    """验证并创建 QARule 对象

    Args:
        row: DataFrame 行
        df: 完整 DataFrame（用于列查找）
        row_idx: 行索引（用于错误信息）

    Returns:
        QARule 对象或 None（如果行无效）
    """
    # 查找必填列
    id_col = _find_column(df, "id")
    name_col = _find_column(df, "name")

    if id_col is None and name_col is None:
        return None

    rule_id = str(_safe_get_cell(row, id_col, f"excel_rule_{row_idx}")).strip()
    name_val = _safe_get_cell(row, name_col, f"规则_{row_idx}")

    # 查找 type 列
    type_col = _find_column(df, "type")
    type_val = _safe_get_cell(row, type_col)

    if type_val is None or str(type_val).strip() == "":
        type_val = _infer_type_from_content(row, df)
    else:
        type_val = str(type_val).strip()
        valid_types = ["required", "time_constraint", "logic_consistency", "completeness", "custom"]
        if type_val not in valid_types:
            type_val = _infer_type_from_content(row, df)

    # 解析 predicate
    predicate = _parse_predicate(row, df)

    # 解析 threshold
    threshold_col = _find_column(df, "threshold")
    threshold_val = _safe_get_cell(row, threshold_col)
    if threshold_val is not None and not pd.isna(threshold_val):
        try:
            threshold_val = float(threshold_val)
        except (ValueError, TypeError):
            threshold_val = None
    else:
        threshold_val = None

    # 解析 keywords
    keywords_col = _find_column(df, "keywords")
    keywords_val = _safe_get_cell(row, keywords_col)
    keywords = _parse_keywords(keywords_val)

    # 解析 severity
    severity_col = _find_column(df, "severity")
    severity_val = _safe_get_cell(row, severity_col, 3)
    try:
        severity_val = int(severity_val) if not pd.isna(severity_val) else 3
        severity_val = max(1, min(5, severity_val))
    except (ValueError, TypeError):
        severity_val = 3

    # 解析 enabled
    enabled_col = _find_column(df, "enabled")
    enabled_val = _safe_get_cell(row, enabled_col, True)
    if isinstance(enabled_val, bool):
        enabled_val = enabled_val
    elif isinstance(enabled_val, str):
        enabled_val = enabled_val.lower() in ["true", "是", "启用", "1", "yes"]
    else:
        enabled_val = bool(enabled_val)

    # 解析 actions
    actions_col = _find_column(df, "actions")
    actions_val = _safe_get_cell(row, actions_col)
    actions = _parse_actions(actions_val)

    # 解析 description
    desc_col = _find_column(df, "description")
    desc_val = _safe_get_cell(row, desc_col, "")

    return QARule(
        id=rule_id,
        name=str(name_val).strip(),
        description=str(desc_val).strip() if desc_val else "",
        rule_type=type_val,
        predicate=predicate,
        threshold=threshold_val,
        keywords=keywords,
        severity=severity_val,
        enabled=enabled_val,
        actions=actions
    )


def load_excel_rules(filepath: str, sheet: Optional[Any] = None) -> List[QARule]:
    """加载 Excel 格式的 QA 规则文件

    支持多 Sheet 合并，自动识别表头行，处理常见的 Excel 格式变异。

    Args:
        filepath: Excel 规则文件路径
        sheet: 指定 Sheet 名称或索引，None 表示所有 Sheet

    Returns:
        QARule 对象列表

    Raises:
        ExcelRuleLoaderError: 当文件格式错误或解析失败时
    """
    path = Path(filepath)

    # 检查文件是否存在
    if not path.exists():
        raise ExcelRuleLoaderError(f"规则文件不存在: {filepath}")

    # 检查文件扩展名
    if path.suffix.lower() not in [".xlsx", ".xls"]:
        raise ExcelRuleLoaderError(f"文件不是 Excel 格式: {filepath}")

    try:
        # 读取 Excel 文件，尝试自动识别表头
        # header=0 表示第一行作为表头，dtype=str 将所有单元格作为字符串读取
        if sheet is not None:
            if isinstance(sheet, int):
                df = pd.read_excel(path, sheet_name=sheet, header=0, dtype=str)
            else:
                df = pd.read_excel(path, sheet_name=sheet, header=0, dtype=str)
        else:
            # 读取所有 Sheet
            all_dfs = pd.read_excel(path, sheet_name=None, header=0, dtype=str)
            if not all_dfs:
                raise ExcelRuleLoaderError(f"Excel 文件中未找到任何 Sheet: {filepath}")
            # 合并所有 Sheet
            df = pd.concat(all_dfs.values(), ignore_index=True)

    except Exception as e:
        if "ExcelRuleLoaderError" in str(type(e)):
            raise
        raise ExcelRuleLoaderError(f"读取 Excel 文件失败: {e}")

    if df.empty:
        raise ExcelRuleLoaderError(f"Excel 文件为空或无有效数据: {filepath}")

    # 清理列名（去除首尾空格）
    df.columns = [str(col).strip() if col else f"col_{i}" for i, col in enumerate(df.columns)]

    # 过滤空行（id 和 name 都为空的行）
    id_col = _find_column(df, "id")
    name_col = _find_column(df, "name")

    valid_rows = []
    for idx, row in df.iterrows():
        rule_id = _safe_get_cell(row, id_col)
        rule_name = _safe_get_cell(row, name_col)
        if rule_id or rule_name:
            valid_rows.append((idx, row))

    if not valid_rows:
        raise ExcelRuleLoaderError(f"Excel 文件中未找到有效的规则数据: {filepath}")

    # 解析每行规则
    qa_rules = []
    skipped = 0

    for row_idx, row in valid_rows:
        try:
            qa_rule = _validate_and_create_rule(row, df, row_idx)
            if qa_rule is not None:
                qa_rules.append(qa_rule)
                logger.debug(f"成功加载规则: {qa_rule.id} - {qa_rule.name}")
            else:
                skipped += 1
        except Exception as e:
            skipped += 1
            logger.warning(f"跳过第 {row_idx + 2} 行规则，解析失败: {e}")

    if not qa_rules:
        raise ExcelRuleLoaderError(f"未能从 Excel 文件中解析出任何有效规则: {filepath}")

    logger.info(f"成功从 Excel 加载 {len(qa_rules)} 条 QA 规则（跳过 {skipped} 条无效规则）")
    return qa_rules

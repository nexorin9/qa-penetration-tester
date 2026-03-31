"""规则解析器单元测试"""
import json
import tempfile
import os
from pathlib import Path
from typing import List

import pandas as pd
import pytest

from src.rules.json_loader import (
    load_json_rules,
    JSONRuleLoaderError,
    validate_rule_structure,
    dict_to_qa_rule,
    parse_predicate,
    parse_action,
)
from src.rules.excel_loader import (
    load_excel_rules,
    ExcelRuleLoaderError,
    _find_column,
    _safe_get_cell,
    _parse_keywords,
)
from src.rules.models import QARule, Predicate, Action


# ============ JSON 规则解析测试 ============

class TestJSONRuleLoader:
    """JSON 规则加载器测试"""

    def test_load_valid_json_rules_with_rules_field(self):
        """测试加载标准格式 {"rules": [...]} 的 JSON 文件"""
        rules_data = {
            "rules": [
                {
                    "id": "rule_001",
                    "name": "测试规则1",
                    "type": "required",
                    "description": "测试规则描述",
                    "predicate": {
                        "field": "diagnosis",
                        "operator": "exists",
                        "value": None
                    },
                    "severity": 3,
                    "enabled": True
                },
                {
                    "id": "rule_002",
                    "name": "测试规则2",
                    "type": "time_constraint",
                    "description": "时间约束规则",
                    "predicate": {
                        "field": "admission_time",
                        "operator": "greater_than",
                        "value": "2024-01-01"
                    },
                    "threshold": 24.0,
                    "keywords": ["急诊", "抢救"],
                    "severity": 5
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            rules = load_json_rules(temp_path)
            assert len(rules) == 2
            assert rules[0].id == "rule_001"
            assert rules[0].name == "测试规则1"
            assert rules[0].rule_type == "required"
            assert rules[0].severity == 3
            assert rules[1].id == "rule_002"
            assert rules[1].rule_type == "time_constraint"
            assert rules[1].threshold == 24.0
            assert rules[1].keywords == ["急诊", "抢救"]
        finally:
            os.unlink(temp_path)

    def test_load_valid_json_rules_array_format(self):
        """测试加载直接数组格式的 JSON 文件"""
        rules_data = [
            {
                "id": "array_rule_001",
                "name": "数组格式规则",
                "type": "completeness",
                "description": "完整性检查",
                "predicate": {
                    "field": "chief_complaint",
                    "operator": "not_exists",
                    "value": None
                }
            }
        ]

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            rules = load_json_rules(temp_path)
            assert len(rules) == 1
            assert rules[0].id == "array_rule_001"
            assert rules[0].rule_type == "completeness"
        finally:
            os.unlink(temp_path)

    def test_load_json_file_not_exists(self):
        """测试加载不存在的 JSON 文件"""
        with pytest.raises(JSONRuleLoaderError) as exc_info:
            load_json_rules("/nonexistent/path/rules.json")
        assert "不存在" in str(exc_info.value)

    def test_load_invalid_json_format(self):
        """测试加载格式错误的 JSON 文件（无效 JSON）"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            f.write("{ invalid json content }")
            temp_path = f.name

        try:
            with pytest.raises(JSONRuleLoaderError) as exc_info:
                load_json_rules(temp_path)
            assert "JSON 解析失败" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_json_missing_required_fields(self):
        """测试加载缺少必填字段的 JSON 文件"""
        rules_data = {
            "rules": [
                {
                    "id": "incomplete_rule",
                    "name": "不完整规则"
                    # 缺少 "type" 字段
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            with pytest.raises(JSONRuleLoaderError) as exc_info:
                load_json_rules(temp_path)
            assert "缺少必填字段" in str(exc_info.value)
            assert "type" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_json_invalid_rule_type(self):
        """测试加载包含非法 type 值的 JSON 文件"""
        rules_data = {
            "rules": [
                {
                    "id": "invalid_type_rule",
                    "name": "非法类型规则",
                    "type": "invalid_type"
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            with pytest.raises(JSONRuleLoaderError) as exc_info:
                load_json_rules(temp_path)
            assert "type 字段值不合法" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_json_invalid_severity(self):
        """测试加载包含非法 severity 值的 JSON 文件"""
        rules_data = {
            "rules": [
                {
                    "id": "bad_severity_rule",
                    "name": "非法严重度规则",
                    "type": "required",
                    "severity": 10  # 超出 1-5 范围
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            with pytest.raises(JSONRuleLoaderError) as exc_info:
                load_json_rules(temp_path)
            assert "severity" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_json_empty_rules_array(self):
        """测试加载空规则数组"""
        rules_data = {"rules": []}

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            rules = load_json_rules(temp_path)
            assert len(rules) == 0
        finally:
            os.unlink(temp_path)

    def test_load_json_wrong_format_missing_rules_field(self):
        """测试加载缺少 rules 字段的 JSON 对象"""
        rules_data = {"something_else": []}

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            with pytest.raises(JSONRuleLoaderError) as exc_info:
                load_json_rules(temp_path)
            assert "期望包含 'rules' 字段" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_json_with_actions(self):
        """测试加载包含 actions 的规则"""
        rules_data = {
            "rules": [
                {
                    "id": "action_rule",
                    "name": "带动作规则",
                    "type": "required",
                    "actions": [
                        {
                            "type": "warning",
                            "message": "检测到违规",
                            "severity": "error"
                        },
                        {
                            "type": "log",
                            "message": "记录日志",
                            "severity": "info"
                        }
                    ]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            rules = load_json_rules(temp_path)
            assert len(rules) == 1
            assert len(rules[0].actions) == 2
            assert rules[0].actions[0].type == "warning"
            assert rules[0].actions[0].message == "检测到违规"
            assert rules[0].actions[1].type == "log"
        finally:
            os.unlink(temp_path)

    def test_load_json_with_keywords(self):
        """测试加载包含 keywords 的规则"""
        rules_data = {
            "rules": [
                {
                    "id": "keyword_rule",
                    "name": "关键词规则",
                    "type": "required",
                    "keywords": ["手术", "麻醉", "切口"]
                }
            ]
        }

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(rules_data, f)
            temp_path = f.name

        try:
            rules = load_json_rules(temp_path)
            assert rules[0].keywords == ["手术", "麻醉", "切口"]
        finally:
            os.unlink(temp_path)


class TestJSONRuleModelEvaluate:
    """JSON 规则模型 evaluate() 方法测试"""

    def test_evaluate_equals_operator(self):
        """测试 equals 操作符"""
        rule = QARule(
            id="eq_rule",
            name="相等测试",
            rule_type="required",
            predicate=Predicate(field="gender", operator="equals", value="男")
        )
        assert rule.evaluate({"gender": "男"}) is True
        assert rule.evaluate({"gender": "女"}) is False

    def test_evaluate_not_equals_operator(self):
        """测试 not_equals 操作符"""
        rule = QARule(
            id="neq_rule",
            name="不等测试",
            rule_type="required",
            predicate=Predicate(field="gender", operator="not_equals", value="男")
        )
        assert rule.evaluate({"gender": "女"}) is True
        assert rule.evaluate({"gender": "男"}) is False

    def test_evaluate_contains_operator(self):
        """测试 contains 操作符"""
        rule = QARule(
            id="contains_rule",
            name="包含测试",
            rule_type="required",
            predicate=Predicate(field="diagnosis", operator="contains", value="肺炎")
        )
        assert rule.evaluate({"diagnosis": "病毒性肺炎"}) is True
        assert rule.evaluate({"diagnosis": "支气管炎"}) is False
        assert rule.evaluate({"diagnosis": None}) is False

    def test_evaluate_greater_than_operator(self):
        """测试 greater_than 操作符"""
        rule = QARule(
            id="gt_rule",
            name="大于测试",
            rule_type="time_constraint",
            predicate=Predicate(field="age", operator="greater_than", value=18)
        )
        assert rule.evaluate({"age": 20}) is True
        assert rule.evaluate({"age": 18}) is False
        assert rule.evaluate({"age": "invalid"}) is False

    def test_evaluate_less_than_operator(self):
        """测试 less_than 操作符"""
        rule = QARule(
            id="lt_rule",
            name="小于测试",
            rule_type="time_constraint",
            predicate=Predicate(field="stay_days", operator="less_than", value=7)
        )
        assert rule.evaluate({"stay_days": 5}) is True
        assert rule.evaluate({"stay_days": 7}) is False
        assert rule.evaluate({"stay_days": 10}) is False

    def test_evaluate_exists_operator(self):
        """测试 exists 操作符"""
        rule = QARule(
            id="exists_rule",
            name="存在测试",
            rule_type="required",
            predicate=Predicate(field="allergy_history", operator="exists", value=None)
        )
        assert rule.evaluate({"allergy_history": "无"}) is True
        assert rule.evaluate({}) is False

    def test_evaluate_not_exists_operator(self):
        """测试 not_exists 操作符"""
        rule = QARule(
            id="not_exists_rule",
            name="不存在测试",
            rule_type="required",
            predicate=Predicate(field="discharge_time", operator="not_exists", value=None)
        )
        assert rule.evaluate({"discharge_time": None}) is True
        assert rule.evaluate({"discharge_time": "2024-01-01"}) is False

    def test_evaluate_disabled_rule(self):
        """测试禁用的规则始终返回 True"""
        rule = QARule(
            id="disabled_rule",
            name="禁用规则",
            rule_type="required",
            enabled=False,
            predicate=Predicate(field="test", operator="equals", value="value")
        )
        assert rule.evaluate({"test": "other"}) is True
        assert rule.evaluate({"test": "value"}) is True

    def test_evaluate_rule_without_predicate(self):
        """测试没有 predicate 的规则始终返回 True"""
        rule = QARule(
            id="no_predicate_rule",
            name="无谓词规则",
            rule_type="custom"
        )
        assert rule.evaluate({"any_field": "any_value"}) is True

    def test_evaluate_to_dict(self):
        """测试 to_dict() 序列化"""
        rule = QARule(
            id="serialize_rule",
            name="序列化测试",
            description="测试描述",
            rule_type="required",
            predicate=Predicate(field="field1", operator="equals", value="val1"),
            threshold=10.5,
            keywords=["kw1", "kw2"],
            severity=4,
            enabled=True,
            actions=[Action(type="log", message="test", severity="info")]
        )
        d = rule.to_dict()
        assert d["id"] == "serialize_rule"
        assert d["name"] == "序列化测试"
        assert d["type"] == "required"
        assert d["predicate"]["field"] == "field1"
        assert d["threshold"] == 10.5
        assert d["keywords"] == ["kw1", "kw2"]
        assert d["severity"] == 4
        assert len(d["actions"]) == 1


# ============ Excel 规则解析测试 ============

class TestExcelRuleLoader:
    """Excel 规则加载器测试"""

    def test_load_valid_excel_single_sheet(self):
        """测试加载单 Sheet 的 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "single_sheet.xlsx"

            # 创建测试数据
            df = pd.DataFrame({
                "规则ID": ["excel_rule_001", "excel_rule_002"],
                "规则名称": ["Excel规则1", "Excel规则2"],
                "规则类型": ["required", "time_constraint"],
                "描述": ["测试描述1", "测试描述2"],
                "检查字段": ["diagnosis", "admission_time"],
                "操作符": ["exists", "greater_than"],
                "期望值": [None, "2024-01-01"],
                "严重度": [3, 5],
                "关键词": ["检查,治疗", "手术;麻醉"]
            })
            df.to_excel(excel_path, sheet_name="规则", index=False)

            rules = load_excel_rules(str(excel_path), sheet="规则")
            assert len(rules) == 2
            assert rules[0].id == "excel_rule_001"
            assert rules[0].name == "Excel规则1"
            assert rules[0].rule_type == "required"
            # 第一行用逗号分隔，第二行用分号分隔
            assert rules[0].keywords == ["检查", "治疗"]
            assert rules[1].keywords == ["手术", "麻醉"]

    def test_load_excel_file_not_exists(self):
        """测试加载不存在的 Excel 文件"""
        with pytest.raises(ExcelRuleLoaderError) as exc_info:
            load_excel_rules("/nonexistent/path/rules.xlsx")
        assert "不存在" in str(exc_info.value)

    def test_load_excel_wrong_format(self):
        """测试加载非 Excel 格式文件"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("not an excel file")
            temp_path = f.name

        try:
            with pytest.raises(ExcelRuleLoaderError) as exc_info:
                load_excel_rules(temp_path)
            assert "不是 Excel 格式" in str(exc_info.value)
        finally:
            os.unlink(temp_path)

    def test_load_excel_with_chinese_column_names(self):
        """测试加载带中文列名的 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "chinese_columns.xlsx"

            df = pd.DataFrame({
                "规则编号": ["cn_rule_001"],
                "名称": ["中文列名规则"],
                "类型": ["completeness"],
                "说明": ["这是一条测试规则"],
                "检查字段名": ["chief_complaint"],
                "运算符": ["not_exists"],
                "值": [None],
                "严重程度": [4]
            })
            df.to_excel(excel_path, sheet_name="规则表", index=False)

            rules = load_excel_rules(str(excel_path), sheet="规则表")
            assert len(rules) == 1
            assert rules[0].id == "cn_rule_001"
            assert rules[0].name == "中文列名规则"
            assert rules[0].rule_type == "completeness"

    def test_load_excel_multi_sheet(self):
        """测试加载多 Sheet 的 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "multi_sheet.xlsx"

            # Sheet1
            df1 = pd.DataFrame({
                "规则ID": ["multi_001"],
                "规则名称": ["多Sheet规则1"],
                "规则类型": ["required"]
            })

            # Sheet2
            df2 = pd.DataFrame({
                "规则ID": ["multi_002"],
                "规则名称": ["多Sheet规则2"],
                "规则类型": ["time_constraint"]
            })

            with pd.ExcelWriter(excel_path) as writer:
                df1.to_excel(writer, sheet_name="Sheet1", index=False)
                df2.to_excel(writer, sheet_name="Sheet2", index=False)

            # 不指定 sheet 时应合并所有 Sheet
            rules = load_excel_rules(str(excel_path))
            assert len(rules) == 2

    def test_load_excel_with_special_characters(self):
        """测试加载包含特殊字符的 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "special_chars.xlsx"

            df = pd.DataFrame({
                "规则ID": ["special_001"],
                "规则名称": ["特殊字符规则<script>"],
                "规则类型": ["required"],
                "描述": ["包含 emoji 🚑 和特殊符号 &<>'\""],
                "关键词": ["中药,西药,胶囊,片剂"]  # 使用逗号分隔以便解析
            })
            df.to_excel(excel_path, index=False)

            rules = load_excel_rules(str(excel_path))
            assert len(rules) == 1
            assert "<script>" in rules[0].name
            assert rules[0].keywords == ["中药", "西药", "胶囊", "片剂"]

    def test_load_excel_empty_file(self):
        """测试加载空 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "empty.xlsx"

            # 创建只有列头没有数据的 Excel
            df = pd.DataFrame(columns=["规则ID", "规则名称", "规则类型"])
            df.to_excel(excel_path, index=False)

            with pytest.raises(ExcelRuleLoaderError) as exc_info:
                load_excel_rules(str(excel_path))
            assert "未找到有效的规则数据" in str(exc_info.value) or "无有效数据" in str(exc_info.value)

    def test_load_excel_no_matching_columns(self):
        """测试加载没有匹配列的 Excel 文件（无有效规则数据）"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "no_match.xlsx"

            df = pd.DataFrame({
                "Col1": ["val1"],
                "Col2": ["val2"]
            })
            df.to_excel(excel_path, index=False)

            # 没有匹配的规则列时，应该抛出异常
            with pytest.raises(ExcelRuleLoaderError) as exc_info:
                load_excel_rules(str(excel_path))
            assert "未找到有效的规则数据" in str(exc_info.value)

    def test_load_excel_with_nan_values(self):
        """测试加载包含 NaN 值的 Excel 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = Path(tmpdir) / "nan_values.xlsx"

            df = pd.DataFrame({
                "规则ID": ["nan_rule_001", "nan_rule_002", None],
                "规则名称": ["有效规则", None, "第三个规则"],
                "规则类型": ["required", "time_constraint", "completeness"]
            })
            df.to_excel(excel_path, index=False)

            rules = load_excel_rules(str(excel_path))
            # 应该能处理 NaN 值，只加载有效的规则
            assert len(rules) >= 1


class TestHelperFunctions:
    """辅助函数测试"""

    def test_find_column(self):
        """测试 _find_column 列名查找"""
        df = pd.DataFrame(columns=["规则ID", "规则名称", "描述"])

        assert _find_column(df, "id") == "规则ID"
        assert _find_column(df, "name") == "规则名称"
        assert _find_column(df, "description") == "描述"
        assert _find_column(df, "nonexistent") is None

    def test_find_column_case_insensitive(self):
        """测试 _find_column 大小写不敏感匹配（针对中文列名变体）"""
        df = pd.DataFrame(columns=["规则编号", "名称", "描述"])

        assert _find_column(df, "id") == "规则编号"
        assert _find_column(df, "name") == "名称"
        assert _find_column(df, "description") == "描述"

    def test_safe_get_cell(self):
        """测试 _safe_get_cell 安全获取单元格"""
        import pandas as pd
        row = pd.Series({"col1": "value1", "col2": None, "col3": float("nan")})

        assert _safe_get_cell(row, "col1") == "value1"
        assert _safe_get_cell(row, "col2") is None
        assert _safe_get_cell(row, "col2", "default") == "default"
        assert _safe_get_cell(row, "col3") is None
        assert _safe_get_cell(row, "nonexistent", "default") == "default"

    def test_parse_keywords_various_separators(self):
        """测试 _parse_keywords 多种分隔符"""
        # 逗号分隔
        assert _parse_keywords("关键词1,关键词2,关键词3") == ["关键词1", "关键词2", "关键词3"]
        # 中文逗号分隔
        assert _parse_keywords("关键词1，关键词2") == ["关键词1", "关键词2"]
        # 分号分隔
        assert _parse_keywords("关键词1;关键词2") == ["关键词1", "关键词2"]
        # 中文分号分隔
        assert _parse_keywords("关键词1；关键词2") == ["关键词1", "关键词2"]
        # 空格分隔
        assert _parse_keywords("关键词1 关键词2") == ["关键词1", "关键词2"]
        # 单个关键词
        assert _parse_keywords("单个关键词") == ["单个关键词"]
        # 混合分隔符（第一个匹配的分隔符生效）
        # 对于 "词1,词2;词3"，按逗号分隔为 ["词1", "词2;词3"]
        result = _parse_keywords("词1,词2;词3")
        assert result[0] == "词1"
        assert result[1] == "词2;词3"
        # 空值
        assert _parse_keywords("") == []
        assert _parse_keywords(None) == []
        assert _parse_keywords(float("nan")) == []


class TestRulePriority:
    """规则优先级测试"""

    def test_rule_severity_levels(self):
        """测试规则严重度级别"""
        severities = [1, 2, 3, 4, 5]
        for sev in severities:
            rule = QARule(
                id=f"sev_{sev}",
                name=f"严重度{sev}规则",
                rule_type="required",
                severity=sev
            )
            assert rule.severity == sev

    def test_rule_types(self):
        """测试不同规则类型"""
        rule_types = ["required", "time_constraint", "logic_consistency", "completeness", "custom"]
        for rt in rule_types:
            rule = QARule(
                id=f"type_{rt}",
                name=f"{rt}规则",
                rule_type=rt
            )
            assert rule.rule_type == rt

    def test_enabled_flag(self):
        """测试启用/禁用标志"""
        rule_enabled = QARule(id="enabled", name="启用规则", rule_type="required", enabled=True)
        rule_disabled = QARule(id="disabled", name="禁用规则", rule_type="required", enabled=False)

        assert rule_enabled.enabled is True
        assert rule_disabled.enabled is False
        assert rule_enabled.evaluate({"any": "data"}) is True
        assert rule_disabled.evaluate({"any": "data"}) is True  # 禁用规则始终返回 True

# QA 渗透测试器

**QA System Penetration Test Engine v2**

读取医院 QA 质控规则集，生成能通过规则检查但存在实质缺陷的对抗性模拟病历，检测质控规则盲点，输出弱点报告和改进建议。

## 功能特性

- 支持 JSON/Excel 格式的 QA 规则文件解析
- 基于 LLM 生成对抗性模拟病历样本
- 自动化弱点检测与严重度评估
- HTML/JSON 双格式报告输出

## 适用场景

- 帮助信息科主动发现质控规则漏洞
- 飞检/等级评审前的自检工具
- 质控规则有效性验证

## 安装

```bash
pip install -r requirements.txt
```

## 配置

1. 复制 `.env.example` 为 `.env`
2. 填写您的 API 密钥：
   - `OPENAI_API_KEY` - OpenAI API 密钥
   - `ANTHROPIC_API_KEY` - Anthropic API 密钥

## 使用方法

### 基本用法

```bash
python main.py --rules data/sample_rules.json --format json --count 5 --report all
```

### 参数说明

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--rules` | 规则文件路径 (JSON 或 Excel) | 必填 |
| `--format` | 规则文件格式 (json/excel)，可自动判断 | 自动 |
| `--output` | 输出目录路径 | ./output |
| `--model` | LLM 模型名称 (如 gpt-4o、claude-sonnet-4-20250514) | config.yaml 配置 |
| `--count` | 生成对抗样本数量 | 10 |
| `--report` | 报告格式: html/json/all | all |
| `--config` | 配置文件路径 | config.yaml |
| `--verbose` | 输出详细日志 | False |

### 示例

```bash
# 使用 JSON 规则文件生成 5 个对抗样本
python main.py --rules data/sample_rules.json --format json --count 5 --report all

# 使用 Excel 规则文件
python main.py --rules data/sample_rules.xlsx --format excel --count 10 --report html

# 使用 Claude 模型并启用详细日志
python main.py --rules data/sample_rules.json --model claude-sonnet-4-20250514 --verbose --report all

# 指定输出目录
python main.py --rules data/sample_rules.json --output ./my_reports --count 20
```

## 输出说明

报告文件保存在指定的输出目录（默认 `./output/`），包含以下文件：

### HTML 报告 (`qa_weakness_report.html`)

- **弱点概览统计**：规则总数、检测到的弱点数量、高风险规则占比
- **弱点明细表**：可按规则 ID、严重度、弱点类型排序和筛选
- **对抗性样本示例**：展示通过规则检查但存在实质缺陷的病历片段
- **修复建议**：针对每个规则弱点给出具体的改进建议
- **ECharts 可视化图表**：
  - 弱点分布饼图（按弱点类型分类）
  - 严重度柱状图（规则 ID 与严重度对照）
  - 规则覆盖率热力图

### JSON 报告 (`qa_weakness_report.json`)

结构化输出，包含完整的弱点元数据：

```json
{
  "weaknesses": [
    {
      "rule_id": "R001",
      "rule_name": "会诊制度执行",
      "weakness_type": "遗漏关键步骤",
      "severity": 8,
      "description": "规则未检查会诊完成后的追踪记录",
      "sample_excerpt": "...",
      "suggestion": "建议增加会诊追踪检查项"
    }
  ],
  "records": [...],
  "metadata": {
    "rules_file": "data/sample_rules.json",
    "rules_count": 15,
    "sample_count": 10,
    "model": "gpt-4o",
    "provider": "openai",
    "generated_at": "2026-03-31T16:00:00"
  }
}
```

**JSON 字段说明**：

| 字段 | 说明 |
|------|------|
| `weaknesses` | 弱点列表，每项包含规则 ID、类型、严重度、描述、建议 |
| `records` | 生成的对抗性样本完整记录 |
| `metadata` | 报告元信息，包括输入文件、模型、时间戳等 |

## 示例数据

项目提供了示例数据用于快速体验：

### 示例规则文件 (`data/sample_rules.json`)

包含 15 条常见医院质控规则，涵盖：

| 规则类型 | 示例规则 |
|---------|---------|
| 病历书写时效 | 入院记录 24 小时内完成 |
| 会诊制度 | 疑难病例 48 小时内会诊 |
| 手术安全 | 术前小结规范完成 |
| 知情同意 | 手术知情同意书签署完整 |
| 诊断依据 | 主要诊断依据记录完整 |

### 患者模板 (`data/sample_patient_template.yaml`)

包含 5 种典型入院场景：

| 场景 | 说明 |
|------|------|
| 普外手术 | 阑尾炎/胆囊切除等常规手术 |
| 骨科手术 | 骨折内固定/关节置换 |
| 心内科住院 | 冠心病/心律失常保守治疗 |
| 产科分娩 | 顺产/剖宫产 |
| ICU 转入 | 多器官功能障碍转入 |

### 使用示例数据运行

```bash
# 使用示例数据生成 5 个对抗样本
python main.py --rules data/sample_rules.json --count 5 --report all

# 查看生成的报告
ls -la output/
```

### 自定义规则文件格式

**JSON 格式**：

```json
{
  "rules": [
    {
      "id": "R001",
      "name": "规则名称",
      "type": "required|time|logic",
      "description": "规则描述",
      "predicate": {
        "field": "consultation_record",
        "operator": "exists",
        "value": true
      },
      "threshold": 1,
      "severity": 5
    }
  ]
}
```

**Excel 格式**：支持多 sheet，第一行为表头，列为规则字段名（id、name、type、description、predicate、threshold、severity）

## 项目结构

```
qa-penetration-tester/
├── data/                    # 数据目录
├── src/
│   ├── engine/              # 评估引擎
│   ├── generator/           # 样本生成器
│   ├── llm/                 # LLM 客户端
│   ├── reports/             # 报告生成器
│   └── rules/               # 规则解析器
├── tests/                   # 单元测试
├── main.py                  # CLI 入口
├── config.yaml               # 配置文件
└── requirements.txt          # 依赖清单
```

## 常见问题

### Q: 运行时报错 `API 密钥未配置`
**A**: 请将 `.env.example` 复制为 `.env`，并填入您的 API 密钥。如果不想使用 LLM 生成，程序会自动降级到备用规则引擎。

### Q: 如何生成 Excel 格式的规则文件？
**A**: 在 Excel 中按以下表头创建规则表：id、name、type、description、predicate、threshold、severity，保存为 `.xlsx` 格式即可。

### Q: 生成的对抗样本是否真实？
**A**: 所有生成的病历样本均为**模拟数据**，仅用于测试质控规则的有效性，不可用于真实诊疗活动。

### Q: 没有 API 密钥能否运行？
**A**: 可以运行，程序会自动降级到备用规则引擎，生成基于规则的对抗样本（不调用 LLM），但生成质量会降低。

### Q: 报告输出的目录在哪里？
**A**: 默认输出到 `./output/` 目录，可通过 `--output` 参数指定其他路径。

### Q: 如何调整生成样本的数量？
**A**: 使用 `--count` 参数指定数量，如 `--count 20` 生成 20 个样本。

---

## 免责声明

本工具仅用于**合规验证与自检目的**。生成的对抗性样本为**模拟数据**，不可用于真实诊疗活动。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
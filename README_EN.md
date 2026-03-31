# QA Penetration Tester

**QA System Penetration Test Engine v2**

Reads hospital QA quality control rule sets, generates adversarial simulated medical records that pass rule checks but contain substantive defects, detects quality control rule blind spots, and outputs weakness reports with improvement suggestions.

## Features

- Support for JSON/Excel format QA rule file parsing
- LLM-based adversarial simulated medical record sample generation
- Automated weakness detection and severity assessment
- HTML/JSON dual-format report output

## Use Cases

- Help the IT department proactively discover quality control rule vulnerabilities
- Pre-flight inspection/grade review self-inspection tool
- Quality control rule effectiveness validation

## Installation

```bash
pip install -r requirements.txt
```

## Configuration

1. Copy `.env.example` to `.env`
2. Fill in your API keys:
   - `OPENAI_API_KEY` - OpenAI API key
   - `ANTHROPIC_API_KEY` - Anthropic API key

## Usage

### Basic Usage

```bash
python main.py --rules data/sample_rules.json --format json --count 5 --report all
```

### Parameter Reference

| Parameter | Description | Default |
|-----------|-------------|---------|
| `--rules` | Rule file path (JSON or Excel) | Required |
| `--format` | Rule file format (json/excel), auto-detected | Auto |
| `--output` | Output directory path | ./output |
| `--model` | LLM model name (e.g., gpt-4o, claude-sonnet-4-20250514) | config.yaml |
| `--count` | Number of adversarial samples to generate | 10 |
| `--report` | Report format: html/json/all | all |
| `--config` | Config file path | config.yaml |
| `--verbose` | Enable verbose logging | False |

### Examples

```bash
# Generate 5 adversarial samples using JSON rule file
python main.py --rules data/sample_rules.json --format json --count 5 --report all

# Use Excel rule file
python main.py --rules data/sample_rules.xlsx --format excel --count 10 --report html

# Use Claude model with verbose logging
python main.py --rules data/sample_rules.json --model claude-sonnet-4-20250514 --verbose --report all

# Specify output directory
python main.py --rules data/sample_rules.json --output ./my_reports --count 20
```

## Output Description

Reports are saved in the specified output directory (default `./output/`), containing the following files:

### HTML Report (`qa_weakness_report.html`)

- **Weakness Overview Statistics**: Total rules, detected weaknesses, high-risk rule ratio
- **Weakness Detail Table**: Sortable and filterable by rule ID, severity, weakness type
- **Adversarial Sample Examples**: Demonstrates medical record excerpts that pass rule checks but contain substantive defects
- **Improvement Suggestions**: Specific improvement suggestions for each rule weakness
- **ECharts Visualization Charts**:
  - Weakness distribution pie chart (by weakness type)
  - Severity bar chart (rule ID vs severity)
  - Rule coverage heatmap

### JSON Report (`qa_weakness_report.json`)

Structured output containing complete weakness metadata:

```json
{
  "weaknesses": [
    {
      "rule_id": "R001",
      "rule_name": "Consultation System Execution",
      "weakness_type": "Missing Critical Step",
      "severity": 8,
      "description": "Rule does not check follow-up records after consultation completion",
      "sample_excerpt": "...",
      "suggestion": "Recommend adding consultation follow-up check items"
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

**JSON Field Reference**:

| Field | Description |
|-------|-------------|
| `weaknesses` | List of weaknesses, each containing rule ID, type, severity, description, suggestion |
| `records` | Complete records of generated adversarial samples |
| `metadata` | Report metadata including input file, model, timestamp, etc. |

## Sample Data

The project provides sample data for quick testing:

### Sample Rule File (`data/sample_rules.json`)

Contains 15 common hospital quality control rules covering:

| Rule Type | Example Rule |
|-----------|-------------|
| Medical Record Writing Timeliness | Admission record completed within 24 hours |
| Consultation System | Difficult cases consulted within 48 hours |
| Surgical Safety | Pre-operative summary properly completed |
| Informed Consent | Surgical informed consent form properly signed |
| Diagnostic Basis | Main diagnostic basis recorded completely |

### Patient Template (`data/sample_patient_template.yaml`)

Contains 5 typical admission scenarios:

| Scenario | Description |
|----------|-------------|
| General Surgery | Appendicitis/gallbladder removal and other routine surgeries |
| Orthopedic Surgery | Fracture internal fixation/joint replacement |
| Cardiology Admission | Coronary heart disease/arrhythmia conservative treatment |
| Obstetrics Delivery | Natural delivery/C-section |
| ICU Transfer | Multi-organ dysfunction transfer |

### Running with Sample Data

```bash
# Generate 5 adversarial samples using sample data
python main.py --rules data/sample_rules.json --count 5 --report all

# View generated reports
ls -la output/
```

### Custom Rule File Format

**JSON Format**:

```json
{
  "rules": [
    {
      "id": "R001",
      "name": "Rule Name",
      "type": "required|time|logic",
      "description": "Rule description",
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

**Excel Format**: Supports multiple sheets, first row is header, columns are rule field names (id, name, type, description, predicate, threshold, severity)

## Project Structure

```
qa-penetration-tester/
├── data/                    # Data directory
├── src/
│   ├── engine/              # Evaluation engine
│   ├── generator/           # Sample generator
│   ├── llm/                 # LLM client
│   ├── reports/             # Report generator
│   └── rules/               # Rule parser
├── tests/                   # Unit tests
├── main.py                  # CLI entry point
├── config.yaml              # Config file
└── requirements.txt         # Dependencies
```

## FAQ

### Q: Error `API key not configured` when running
**A**: Please copy `.env.example` to `.env` and fill in your API keys. If you don't want to use LLM generation, the program will automatically fall back to the backup rule engine.

### Q: How to generate Excel format rule files?
**A**: Create a rule table in Excel with the following headers: id, name, type, description, predicate, threshold, severity, and save as `.xlsx` format.

### Q: Are the generated adversarial samples real?
**A**: All generated medical record samples are **simulated data**, only used for testing the effectiveness of quality control rules, and cannot be used for real clinical activities.

### Q: Can it run without API keys?
**A**: Yes, the program will automatically fall back to the backup rule engine, generating rule-based adversarial samples (without calling LLM), but the generation quality will be reduced.

### Q: Where is the report output directory?
**A**: Default output is to `./output/` directory, you can specify another path using the `--output` parameter.

### Q: How to adjust the number of generated samples?
**A**: Use the `--count` parameter to specify the quantity, e.g., `--count 20` to generate 20 samples.

---

## Disclaimer

This tool is for **compliance verification and self-inspection purposes only**. The generated adversarial samples are **simulated data** and cannot be used for real clinical activities.

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |

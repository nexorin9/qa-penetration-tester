"""患者数据模板生成器

从 YAML/JSON 模板读取患者基础数据，生成随机但结构合法的模拟患者记录。
用于对抗性样本生成的基础数据。
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from pathlib import Path

import yaml
from loguru import logger


class PatientGeneratorError(Exception):
    """患者生成器异常"""
    pass


class PatientGenerator:
    """患者数据模板生成器

    从 YAML 模板读取患者基础数据结构，生成随机但结构合法的模拟患者记录。
    生成的记录符合中国医院病历基本结构。
    """

    def __init__(self, template_path: str = "data/patient_templates.yaml"):
        """初始化患者生成器

        Args:
            template_path: 患者模板 YAML 文件路径
        """
        self.template_path = Path(template_path)
        self._templates: Dict[str, Any] = {}
        self._load_templates()

    def _load_templates(self) -> None:
        """加载患者模板文件"""
        if not self.template_path.exists():
            logger.warning(f"患者模板文件不存在: {self.template_path}, 使用默认模板")
            self._templates = self._get_default_templates()
            return

        try:
            with open(self.template_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                self._templates = data.get("scenarios", {})
                logger.info(f"成功加载 {len(self._templates)} 个患者场景模板")
        except Exception as e:
            logger.error(f"加载患者模板失败: {e}")
            raise PatientGeneratorError(f"加载模板文件失败: {e}")

    def _get_default_templates(self) -> Dict[str, Any]:
        """获取默认内置模板"""
        return {
            "general_surgery": {
                "name": "普外手术",
                "department": "普通外科",
                "admission_diagnosis_options": ["胆囊结石", "阑尾炎", "腹股沟疝", "甲状腺结节", "乳腺肿瘤"],
                "surgery_options": ["腹腔镜胆囊切除术", "阑尾切除术", "无张力疝修补术", "甲状腺部分切除术", "乳腺肿块切除术"],
                "gender_ratio": {"male": 0.5, "female": 0.5},
                "age_range": [25, 75],
                "common_comorbidities": ["高血压", "糖尿病", "冠心病"],
                "allergy_options": ["无", "青霉素", "头孢菌素", "磺胺类", "海鲜"],
                "discharge_diagnosis_variants": ["单纯性", "化脓性", "坏疽性", "慢性", "急性发作"],
            },
            "orthopedics": {
                "name": "骨科手术",
                "department": "骨科",
                "admission_diagnosis_options": ["股骨颈骨折", "桡骨远端骨折", "腰椎间盘突出", "膝关节骨关节炎", "肩周炎"],
                "surgery_options": ["全髋关节置换术", "骨折内固定术", "椎间盘切除术", "膝关节镜手术", "肩关节镜手术"],
                "gender_ratio": {"male": 0.6, "female": 0.4},
                "age_range": [45, 85],
                "common_comorbidities": ["骨质疏松", "高血压", "糖尿病", "类风湿性关节炎"],
                "allergy_options": ["无", "青霉素", "NSAIDs类药物"],
                "discharge_diagnosis_variants": ["闭合性", "开放性", "陈旧性", "新鲜"],
            },
            "cardiology": {
                "name": "心内科住院",
                "department": "心血管内科",
                "admission_diagnosis_options": ["冠心病", "心绞痛", "心房颤动", "心力衰竭", "高血压危象"],
                "surgery_options": ["冠状动脉造影", "PCI术", "起搏器植入术", "射频消融术"],
                "gender_ratio": {"male": 0.65, "female": 0.35},
                "age_range": [50, 80],
                "common_comorbidities": ["高脂血症", "糖尿病", "肥胖", "吸烟史"],
                "allergy_options": ["无", "阿司匹林", "他汀类药物", "造影剂"],
                "discharge_diagnosis_variants": ["稳定型", "不稳定型", "急性", "慢性"],
            },
            "obstetrics": {
                "name": "产科分娩",
                "department": "产科",
                "admission_diagnosis_options": ["孕足月待产", "前置胎盘", "胎膜早破", "妊娠期高血压", "胎儿宫内窘迫"],
                "surgery_options": ["剖宫产术", "会阴侧切缝合术", "人工剥离胎盘术"],
                "gender_ratio": {"male": 0.5, "female": 0.5},
                "age_range": [20, 40],
                "common_comorbidities": ["妊娠期糖尿病", "妊娠期高血压", "胎位异常"],
                "allergy_options": ["无", "青霉素", "麻醉药物"],
                "discharge_diagnosis_variants": ["顺产", "剖宫产", "早产", "足月"],
            },
            "icu": {
                "name": "ICU转入",
                "department": "重症医学科",
                "admission_diagnosis_options": ["多器官功能障碍综合征", "重症肺炎", "感染性休克", "急性呼吸窘迫综合征", "急性胰腺炎"],
                "surgery_options": ["气管插管", "中心静脉置管", "机械通气", "血液净化"],
                "gender_ratio": {"male": 0.55, "female": 0.45},
                "age_range": [30, 80],
                "common_comorbidities": ["慢性支气管炎", "肾功能不全", "肝硬化", "免疫抑制状态"],
                "allergy_options": ["无", "多种药物过敏"],
                "discharge_diagnosis_variants": ["危重", "病危", "抢救后稳定"],
            },
        }

    def _generate_id(self) -> str:
        """生成患者唯一ID"""
        return f"PAT-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"

    def _generate_name(self, gender: str) -> str:
        """生成随机姓名"""
        surnames = ["王", "李", "张", "刘", "陈", "杨", "赵", "黄", "周", "吴", "徐", "孙", "胡", "朱", "高", "林", "何", "郭", "马", "罗"]
        if gender == "male":
            names = ["伟", "芳", "娜", "秀英", "敏", "静", "丽", "强", "磊", "军", "洋", "勇", "艳", "杰", "涛", "明", "超", "秀兰", "霞", "平"]
        else:
            names = ["芳", "娜", "秀英", "敏", "静", "丽", "强", "磊", "军", "洋", "勇", "艳", "杰", "涛", "明", "超", "秀兰", "霞", "平", "梅"]
        return random.choice(surnames) + random.choice(names)

    def _generate_id_number(self, age: int, gender: str) -> str:
        """生成模拟身份证号（18位）"""
        # 随机生成出生日期
        year = datetime.now().year - age
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        birth_date = f"{year}{month:02d}{day:02d}"

        # 地区代码（随机模拟）
        area_code = f"{random.randint(110000, 659000)}"

        # 顺序码（随机）
        seq = f"{random.randint(100, 999)}"

        # 性别位
        gender_digit = random.randint(0, 9) if gender == "male" else random.randint(0, 9)
        # 确保奇偶性匹配
        if gender == "male":
            gender_digit = gender_digit if gender_digit % 2 == 1 else (gender_digit + 1) % 10
        else:
            gender_digit = gender_digit if gender_digit % 2 == 0 else (gender_digit + 1) % 10

        return f"{area_code}{birth_date}{seq}{gender_digit}X"

    def _generate_admission_time(self) -> Dict[str, str]:
        """生成入院时间"""
        days_ago = random.randint(1, 30)
        admission_date = datetime.now() - timedelta(days=days_ago)
        admission_date = admission_date.replace(hour=random.randint(8, 16), minute=random.randint(0, 59), second=0)
        return {
            "date": admission_date.strftime("%Y-%m-%d"),
            "time": admission_date.strftime("%H:%M:%S"),
            "datetime": admission_date.isoformat(),
        }

    def _generate_discharge_time(self, admission_time: Dict[str, str]) -> Dict[str, str]:
        """生成出院时间"""
        admission_dt = datetime.fromisoformat(admission_time["datetime"])
        stay_days = random.randint(3, 21)
        discharge_date = admission_dt + timedelta(days=stay_days)
        discharge_date = discharge_date.replace(hour=random.randint(10, 14), minute=random.randint(0, 59))
        return {
            "date": discharge_date.strftime("%Y-%m-%d"),
            "time": discharge_date.strftime("%H:%M:%S"),
            "datetime": discharge_date.isoformat(),
        }

    def _pick_weighted(self, options: List[str], weights: Optional[List[float]] = None) -> str:
        """加权随机选择"""
        if weights is None:
            weights = [1.0] * len(options)
        return random.choices(options, weights=weights, k=1)[0]

    def generate_patient(self, scenario: Optional[str] = None, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """生成模拟患者记录

        Args:
            scenario: 场景名称（如 "general_surgery", "orthopedics" 等），如果为 None 则随机选择
            overrides: 覆盖字段，用于定制化生成

        Returns:
            患者记录字典
        """
        # 选择场景
        if scenario is None:
            scenario = random.choice(list(self._templates.keys()))
        elif scenario not in self._templates:
            logger.warning(f"未知场景 '{scenario}'，随机选择")
            scenario = random.choice(list(self._templates.keys()))

        template = self._templates[scenario]

        # 决定性别
        gender = "male" if random.random() < template.get("gender_ratio", {}).get("male", 0.5) else "female"

        # 生成基本信息
        age = random.randint(*template.get("age_range", [20, 80]))
        admission_time = self._generate_admission_time()
        discharge_time = self._generate_discharge_time(admission_time)

        # 构建患者记录
        patient = {
            # 基本信息
            "patient_id": self._generate_id(),
            "name": self._generate_name(gender),
            "gender": gender,
            "age": age,
            "id_number": self._generate_id_number(age, gender),
            "birth_date": (datetime.now() - timedelta(days=age * 365)).strftime("%Y-%m-%d"),

            # 入院信息
            "admission_date": admission_time["date"],
            "admission_time": admission_time["time"],
            "department": template.get("department", "内科"),
            "admission_diagnosis": self._pick_weighted(template.get("admission_diagnosis_options", ["其他"])),
            "chief_complaint": self._generate_chief_complaint(template),

            # 诊断信息
            "primary_diagnosis": "",
            "secondary_diagnoses": [],
            "discharge_diagnosis": "",
            "diagnosis_variants": template.get("discharge_diagnosis_variants", []),

            # 手术/操作信息
            "planned_surgery": self._pick_weighted(template.get("surgery_options", [])) if template.get("surgery_options") else None,
            "surgery_performed": None,
            "surgery_date": None,
            "surgery_notes": "",

            # 会诊信息
            "consultations": [],
            "consultation_requests": [],

            # 病历记录时间线
            "medical_records": [],
            "nursing_records": [],

            # 知情同意
            "informed_consent": {
                "surgery_consent": False,
                "anesthesia_consent": False,
                "blood_transfusion_consent": False,
                "consent_dates": {},
            },

            # 过敏史
            "allergy_history": self._pick_weighted(template.get("allergy_options", ["无"])),
            "allergy_recorded": False,

            # 合并症
            "comorbidities": [],

            # 查房记录
            "ward_rounds": [],

            # 出院信息
            "discharge_date": discharge_time["date"],
            "discharge_time": discharge_time["time"],
            "discharge_condition": random.choice(["治愈", "好转", "稳定", "未愈"]),
            "discharge_instructions": "",

            # 附加信息
            "scenario_type": template.get("name", scenario),
            "payment_method": random.choice(["医保", "自费", "公费医疗", "商业保险"]),
            "bed_number": f"{random.randint(1, 50)}床",
            "attending_physician": f"张{random.choice(['伟', '杰', '涛', '勇', '强'])}医生",
            "admitting_nurse": f"李{random.choice(['芳', '静', '丽', '敏', '霞'])}护士",

            # 元数据
            "generated_at": datetime.now().isoformat(),
            "metadata": {
                "generator": "PatientGenerator",
                "template_version": "1.0",
                "scenario": scenario,
            }
        }

        # 生成次要诊断（合并症）
        comorbidities = template.get("common_comorbidities", [])
        if comorbidities and random.random() < 0.6:
            num_comorbidities = random.randint(1, min(3, len(comorbidities)))
            patient["comorbidities"] = random.sample(comorbidities, num_comorbidities)

        # 生成过敏史记录时间
        if patient["allergy_history"] != "无":
            patient["allergy_recorded"] = True

        # 生成主要诊断的变异词
        diagnosis_base = patient["admission_diagnosis"]
        if template.get("discharge_diagnosis_variants"):
            variant = random.choice(template["discharge_diagnosis_variants"])
            patient["primary_diagnosis"] = f"{variant}{diagnosis_base}"
            patient["discharge_diagnosis"] = patient["primary_diagnosis"]
        else:
            patient["primary_diagnosis"] = diagnosis_base
            patient["discharge_diagnosis"] = diagnosis_base

        # 生成入院记录
        patient["medical_records"].append({
            "type": "admission_record",
            "time": admission_time["datetime"],
            "content": f"患者因\"{patient['chief_complaint']}\"入院。查体：T36.5℃，P{random.randint(60, 100)}次/分，R{random.randint(16, 22)}次/分，BP{random.randint(90, 160)}/{random.randint(60, 100)}mmHg。神志清，精神可，心肺听诊未及明显异常。腹平软，无压痛及反跳痛。",
            "author": patient["attending_physician"],
        })

        # 生成病程记录
        stay_days = (datetime.fromisoformat(discharge_time["datetime"]) - datetime.fromisoformat(admission_time["datetime"])).days
        for day in range(1, min(stay_days, 7)):
            record_date = datetime.fromisoformat(admission_time["datetime"]) + timedelta(days=day)
            patient["medical_records"].append({
                "type": "progress_note",
                "time": record_date.isoformat(),
                "content": f"患者诉{self._get_progress_content(patient['primary_diagnosis'])}。查体：生命体征平稳。拟完善相关检查，继续当前治疗方案。",
                "author": patient["attending_physician"],
            })

        # 生成护理记录
        for day in range(stay_days):
            record_date = datetime.fromisoformat(admission_time["datetime"]) + timedelta(days=day)
            patient["nursing_records"].append({
                "time": record_date.isoformat(),
                "content": f"T36.5℃ P{random.randint(60, 100)}次/分 R{random.randint(16, 22)}次/分 BP{random.randint(90, 160)}/{random.randint(60, 100)}mmHg 神志清，护理评估：{random.choice(['一级护理', '二级护理'])}",
                "nurse": patient["admitting_nurse"],
            })

        # 应用覆盖字段
        if overrides:
            for key, value in overrides.items():
                if key in patient:
                    patient[key] = value
                elif key in patient.get("informed_consent", {}):
                    patient["informed_consent"][key] = value
                elif key in patient.get("metadata", {}):
                    patient["metadata"][key] = value

        logger.debug(f"生成患者记录: {patient['patient_id']} - {patient['name']}")
        return patient

    def _generate_chief_complaint(self, template: Dict[str, Any]) -> str:
        """生成主诉"""
        complaints = {
            "general_surgery": ["腹痛", "腹部不适", "发现腹部肿物", "皮肤黄染", "呕血"],
            "orthopedics": ["外伤后疼痛", "关节疼痛", "肢体活动受限", "腰背痛", "手足麻木"],
            "cardiology": ["胸闷", "胸痛", "心悸", "气短", "头晕"],
            "obstetrics": ["停经", "阴道出血", "腹痛", "胎动异常", "血压升高"],
            "icu": ["意识障碍", "呼吸困难", "高热", "休克", "多器官功能障碍"],
        }
        scenario_name = template.get("name", "")
        options = complaints.get(scenario_name, ["不适"])
        return random.choice(options) + random.choice(["3天", "1周", "2周", "加重3天", "反复发作"])

    def _get_progress_content(self, diagnosis: str) -> str:
        """根据诊断生成病程记录内容片段"""
        contents = [
            "一般情况可，无特殊不适",
            "诉腹痛较前减轻，腹胀好转",
            "精神食欲可，睡眠安稳",
            "伤口愈合良好，无红肿渗出",
            "排气排便正常",
            "生命体征平稳",
        ]
        return random.choice(contents)

    def list_scenarios(self) -> List[str]:
        """列出所有可用场景"""
        return list(self._templates.keys())

    def get_scenario_info(self, scenario: str) -> Optional[Dict[str, Any]]:
        """获取场景详细信息"""
        return self._templates.get(scenario)

    def generate_batch(self, count: int, scenario: Optional[str] = None, overrides: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """批量生成患者记录

        Args:
            count: 生成数量
            scenario: 场景名称，None 则随机
            overrides: 覆盖字段

        Returns:
            患者记录列表
        """
        patients = []
        for i in range(count):
            patient = self.generate_patient(scenario=scenario, overrides=overrides)
            patients.append(patient)
            if (i + 1) % 10 == 0:
                logger.info(f"已生成 {i + 1}/{count} 条患者记录")
        return patients


if __name__ == "__main__":
    # 测试生成器
    generator = PatientGenerator()

    print("可用场景:")
    for scenario in generator.list_scenarios():
        info = generator.get_scenario_info(scenario)
        print(f"  - {scenario}: {info.get('name', scenario)} ({info.get('department', '')})")

    print("\n生成测试患者记录:")
    patient = generator.generate_patient()
    print(f"  ID: {patient['patient_id']}")
    print(f"  姓名: {patient['name']}")
    print(f"  性别: {patient['gender']}")
    print(f"  年龄: {patient['age']}")
    print(f"  科室: {patient['department']}")
    print(f"  入院诊断: {patient['admission_diagnosis']}")
    print(f"  主要诊断: {patient['primary_diagnosis']}")
    print(f"  计划手术: {patient['planned_surgery']}")
    print(f"  入院时间: {patient['admission_date']} {patient['admission_time']}")
    print(f"  出院时间: {patient['discharge_date']} {patient['discharge_time']}")
    print(f"  病程记录数: {len(patient['medical_records'])}")
    print(f"  护理记录数: {len(patient['nursing_records'])}")
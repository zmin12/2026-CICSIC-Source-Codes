import re


CHINESE_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}


def parse_number(value: str) -> int | None:
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "十" in value:
        left, right = value.split("十", 1)
        tens = CHINESE_DIGITS.get(left, 1) if left else 1
        ones = CHINESE_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    return CHINESE_DIGITS.get(value)


class PrescriptionDraftExtractor:
    MEDICINE_PATTERN = re.compile(
        r"([\u4e00-\u9fa5A-Za-z0-9（）()\-]{2,40}"
        r"(?:片|胶囊|颗粒|口服液|丸|滴眼液|注射液|软膏|膏|散))"
    )
    DOSAGE_PATTERN = re.compile(
        r"(?:一次|每次)\s*([0-9一二两三四五六七八九十]+(?:\.\d+)?)\s*"
        r"(片|粒|袋|包|支|瓶|毫升|ml|mL|克|毫克|mg)"
    )
    FREQUENCY_PATTERN = re.compile(
        r"(?:每日|每天|一日)\s*([0-9一二两三四五六七八九十]+)\s*次"
    )
    TIME_PATTERN = re.compile(
        r"(凌晨|早上|上午|中午|下午|晚上)?\s*"
        r"([0-9]{1,2}|[一二两三四五六七八九十]{1,3})\s*"
        r"(?:点|时|:|：)\s*([0-9]{1,2}|半)?"
    )

    def extract(self, raw_text: str, average_confidence: float | None):
        data = {}
        confidence = {}
        warnings = []
        base_confidence = round(average_confidence or 0.5, 4)

        medicine_names = list(
            dict.fromkeys(
                match.group(1)
                for match in self.MEDICINE_PATTERN.finditer(raw_text)
                if not match.group(1).startswith(
                    ("一次", "每次", "每日", "每天", "一日")
                )
            )
        )
        if medicine_names:
            data["medicine_name"] = medicine_names[0]
            confidence["medicine_name"] = base_confidence
        if len(medicine_names) > 1:
            data["multiple_medicines_detected"] = True
            data["medicine_name_candidates"] = medicine_names
            warnings.append("疑似识别到多个药品；请裁剪为一张图一个药后重新上传")

        dosage_match = self.DOSAGE_PATTERN.search(raw_text)
        if dosage_match:
            data["dosage"] = dosage_match.group(1)
            data["unit"] = dosage_match.group(2)
            confidence["dosage"] = base_confidence
            confidence["unit"] = base_confidence

        frequency_match = self.FREQUENCY_PATTERN.search(raw_text)
        if frequency_match:
            frequency = parse_number(frequency_match.group(1))
            if frequency:
                data["frequency_per_day"] = frequency
                confidence["frequency_per_day"] = base_confidence

        times = []
        for match in self.TIME_PATTERN.finditer(raw_text):
            period, raw_hour, raw_minute = match.groups()
            hour = parse_number(raw_hour)
            minute = 30 if raw_minute == "半" else parse_number(raw_minute or "0")
            if hour is None or minute is None or hour > 23 or minute > 59:
                continue
            if period in {"下午", "晚上"} and hour < 12:
                hour += 12
            elif period == "中午" and hour < 11:
                hour += 12
            elif period == "凌晨" and hour == 12:
                hour = 0
            times.append(f"{hour:02d}:{minute:02d}:00")
        if times:
            data["times"] = sorted(set(times))
            confidence["times"] = base_confidence

        instruction_terms = [
            term
            for term in ("饭前", "饭后", "空腹", "睡前", "餐中", "温水送服")
            if term in raw_text
        ]
        if instruction_terms:
            data["instructions"] = "、".join(instruction_terms)
            confidence["instructions"] = base_confidence

        if "frequency_per_day" in data and len(data.get("times", [])) not in {
            0,
            data["frequency_per_day"],
        }:
            warnings.append("每日次数与识别到的明确时间数量不一致")
        if "frequency_per_day" in data and not data.get("times"):
            warnings.append("只识别到每日次数，未识别到明确服药时间")
        if "medicine_name" not in data:
            warnings.append("未可靠识别药品名称")
        warnings.append("置信度是OCR行级平均分，不代表用药字段的实际正确率")
        warnings.append("OCR结果仅为录入草稿，必须对照原图人工确认")

        return data, confidence, warnings

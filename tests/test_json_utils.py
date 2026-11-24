from api_lab.llm.json_utils import extract_json, validate_extraction

SOURCE = "我后来去了字节跳动，负责推荐算法相关工作。"

VALID_RESULT = {
    "summary": "作者讲述自己进入字节跳动负责推荐算法的经历。",
    "entities": [
        {
            "name": "字节跳动",
            "type": "org",
            "evidence": "我后来去了字节跳动",
        }
    ],
    "keywords": ["字节跳动", "推荐算法", "工作经历"],
    "confidence": 0.8,
}


def test_extract_json_plain():
    assert extract_json('{"summary": "ok"}') == {"summary": "ok"}


def test_extract_json_code_fence():
    text = '```json\n{"summary": "ok"}\n```'
    assert extract_json(text) == {"summary": "ok"}


def test_extract_json_with_surrounding_text():
    text = '这是结果：{"summary": "ok"} 以上。'
    assert extract_json(text) == {"summary": "ok"}


def test_validate_extraction_accepts_valid_payload():
    result = validate_extraction(VALID_RESULT, SOURCE)

    assert result.ok
    assert result.errors == ()
    assert any("工作经历" in warning for warning in result.warnings)


def test_validate_extraction_rejects_invented_evidence():
    payload = {
        **VALID_RESULT,
        "entities": [
            {
                "name": "字节跳动",
                "type": "org",
                "evidence": "我后来去了腾讯",
            }
        ],
    }

    result = validate_extraction(payload, SOURCE)

    assert not result.ok
    assert any("evidence" in error for error in result.errors)


def test_validate_extraction_rejects_invalid_type_and_confidence():
    payload = {
        **VALID_RESULT,
        "entities": [{"name": "字节跳动", "type": "company", "evidence": "我后来去了字节跳动"}],
        "confidence": 1.5,
    }

    result = validate_extraction(payload, SOURCE)

    assert not result.ok
    assert any(".type" in error for error in result.errors)
    assert any("confidence" in error for error in result.errors)


GENERAL_SOURCE = "会上，张三介绍了《民法典》的相关规定，医生和患者都参加了这次发布会。"


def test_validate_extraction_accepts_general_entity_types():
    payload = {
        "summary": "张三在会上介绍《民法典》，医生和患者参加了发布会。",
        "entities": [
            {"name": "张三", "type": "person", "evidence": "会上，张三介绍了"},
            {"name": "医生", "type": "role", "evidence": "医生和患者都参加了"},
            {"name": "《民法典》", "type": "document", "evidence": "《民法典》的相关规定"},
            {"name": "发布会", "type": "event", "evidence": "这次发布会"},
        ],
        "keywords": ["张三", "民法典", "发布会"],
        "confidence": 0.8,
    }

    result = validate_extraction(payload, GENERAL_SOURCE)

    assert result.ok
    assert result.errors == ()


def test_validate_extraction_rejects_too_many_entities():
    source = " ".join(f"实体{i}" for i in range(1, 14))
    payload = {
        "summary": "这是用于测试实体数量上限的摘要。",
        "entities": [
            {"name": f"实体{i}", "type": "other", "evidence": f"实体{i}"}
            for i in range(1, 14)
        ],
        "keywords": ["实体1"],
        "confidence": 0.5,
    }

    result = validate_extraction(payload, source)

    assert not result.ok
    assert any("超过 12" in error for error in result.errors)


def test_validate_extraction_warns_when_too_many_roles():
    source = "领导、医生、下属、用户和患者都发表了意见。"
    payload = {
        "summary": "不同角色对这件事发表了意见。",
        "entities": [
            {"name": "领导", "type": "role", "evidence": "领导"},
            {"name": "医生", "type": "role", "evidence": "医生"},
            {"name": "下属", "type": "role", "evidence": "下属"},
            {"name": "用户", "type": "role", "evidence": "用户"},
            {"name": "患者", "type": "role", "evidence": "患者"},
        ],
        "keywords": ["领导", "医生", "意见"],
        "confidence": 0.6,
    }

    result = validate_extraction(payload, source)

    assert result.ok
    assert any("role" in warning and "3" in warning for warning in result.warnings)


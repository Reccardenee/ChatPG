from app.schemas.guardrails import GuardrailsConfig


def test_default_convincing_enabled():
    config = GuardrailsConfig()
    assert config.convincing_enabled is True


def test_default_strictness():
    config = GuardrailsConfig()
    assert config.strictness == 3


def test_custom_convincing_enabled():
    config = GuardrailsConfig(convincing_enabled=False)
    assert config.convincing_enabled is False


def test_custom_strictness():
    config = GuardrailsConfig(strictness=5)
    assert config.strictness == 5


def test_log_violations_default():
    config = GuardrailsConfig()
    assert config.log_violations is True

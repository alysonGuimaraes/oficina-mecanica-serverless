import pytest

from src.auth_customer import cpf


@pytest.mark.parametrize(
    "raw, digits",
    [
        ("529.982.247-25", "52998224725"),
        ("52998224725", "52998224725"),
        ("390.533.447-05", "39053344705"),
        ("111.444.777-35", "11144477735"),
        ("  52998224725  ", "52998224725"),
    ],
)
def test_parse_accepts_formatted_and_plain_cpf(raw, digits):
    assert cpf.parse(raw) == digits


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "123",
        "529.982.247-2",
        "529982247-25",
        "52998224725a",
        "abc.def.ghi-jk",
        "529 982 247 25",
        "5299.82.247-25",
        None,
        12345678909,
    ],
)
def test_parse_rejects_malformed_values(raw):
    assert cpf.parse(raw) is None


@pytest.mark.parametrize(
    "digits",
    ["52998224725", "39053344705", "11144477735"],
)
def test_is_valid_accepts_cpf_with_correct_check_digits(digits):
    assert cpf.is_valid(digits) is True


@pytest.mark.parametrize(
    "digits",
    [
        "52998224726",  # último dígito errado
        "52998224735",  # penúltimo dígito errado
        "11111111111",  # todos iguais
        "00000000000",
        "1234567890",  # 10 dígitos
        "123456789012",  # 12 dígitos
    ],
)
def test_is_valid_rejects_wrong_check_digits_and_repeated_digits(digits):
    assert cpf.is_valid(digits) is False

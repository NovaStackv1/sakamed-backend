import pytest
from pydantic import ValidationError

from schemas.auth import MeUpdate


def test_role_cannot_be_sent():
    with pytest.raises(ValidationError):
        MeUpdate(role="admin")


def test_unknown_fields_are_refused():
    with pytest.raises(ValidationError):
        MeUpdate(is_superuser=True)


@pytest.mark.parametrize("phone", ["abc", "123", "+254 7OO", "0700-000-000"])
def test_bad_phone_numbers_rejected(phone):
    with pytest.raises(ValidationError):
        MeUpdate(phone=phone)


def test_good_phone_is_trimmed():
    assert MeUpdate(phone="  +254700000000 ").phone == "+254700000000"
    assert MeUpdate(phone="0700 000 000").phone == "0700 000 000"


def test_consent_can_only_be_true():
    assert MeUpdate(consent_accepted=True).consent_accepted is True
    with pytest.raises(ValidationError):
        MeUpdate(consent_accepted=False)


def test_empty_name_rejected():
    with pytest.raises(ValidationError):
        MeUpdate(full_name="")


def test_only_sent_fields_count():
    assert MeUpdate().model_dump(exclude_unset=True) == {}
    assert MeUpdate(phone="+254700000000").model_dump(exclude_unset=True) == {
        "phone": "+254700000000"
    }

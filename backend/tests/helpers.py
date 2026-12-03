def assert_error(response, status: int, code: str) -> None:
    """Every error must follow the contract: {"error": {"code", "message"}}."""
    assert response.status_code == status, response.text
    body = response.json()
    assert body["error"]["code"] == code
    assert body["error"]["message"]

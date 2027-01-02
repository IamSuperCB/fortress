"""What every request body does with keys it does not know, past the sign-in ones."""

from fastapi import FastAPI

from api.webapp import AUTH, signed_in
from iamsupercb import config


def test_a_flood_of_unknown_keys_is_one_problem_on_every_route(app: FastAPI) -> None:
    """A body of countless keys must not cost a problem, and its memory, for each. A new route
    with a body is held to this too, by taking a `RequestBody`."""
    config.save_config("vendors", {"enabled": ["sectra"]})  # or its routes are not there
    owner = signed_in(app)
    flood = {f"k{n}": 1 for n in range(1000)}
    asked = 0
    for path, methods in app.openapi()["paths"].items():
        if path.startswith(AUTH):  # a sign-in takes no note of what it does not ask for
            continue
        address = path.replace("{profile}", "default").replace("{location}", "core")
        address = address.translate(str.maketrans("", "", "{}"))
        for method, operation in methods.items():
            if "requestBody" not in operation:
                continue
            response = owner.request(method.upper(), address, json=flood)
            assert response.status_code == 422, (method, address, response.text)
            # Only the body's: a route may also miss a parameter of its address.
            detail = response.json()["detail"]
            found = [error["type"] for error in detail if error["loc"][0] == "body"]
            assert found == ["value_error"], (method, address)
            asked += 1
    assert asked == 32

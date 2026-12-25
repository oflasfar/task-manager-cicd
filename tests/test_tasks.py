import pytest


def create(client, **fields):
    response = client.post("/tasks", json={"title": "Write tests", **fields})
    assert response.status_code == 201
    return response.json()


def test_create_task(client):
    task = create(client, title="  Buy milk  ", description="2 litres")
    assert task["title"] == "Buy milk"
    assert task["description"] == "2 litres"
    assert task["done"] is False
    assert client.get(f"/tasks/{task['id']}").json() == task


@pytest.mark.parametrize(
    "payload",
    [{}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}, {"title": "a\x00b"}],
)
def test_create_rejects_invalid_payload(client, payload):
    assert client.post("/tasks", json=payload).status_code == 422


def test_list_is_empty_at_first(client):
    assert client.get("/tasks").json() == []


def test_list_filters_and_paginates(client):
    first = create(client, title="first")
    second = create(client, title="second", done=True)
    third = create(client, title="third")

    assert client.get("/tasks").json() == [first, second, third]
    assert client.get("/tasks", params={"done": True}).json() == [second]
    assert client.get("/tasks", params={"limit": 1, "offset": 1}).json() == [second]
    assert client.get("/tasks", params={"limit": 101}).status_code == 422


def test_update_changes_only_the_given_fields(client):
    task = create(client, description="keep me")
    response = client.patch(f"/tasks/{task['id']}", json={"done": True})
    assert response.status_code == 200
    updated = response.json()
    assert updated["done"] is True
    assert updated["title"] == task["title"]
    assert updated["description"] == "keep me"


def test_update_can_clear_description_but_not_title(client):
    url = f"/tasks/{create(client, description='old')['id']}"
    assert client.patch(url, json={"description": None}).json()["description"] is None
    assert client.patch(url, json={"title": None}).status_code == 422
    assert client.patch(url, json={"done": None}).status_code == 422


def test_delete_task(client):
    url = f"/tasks/{create(client)['id']}"
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_unknown_task_returns_404(client, method):
    kwargs = {"json": {"done": True}} if method == "patch" else {}
    assert client.request(method, "/tasks/999999", **kwargs).status_code == 404


def test_out_of_range_id_is_rejected(client):
    assert client.get(f"/tasks/{2**31}").status_code == 422

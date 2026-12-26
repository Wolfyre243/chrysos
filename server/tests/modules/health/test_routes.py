from httpx2 import AsyncClient


async def test_liveness_answers_ok(client: AsyncClient):
  response = await client.get("/api/health")

  assert response.status_code == 200
  assert response.json() == {"status": "ok"}

from app import create_app
from app.web import dairy
from unittest.mock import patch

SLUG = "se3jee2lbebr30ag"
PATH = "/m/" + SLUG


def test_public_profile_and_discovery():
    client = create_app({"TESTING": True}).test_client()
    data = dict(slug=SLUG, name="Test Dairy", area="Trichy", tagline="<script>alert(1)</script>",
                phone_e164="PRIVATE", website="javascript:alert(1)", whatsapp="9123456789",
                products=[dict(name="Milk", unit="L", paise=6050)])
    with patch.object(dairy, "_published", return_value=data) as upstream:
        res = client.get(PATH)
        assert res.status_code == 200 and "Test Dairy" in res.text
        assert "https://book.kallah.in" + PATH in res.text and "api.kallah.in" not in res.text
        assert "₹60.50" in res.text and "wa.me/919123456789" in res.text
        assert "<script>alert" not in res.text and "javascript:" not in res.text
        assert "PRIVATE" not in res.text and "Browse all services" in res.text
        assert "no-store" in res.headers["Cache-Control"]
        assert client.get(PATH + "/").status_code == 308
        assert client.get("/m/not_valid").status_code == 404
        upstream.assert_called_once_with(SLUG)


def test_expiry_and_unavailable_never_reuse_previous_content():
    client = create_app({"TESTING": True}).test_client()
    with patch.object(dairy, "_published", side_effect=[
            dict(slug=SLUG, name="Original"), None, TimeoutError(), dict(slug="other", name="Wrong")]):
        assert "Original" in client.get(PATH).text
        for status in (404, 503, 503):
            res = client.get(PATH)
            assert res.status_code == status and "no-store" in res.headers["Cache-Control"]
            assert "Original" not in res.text and "Wrong" not in res.text

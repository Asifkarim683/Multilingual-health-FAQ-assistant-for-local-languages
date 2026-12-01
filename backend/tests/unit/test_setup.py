"""Phase 0 repository setup smoke test."""

import app


def test_backend_package_importable() -> None:
    """Verify the backend app package namespace is configured and importable."""
    assert app is not None

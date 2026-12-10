"""Custom Django test runner that avoids ORM database setup."""
from django.test.runner import DiscoverRunner


class NoDbTestRunner(DiscoverRunner):
    """Test runner for PyMongo-only projects with DATABASES = {}."""

    def setup_databases(self, **kwargs):
        return []

    def teardown_databases(self, old_config, **kwargs):
        return None
